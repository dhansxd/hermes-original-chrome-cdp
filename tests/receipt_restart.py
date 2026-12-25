"""Kill private result workers at durable boundaries. No network, OS vault, or daily state."""

import json
import multiprocessing
import secrets
import signal
from pathlib import Path
from tempfile import TemporaryDirectory
from test_receipt import Store
from original_engine.task import Identity
from original_engine.receipt import Creation, receive_new
from original_engine.vault import Vault


def worker(root, pipe, stop, prior):
    marker = pipe.recv()

    def barrier(stage):
        pipe.send(stage)
        if stop == stage:
            pipe.recv()
            raise AssertionError('must not continue past kill point')

    class Source:
        issued = prior

        def state(self, order):
            return 'verified' if self.issued else 'ready'

        def create_once(self, order, deliver):
            barrier('before_create')
            self.issued = True
            barrier('site_created')
            assert deliver(order.event, marker)
            barrier('receipt_recorded')

    class Items(Store):
        def perform(self, action, ref, **kwargs):
            result = super().perform(action, ref, **kwargs)
            if action == 'add':
                barrier('added')
            elif action == 'apply':
                barrier('readback')
            elif action in ('delete', 'update'):
                barrier(action)
            return result

    source = Source()
    order = Creation('owner', 'https://example.com', 'Example', 'Staging', 'unique', 'Stage', 'Key')
    identity = Identity(root, 'owner', 'new' if stop is None else 'first', 'local', 'Default')
    items = Items()
    vault = Vault(root, items)
    result = receive_new(identity, 'target', 'document', order, source, active=lambda: True, vault=vault)
    barrier('effect_recorded')
    if stop == 'delete':
        vault.remove(items.item[0])
    if stop == 'update':
        vault.save(items.item[0], marker + 'updated', replace=True)
    pipe.send(result)
    pipe.close()


def run():
    ctx = multiprocessing.get_context('spawn')
    cuts = ['before_create', 'site_created', 'added', 'readback', 'receipt_recorded', 'effect_recorded']
    edits = ('delete', 'update')
    summary = []
    for cut in [*cuts, *edits]:
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            marker = secrets.token_urlsafe(31)
            seen = []
            for attempt in range(3):
                parent, child = ctx.Pipe()
                process = ctx.Process(
                    target=worker,
                    args=(root, child, None if attempt else cut, bool(attempt) and cut != 'before_create'),
                )
                process.start()
                child.close()
                parent.send(marker if not attempt else '')
                try:
                    while True:
                        assert parent.poll(10), 'worker timed out'
                        event = parent.recv()
                        assert marker not in str(event)
                        if not attempt:
                            seen.append(event)
                            if event == cut:
                                process.kill()
                                process.join(5)
                                assert process.exitcode == -signal.SIGKILL
                                break
                        elif isinstance(event, dict):
                            result = event
                            process.join(5)
                            assert process.exitcode == 0
                            expected = 'held' if cut == 'before_create' else 'verified'
                            stored = (
                                'verified'
                                if cut in ('receipt_recorded', 'effect_recorded', *edits)
                                else 'unconfirmed'
                            )
                            assert (result['creation'], result['storage']) == (expected, stored), result
                            assert result['success'] == (stored == 'verified' and cut not in edits)
                            if cut in edits:
                                assert result['current_storage'] == 'change_uncertain'
                            elif result['success']:
                                assert result['current_storage'] == 'not_rechecked'
                            break
                        else:
                            assert event == 'effect_recorded', 'replay'
                finally:
                    if process.is_alive():
                        process.kill()
                        process.join(5)
                    parent.close()
                    process.close()
                assert not any(marker.encode() in p.read_bytes() for p in root.rglob('*') if p.is_file())
            assert seen == (cuts + [cut] if cut in edits else cuts[: cuts.index(cut) + 1])
            summary.append(result)
    print(
        json.dumps(
            dict(
                kills=len(summary),
                edit_interruptions=len(edits),
                fresh_process_checks=2 * len(summary),
                replays=0,
                partial=sum(not x['success'] for x in summary),
                historical_receipts=sum(x['storage'] == 'verified' for x in summary),
                unchanged=sum(x['success'] for x in summary),
                workspace_markers=0,
            )
        )
    )


if __name__ == '__main__':
    run()
