"""Additional observation points in a disposable Hermes host. Test-only, no product hooks."""

import base64
import json
import logging
import os
import stat
import subprocess
import sys
from collections import Counter
from contextlib import ExitStack, contextmanager
from pathlib import Path

import psutil

STAGES = ('on_tool_start', 'post_tool_call', 'transform_tool_result')


def signatures(markers):
    parts = set()
    for value in markers:
        data = value.encode()
        parts.update(
            (
                data,
                value.encode('utf-16le'),
                value.encode('utf-16be'),
                base64.b64encode(data).rstrip(b'='),
                base64.urlsafe_b64encode(data).rstrip(b'='),
            )
        )
        # Whole-envelope base64 does not usually contain base64(marker). Match
        # only complete triples, for all three alignments of the random marker.
        if len(data) >= 18:
            for offset in range(3):
                chunk = data[offset : offset + (len(data) - offset) // 3 * 3]
                parts.update((base64.b64encode(chunk), base64.urlsafe_b64encode(chunk)))
    return parts


def check(data, markers):
    if isinstance(data, str):
        data = data.encode()
    assert not any(x in data for x in signatures(markers)), 'private marker in observed sink'


def file_scan(roots, markers):
    checked = skipped = 0
    needles = signatures(markers)
    overlap = max(map(len, needles))
    for root in roots:
        for path in root.rglob('*'):
            try:
                if not stat.S_ISREG(path.lstat().st_mode):
                    continue
                tail = b''
                with path.open('rb') as stream:
                    while part := stream.read(512 * 1024):
                        block = tail + part
                        assert not any(x in block for x in needles), 'marker in test profile'
                        tail = block[-overlap:]
                checked += 1
            except OSError:
                skipped += 1
    return dict(files_checked=checked, unreadable_files=skipped)


class Audit(logging.Handler):
    def __init__(self, markers):
        super().__init__()
        self.markers = markers
        self.logs = 0
        self.found = False
        self.args = 0
        self.unavailable = 0
        self.launch_events = Counter()
        self.transcripts = []
        self.observed = {stage: [] for stage in STAGES}

    @property
    def events(self):
        # Native denials are separate calls, not part of the independent tool replay.
        return [e for e in self.observed['post_tool_call'] if e['tool_name'] == 'original_chrome']

    def observer(self, stage):
        def record(**event):
            if event.get('tool_name') in ('original_chrome', 'browser_exec'):
                self.observed[stage].append(event)
            # A transform listener must not replace the response.

        return record

    def telemetry(self, expected, native):
        # Inspect the actual versioned event envelopes including error text and
        # middleware metadata. Silent hook failures must not be treated as clean.
        check(json.dumps(self.observed, default=str), self.markers)
        reference = None
        for stage, entries in self.observed.items():
            names = Counter(e['tool_name'] for e in entries)
            # Main reports pre-dispatch refusals only on post_tool_call. It must
            # not start or transform a competing native call during private residue.
            blocked = native if stage == 'post_tool_call' else 0
            assert names['original_chrome'] == expected and names['browser_exec'] == blocked, (stage, names)
            ids = set()
            for e in entries:
                assert e['session_id'] and e['tool_call_id']
                assert e['telemetry_schema_version'] == 'hermes.observer.v1'
                assert ('result' in e) == (stage != 'on_tool_start')
                if e['tool_name'] == 'browser_exec':
                    assert e['status'] == 'blocked' and 'writer' in str(e['result'])
                ids.add((e['session_id'], e['tool_call_id'], e['tool_name']))
            assert len(ids) == len(entries), 'repeated observer event'
            ids = {i for i in ids if i[2] == 'original_chrome'}
            if reference is None:
                reference = ids
            assert ids == reference, 'missing observer pair'
        return dict(telemetry_stages=len(STAGES), telemetry_events=sum(map(len, self.observed.values())))

    def observe_process(self, event, args):
        if event not in ('subprocess.Popen', 'os.posix_spawn', 'os.exec', 'os.putenv', 'os.system'):
            return
        try:
            # Keep counts only, not command lines, paths or environment contents.
            self.launch_events[event] += 1
            check(repr(args), self.markers)
        except Exception:
            self.found = True

    @contextmanager
    def launches(self):
        # Only registered in the dedicated, short-lived channel test process.
        if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
            raise RuntimeError('disposable test process required')
        active = self

        def hook(event, args):
            if active is not None:
                active.observe_process(event, args)

        sys.addaudithook(hook)
        try:
            yield
        finally:
            active = None
        assert self.launch_events['subprocess.Popen'] > 0, 'no launch events observed'
        assert not self.found, 'marker in observed host event'

    def emit(self, record):
        self.logs += 1
        try:
            check(self.format(record), self.markers)
        except Exception:
            self.found = True

    def sample(self):
        parent = psutil.Process(os.getpid())
        for proc in [parent, *parent.children(recursive=True)]:
            try:
                cmd = proc.cmdline()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                self.unavailable += 1
                continue
            check(json.dumps(cmd), self.markers)
            self.args += 1

    @contextmanager
    def host(self, source, home):
        from hermes_cli.plugins import get_plugin_manager
        from hermes_cli.plugins_context import PluginContext
        from hermes_cli.plugins_manifest import parse_manifest_file
        from hermes_state import SessionDB

        manifest = parse_manifest_file(source / 'plugin.yaml', source, 'user', '')
        ctx = PluginContext(manifest, get_plugin_manager())

        logger = logging.getLogger()
        previous = logger.level
        logger.addHandler(self)
        logger.setLevel(logging.DEBUG)
        try:
            with ExitStack() as stack:
                for stage in STAGES:
                    handle = ctx.register_hook(stage, self.observer(stage))
                    stack.callback(handle.dispose)
                stack.enter_context(self.store(home, SessionDB))
                yield
        finally:
            logger.setLevel(previous)
            logger.removeHandler(self)

    @contextmanager
    def store(self, home, open_db):
        self.db = open_db(home / 'state.db')
        try:
            yield
        finally:
            self.db.close()

    def capture(self, client, channel, expected='verified'):
        # Persist a replay of the *actual dispatcher results* to a new host store.
        # This is not a claim about unrelated agent-loop or remote gateway logs.
        assert not self.found
        events = [e for e in self.events if e.get('session_id') == client.id]
        assert len(events) >= 2, 'post_tool_call was not observed'
        check(json.dumps(events, default=str), self.markers)
        self.db.create_session(client.id, source=channel)
        self.db.append_message(client.id, 'user', content='Periksa hasil tugas browser saya.')
        for e in events:
            payload = e['result']
            args = json.dumps(e['args'])
            ref = e['tool_call_id']
            self.db.append_message(
                client.id,
                'assistant',
                content='',
                tool_calls=[
                    dict(id=ref, type='function', function=dict(name='original_chrome', arguments=args))
                ],
            )
            self.db.append_message(
                client.id,
                'tool',
                tool_name='original_chrome',
                tool_call_id=ref,
                content=payload if isinstance(payload, str) else json.dumps(payload),
            )
        conversation = self.db.get_messages_as_conversation(client.id)
        assert len(conversation) == 2 * len(events) + 1
        text = json.dumps(conversation, default=str)
        check(text, self.markers)
        assert expected in text
        self.transcripts.append(conversation)

    def finish(self, local_model, *, cases=3, events=8, native=0):
        assert not self.found and self.logs > 0 and self.args > 0 and len(self.transcripts) == cases
        assert len(self.events) == events
        coverage = self.telemetry(events, native)
        check(json.dumps(self.transcripts, default=str), self.markers)
        calls = 0
        if local_model:
            python, model = local_model
            result = subprocess.run(
                [python, '-I', '-B', Path(__file__).with_name('channel_model.py'), model],
                input=json.dumps(self.transcripts, default=str),
                capture_output=True,
                text=True,
                timeout=180,
            )
            assert result.returncode == 0, 'local model check failed'
            check(result.stdout, self.markers)
            check(result.stderr, self.markers)
            replies = json.loads(result.stdout)
            assert len(replies) == cases and all(r['tokens'] > 0 and r['rendered'] for r in replies)
            calls = len(replies)
        return dict(
            **coverage,
            hook_results=len(self.events),
            transcripts=len(self.transcripts),
            log_records=self.logs,
            argv_samples=self.args,
            transient_or_unavailable_processes=self.unavailable,
            local_model_calls=calls,
        )
