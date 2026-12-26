"""V42: registered Hermes tool, disposable task window and a signed local Mini App request."""

import argparse
import json
import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from channel_audit import file_scan
from isolated_chrome import server
from main_channels import Task, call
from main_monitor import run
from main_window_handoff import task_window
from save_surface_chrome import Site


def exercise(home, provider, lab, post, auth, notices, *, site_tls):
    route = dict(platform='telegram', chat_id='42', user_id='42', chat_type='dm')
    before = lab.pages()
    client = Task(home)
    markers = set()
    results = []

    def ask(action, **fields):
        reply = call(client, route, dict(action=action, **fields))
        assert not any(marker in json.dumps(reply) for marker in markers)
        return reply

    def choose(operation, path, wrong):
        previous = task.engine.target
        opened = ask('open', url=origin + path)
        if opened.get('error') == 'host_url_refused':
            assert task.engine.target == previous and not task.pending and not relay.private_phase
            assert notices.empty() and Site.submissions == len(results)
            return False
        assert opened.get('success')
        marker = secrets.token_urlsafe(21)
        markers.add(marker)
        target = task.engine.target
        assert relay.owned_pages == {target} and lab.pages() == before | {target}
        spec = dict(origin=origin, kind='password', account='Example', field='Primary',
                    manager=operation, purpose='login' if path == '/late' else 'signup')
        proof = dict(origin=origin, account='Example', expect='Dashboard', seconds=4)
        pending = worker.submit(ask, 'private_input', private=spec, proof=proof)
        try:
            notice = notices.get(timeout=6)
            assert marker not in notice
            auth.start, auth.now = notice.split('=')[-1], int(time.time())
            code, body = post(auth.launch(), 'describe')
            assert code == 200
            form = json.loads(body)
            assert form['manager'] == operation and form['storage_location'] == 'Google Password Manager'
            access = form['access']
            assert relay.private_phase and not relay.clients and task.pending.status == 'waiting'
            assert post(access, wrong, marker) == (200, 'invalid_action')
            assert post(access, 'save', marker) == (200, 'invalid_action')
            assert post(access, operation, marker) == (200, 'used')
            reply = pending.result(timeout=14)
            assert post(access, operation, marker)[0] == 403
        finally:
            if not pending.done():
                task.stop()
        summary = dict(operation=operation, site=reply.get('site_result'), storage=reply.get('storage'),
                       posts=Site.submissions)
        print(json.dumps(summary), flush=True)
        assert reply['success'] and reply['input_status'] == 'filled' and reply['site_result'] == 'verified'
        assert reply['storage'] == operation + '_unverified' and Site.submissions == len(results) + 1
        assert task.engine.target == target and not relay.private_phase and not task.pending
        assert notices.empty()
        results.append(summary)
        return True

    with server(Site, tls=site_tls) as origin, ThreadPoolExecutor(1) as worker:
        try:
            assert ask('inspect').get('success')
            (task,) = provider.independent.values()
            relay = task.engine.relay
            assert relay.identity['pid'] == lab.pid and relay.data == lab.data and relay.profile == 'Default'
            if not choose('google_save', '/late', 'google_update') or not choose('google_update', '/new', 'google_save'):
                return dict(host_dispatch=True, blocked='host_url_refused', completed=len(results),
                            site_posts=Site.submissions, real_telegram=False)
            assert len(markers) == 2 and Site.submissions == 2
        finally:
            client.end()
    assert lab.pages() == before
    report = file_scan((home, lab.data), markers)
    assert report['files_checked'] and not report['unreadable_files']
    return dict(host_dispatch=True, signed_local_requests=2, mismatches_denied=4, replays_denied=2,
                preserved=len(before), checked=report['files_checked'], real_telegram=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', type=Path)
    parser.add_argument('--visible', action='store_true', required=True)
    outcome = {}

    def turn(*args, **kwargs):
        outcome.update(exercise(*args, **kwargs))
        return outcome

    run(parser.parse_args().runtime.resolve(), turn=turn, local=True, window=task_window)
    if 'blocked' in outcome:
        sys.exit(2)
