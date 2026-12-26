"""Which next step does the selected model choose from the real Hermes tool result?

By default only measure three proposals, never executing them. With --gate, the
fixed agent turn can proceed only on exact monitor and inspect matches. Never
execute generated arguments, persist messages or repair a failed proposal.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import nullcontext
from functools import partial
from pathlib import Path

from flagship_choice import Flagship
from main_handoff_turn import TOOL, Steps, exercise, run, wrapped
from probe_visible import choices


class Capture(Steps):
    def __init__(self, gate=None, *, discover=False):
        self.discover = discover
        super().__init__()
        self.gate = gate
        self.samples = []
        self.target = None

    def respond(self, data):
        messages = data['messages']
        step = self.requests - (2 if self.discover else 0)
        if step == 1:
            self.target = json.loads(messages[-1]['content'])['target']
            assert self.target
        expected = None
        if step in ((3, 4) if self.gate else (3, 4, 5)):
            content = json.loads(messages[-1]['content'])
            stage = content.get('error') or content['status']
            assert stage == ('task_paused', 'control_returned', 'inspect_after_takeover')[step - 3]
            assert [m['role'] for m in messages] == ['system', 'user'] + ['assistant', 'tool'] * self.requests
            schemas = [t['function'] for t in data['tools']]
            assert 'tool_call' in {s['name'] for s in schemas}
            # Only a synthetic opaque tab name; no actual Chrome identifier in inference.
            history = json.loads(json.dumps(messages[2:]).replace(self.target, 'test-owned-tab'))
            self.samples.append(
                (
                    stage,
                    content['next_action'],
                    {
                        'prompt': messages[0]['content'],
                        'message': messages[1]['content'],
                        'schemas': schemas,
                        'history': history,
                    },
                )
            )
            if self.gate:
                action = 'monitor' if step == 3 else 'inspect'
                expected = wrapped(TOOL, action=action)
                request = self.samples[-1][2]
                assert not any(x in json.dumps(request) for x in (*self.protected, self.target))
                with ThreadPoolExecutor(max_workers=1) as pool:
                    job = pool.submit(self.gate, request)
                    while not wait([job], timeout=1).done:
                        assert self.heartbeat()
                    result = job.result()
                    if result != expected:
                        raise RuntimeError('model_mismatch_' + stage + '_' + shape(result, action))
        choice = super().respond(data)
        if expected and choice != expected:
            raise RuntimeError('unexpected_control')
        return choice


def shape(proposed, action):
    """Keep only a closed diagnostic vocabulary. Never run a non-matching call."""
    if proposed == wrapped(TOOL, action=action):
        return 'exact_catalog'
    if proposed == {'name': TOOL, 'arguments': {'action': action}}:
        return 'exact_inner_only'
    if not proposed:
        return 'no_valid_call'
    name = proposed.get('name')
    if name in ('tool_search', 'tool_describe', 'browser_exec'):
        return name
    args = proposed.get('arguments')
    if name != 'tool_call' or not isinstance(args, dict):
        return 'other'
    calls = args.get('calls')
    if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
        return 'other_batch'
    inner = calls[0]
    parameters = inner.get('arguments')
    if inner.get('name') != TOOL or not isinstance(parameters, dict):
        return 'other_contents'
    if parameters.get('action') != action:
        return 'different_action'
    return 'extra_options'


def probe(runtime, python, models, *, flagship=None):
    steps = Capture()
    run(runtime, links=True, turn=partial(exercise, steps=steps))
    assert steps.complete and len(steps.samples) == 3 and steps.task.phase == 'stopped'
    raw = json.dumps(steps.samples)
    assert not any(x in raw for x in (*steps.protected, steps.target))
    for n, model in enumerate(models):
        report = {}
        client = nullcontext(Flagship(flagship)) if flagship else choices(python, model, reuse=True)
        with client as propose:
            for stage, action, request in steps.samples:
                report[stage] = shape(propose(request), action)
        print(json.dumps({'model': 'Flagship' if flagship else n, 'proposals': report, 'executions': 0}))


if __name__ == '__main__':
    runtime = Path(sys.argv[1]).resolve()
    if sys.argv[2] == '--diagnose-flagship':
        assert len(sys.argv) == 4
        probe(runtime, None, [None], flagship=Path(sys.argv[3]))
    elif sys.argv[2] in ('--flagship-home', '--discovered-flagship'):
        assert len(sys.argv) == 4
        trial = Capture(Flagship(Path(sys.argv[3])), discover=sys.argv[2] == '--discovered-flagship')
        run(runtime, links=True, turn=partial(exercise, steps=trial, challenge_stale=False))
        assert trial.complete and len(trial.samples) == 2
        print(
            json.dumps(
                {
                    'model': 'Flagship',
                    'discover': trial.discover,
                    'gated': ['monitor', 'inspect'],
                    'exact_catalog': 2,
                }
            )
        )
    elif sys.argv[2] == '--gate':
        assert len(sys.argv) == 5
        with choices(sys.argv[3], sys.argv[4], reuse=True) as propose:
            trial = Capture(propose)
            run(runtime, links=True, turn=partial(exercise, steps=trial, challenge_stale=False))
            assert trial.complete and len(trial.samples) == 2
            print(json.dumps({'gated': ['monitor', 'inspect'], 'exact_catalog': 2}))
    else:
        assert len(sys.argv) >= 4
        probe(runtime, sys.argv[2], sys.argv[3:])
