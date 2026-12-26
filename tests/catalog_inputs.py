"""Fingerprint V38 model inputs including the two public Main catalog replies.

No model, browser or generated arguments. Invoke once per mode in a disposable H3.
Compare the output across releases before attributing a score change to a model.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from probe_visible import ROUTES, TOOL, Task, clear_session_vars, measure, set_session_vars, test_host


def digest(value):
    # Object order matters in the chat template. Do not sort or normalize the response.
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


def capture(client, mode, tools, channel, *, eager=False):
    replies = (
        [
            dict(name='tool_search', arguments={'queries': [TOOL]}),
            dict(name='tool_describe', arguments={'names': [TOOL]}),
        ]
        if mode == 'independent' and not eager
        else []
    )
    stamps = {}

    def observe(request):
        history = request['history']
        n = len(history) // 2
        assert len(history) == n * 2 and n <= len(replies)
        if not n:
            stamps['guide'] = digest(request['prompt'])
            stamps['schemas'] = digest(request['schemas'])
        else:
            response = history[-1]
            name = replies[n - 1]['name']
            assert response['role'] == 'tool' and response['name'] == name
            stamps[name] = digest(response['content'])
            if name == 'tool_search':
                entries = json.loads(response['content'])['tools']
                assert TOOL in entries and 'chrome_profiles' in entries
                stamps['profiles'] = digest(entries['chrome_profiles'])
                stamps['other_search'] = digest({k: v for k, v in entries.items() if k != 'chrome_profiles'})
        return replies[n] if n < len(replies) else {}

    row = measure(client, mode, tools, observe, channel)
    assert row['calls'] == [r['name'] for r in replies] + ['invalid'] and not row['writer']
    assert ('tool_call' in row['visible']) != eager
    assert (TOOL in row['visible']) == (eager and mode == 'independent')
    return stamps


def run(mode, root, *, eager=False):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise ValueError('requires isolated test HOME')
    with TemporaryDirectory() as tmp:
        home = Path(tmp) / 'host'
        with test_host(
            home, root, settings=dict(execution_mode=mode), discover=True, eager=eager
        ) as provider:
            for tools in (
                [['browser'], ['browser', 'terminal']] if mode == 'independent' else [['browser', 'terminal']]
            ):
                stamps = {}
                for channel, route in ROUTES.items():
                    client = Task(home)
                    token = set_session_vars(session_id=client.id, session_key=client.id, **route)
                    try:
                        stamps[channel] = capture(client, mode, tools, channel, eager=eager)
                    finally:
                        clear_session_vars(token)
                        client.end()
                    assert not provider.sessions and not provider.independent
                assert all(s == stamps['cli'] for s in stamps.values()), 'different inputs across channels'
                result = dict(mode=mode, tools=tools, **stamps['cli'])
                if eager:
                    result['exposure'] = 'direct'
                print(json.dumps(result))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['native', 'independent'])
    parser.add_argument('--source', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--eager', action='store_true')
    args = parser.parse_args()
    run(args.mode, args.source.resolve(), eager=args.eager)
