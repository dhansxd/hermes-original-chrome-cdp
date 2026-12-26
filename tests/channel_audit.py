"""Additional observation points in a disposable Hermes host. Test-only, no product hooks."""

import base64
import gzip
import io
import json
import logging
import os
import stat
import subprocess
import sys
import tarfile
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


def _sink(path):
    if 'Sessions' in path.parts:
        return 'session'
    if path.name.startswith('History'):
        return 'history'
    if path.name == 'Top Sites' or path.name.startswith('Top Sites-'):
        return 'navigation_index'
    if path.parent.name == 'segmentation_platform' and path.name.startswith('ukm_db'):
        return 'local_metrics'
    return 'other'


def file_scan(roots, markers, *, spent=None):
    """Any input or active grant is fatal. Count spent URL artifacts separately.

    Only pass spent for a closed synthetic Chrome profile. Never log filenames,
    URLs, marker fragments or signature bytes, even on mismatch.
    """
    checked = skipped = 0
    needles = signatures(markers)
    assert needles
    tickets = {}
    hits = {}
    for channel, values in (spent or {}).items():
        assert channel in ('desktop', 'telegram') and values
        hits[channel] = {}
        for item in values:
            assert len(item) >= 32 and item not in tickets and item not in markers
            tickets[item] = (channel, signatures([item]))
            hits[channel][item] = set()
    overlap = max(len(x) for group in [needles, *(s for _, s in tickets.values())] for x in group)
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
                        for key, (channel, patterns) in tickets.items():
                            if any(x in block for x in patterns):
                                hits[channel][key].add(_sink(path.relative_to(root)))
                        tail = block[-overlap:]
                checked += 1
            except OSError:
                skipped += 1
    result = dict(files_checked=checked, unreadable_files=skipped)
    if tickets:
        assert not skipped, 'incomplete launch scan'
        result['spent_launch'] = {
            channel: {
                'tested': len(items),
                'found': sum(bool(sinks) for sinks in items.values()),
                'sinks': dict(Counter(sink for sinks in items.values() for sink in sorted(sinks))),
            }
            for channel, items in hits.items()
        }
    return result


def read_session_export(data, markers, events):
    """Require complete dispatcher transcripts, not an empty or unrelated export."""
    check(data, markers)
    sessions = [json.loads(line) for line in data.splitlines()]
    expected = Counter((e['session_id'], e['tool_call_id']) for e in events)
    actual = Counter()
    for session in sessions:
        for message in session['messages']:
            if message['role'] == 'tool':
                actual[session['id'], message['tool_call_id']] += 1
    ids = Counter(session['id'] for session in sessions)
    assert expected and actual == expected and ids == Counter({sid for sid, _ in expected})
    return len(sessions)


def read_profile_export(path, markers, events):
    # Only inspect the fresh synthetic CLI export. No extraction to disk, no
    # following archive links. Check the complete gzip stream including CRC.
    with gzip.open(path, 'rb') as stream:
        limit = 16 * 1024 * 1024
        raw = stream.read(limit + 1)
        assert len(raw) <= limit, 'unexpectedly large disposable profile'
    check(raw, markers)
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
        entries = archive.getmembers()
        (entry,) = [item for item in entries if item.name == 'default/sessions/oc-audit.jsonl']
        assert entry.isfile()
        with archive.extractfile(entry) as source:
            return read_session_export(source.read(), markers, events)


def audit_exports(home, markers, events):
    """Use public CLI export commands against this run's closed, synthetic SessionDB only."""
    root = home.parent
    if (
        not __debug__
        or os.environ.get('OC_DISPOSABLE_TEST') != 'yes'
        or home.name != '.hermes'
        or not root.resolve().is_relative_to(Path(os.environ['TMPDIR']).resolve())
        or home.is_symlink()
        or not (home / 'state.db').is_file()
    ):
        raise RuntimeError('requires the temporary session store')
    out = home / 'sessions' / 'oc-audit.jsonl'
    out.parent.mkdir(exist_ok=True)
    profile = root / 'oc-audit.tar.gz'
    assert not out.exists() and not profile.exists()
    env = {
        'HOME': str(root),
        'HERMES_HOME': str(home),
        'TMPDIR': str(root),
        'PATH': os.environ['PATH'],
        'LANG': 'en_US.UTF-8',
        'PYTHONDONTWRITEBYTECODE': '1',
        'PYTHONNOUSERSITE': '1',
        'DO_NOT_TRACK': '1',
        'ANONYMIZED_TELEMETRY': 'false',
    }

    def cli(*args):
        result = subprocess.run(
            [str(Path(sys.executable).with_name('hermes')), *args],
            env=env,
            cwd=root,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
            check=False,
        )
        check(result.stdout, markers)
        check(result.stderr, markers)
        assert result.returncode == 0, ('disposable export failed', args[0], result.returncode)

    cli('sessions', 'export', '--format', 'jsonl', str(out))
    count = read_session_export(out.read_bytes(), markers, events)
    cli('profile', 'export', 'default', '-o', str(profile))
    assert read_profile_export(profile, markers, events) == count
    return {'jsonl_sessions': count, 'archived_sessions': count, 'archived_tool_results': len(events)}


class Audit(logging.Handler):
    def __init__(self, markers):
        super().__init__()
        self.markers = list(markers)
        self.logs = 0
        self.found = False
        self.args = 0
        self.missing = Counter()
        self.launch_events = Counter()
        self.transcripts = []
        self.observed = {stage: [] for stage in STAGES}

    def watch(self, value):
        """Register a new synthetic grant or ticket before the consumer receives it."""
        assert len(value) >= 32 and value not in self.markers
        self.markers.append(value)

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
            except psutil.ZombieProcess:
                self.missing['zombie'] += 1
                continue
            except psutil.NoSuchProcess:
                self.missing['exited'] += 1
                continue
            except psutil.AccessDenied:
                self.missing['denied'] += 1
                continue
            if not cmd:
                self.missing['empty'] += 1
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
            transient_or_unavailable_processes=sum(self.missing.values()),
            argv_missed=dict(self.missing),
            local_model_calls=calls,
        )
