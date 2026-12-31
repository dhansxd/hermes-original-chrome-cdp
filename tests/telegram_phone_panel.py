"""V45–V47. One live Telegram owner DM and a five-tab, disposable Main task. No polling bot."""

import argparse
import json
import logging
import os
import re
import stat
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from gateway.config import PlatformConfig
from main_channels import Task, TestSession, browser, call, test_host, transport, wait
from main_window_handoff import ScrollProof, task_window
from plugins.platforms.telegram.adapter import TelegramAdapter
from telegram import Bot
from telegram.constants import ParseMode
from telegram.helpers import escape_markdown
from telegram_https import check


class OneNotice:
    """Dispatch exactly one fixed-format task link to the verified owner. Never retry a send."""

    def __init__(self, config):
        self.config = config
        self.attempted = False
        self.delivered = False

    async def send_message(self, **fields):
        assert not self.attempted
        assert str(fields['chat_id']) == self.config['owner_id']
        assert fields['parse_mode'] == ParseMode.MARKDOWN_V2
        content = fields['text']
        plain = content.replace('\\', '')
        assert content == escape_markdown(plain, version=2)
        prefix = 'Original Chrome · Pantau tab tugas, jeda, atau hentikan:\n'
        prefix += 'https://t.me/' + self.config['bot_username'] + '?startapp='
        assert plain.startswith(prefix) and re.fullmatch('[A-Za-z0-9_-]{32}', plain[len(prefix) :])
        assert fields['link_preview_options'].is_disabled
        self.attempted = True
        # The already configured owner provides credentials on a private pipe, not in argv,
        # a host configuration, an environment variable, the plugin, a model or a test log.
        token = sys.stdin.readline().strip()
        assert token.partition(':')[0] == self.config['bot_id']
        async with Bot(token) as bot:
            assert bot.username == self.config['bot_username'] and str(bot.id) == self.config['bot_id']
            print('Dispatching one owner notice', flush=True)
            message = await bot.send_message(**fields)
            self.delivered = True
            assert str(message.chat.id) == self.config['owner_id'] and message.text == plain
            print('Telegram confirmed delivery and exact link', flush=True)
            return message


def wait_for_stop(task, panel, agent, done):
    # The operator sees this deadline in the Mini App. A separate shorter
    # cutoff would close a still valid link. Report expiry after cleanup.
    while not done.wait(0.25):
        assert task.engine.target == agent
        if task.phase != 'stopped':
            assert panel.target == agent
        if task.clock() >= panel.deadline:
            return
    assert task.phase == 'stopped' and task.panel is None and panel.closed
    assert task.engine.target == agent


def exercise(client, config, provider, notice, *, window=None):
    owner = config['owner_id']
    context = {'platform': 'telegram', 'chat_id': owner, 'user_id': owner, 'chat_type': 'dm'}

    def ask(action, **params):
        return call(client, context, {'action': action, **params})

    targets = set()
    for index in range(5):
        info = ask('new_tab' if index else 'open', url='https://example.com/#' + str(index))
        if not info.get('success'):
            error = info.get('error')
            code = error if isinstance(error, str) and re.fullmatch('[a-z_]{2,60}', error) else 'unconfirmed'
            raise AssertionError(f'test tab {index + 1} not ready: {code}')
        agent = info['target']
        targets.add(agent)
        if window is not None:
            # Wait on the same task before the next command; never retry a tab
            # creation, dismiss the prompt, or navigate behind it.
            (current,) = provider.independent.values()
            assert current.engine.target == agent
            if current.engine.surface.check(agent) == 'native_dialog_pending':
                print(f'Owner panel: Chrome prompt on test tab {index + 1}', flush=True)
                deadline = time.monotonic() + current.engine.dialog_wait
                while current.engine.surface.check(agent) == 'native_dialog_pending':
                    if time.monotonic() >= deadline:
                        raise AssertionError(f'test tab {index + 1}: native_dialog_pending')
                    time.sleep(0.25)
                assert current.engine.target == agent and not current.engine.surface.status
    (task,) = provider.independent.values()
    assert len(targets) == 5 and targets == task._tabs == task.engine.relay.owned_pages
    proof = ScrollProof(window, task, targets) if window is not None else None
    print('Five isolated Chrome targets ready', flush=True)
    counts = Counter()
    module = sys.modules[type(task).__module__.rsplit('.', 1)[0] + '.panel']
    receive = module._Control.receive
    done = threading.Event()

    def observe(control, caller, action, value=None):
        response = receive(control, caller, action, value)
        if caller != owner or control.panel.task is not task:
            return response
        state = None
        if action == 'preview' and response.startswith('{') and json.loads(response).get('boxes'):
            state = 'preview'
        elif action == 'status' and response.startswith('{'):
            current = json.loads(response)
            if current['connected'] and len(current['tabs']) == 5:
                state = 'five_tabs'
        elif proof and response == 'view_changed':
            # Measure the actual tab before returning the HTTPS response.
            # An observation error must not trigger a second owner operation.
            try:
                confirmed = proof.confirmed(control.panel)
            except (RuntimeError, KeyError, AssertionError, TypeError, OSError):
                confirmed = False
            state = 'other_tab_scrolled' if confirmed else 'unconfirmed_step'
        elif proof and response == 'taken':
            state = 'taken'
        elif response in ('selected', 'paused', 'resumed', 'stopped'):
            state = response
            if proof and response == 'resumed' and task._handback == {'other_tabs': 'view_requested'}:
                counts['handback'] += 1
            if proof and response == 'stopped' and task.engine.relay.cleanup_complete:
                counts['early_cleanup'] += 1
        if state:
            counts[state] += 1
            if counts[state] == 1:
                print('Owner panel:', state, flush=True)
            if state == 'stopped':
                done.set()
        return response

    with patch.object(module._Control, 'receive', observe):
        result = ask('monitor')
        assert notice.delivered and result.get('status') == 'monitor_sent', 'owner notice unconfirmed'
        panel = task.panel
        assert panel and panel.live and len(panel.view()['tabs']) == 5
        wait_for_stop(task, panel, agent, done)
    return dict(counts)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', type=Path)
    parser.add_argument('settings', type=Path)
    parser.add_argument('--send-one', action='store_true', required=True)
    parser.add_argument('--window-handoff', action='store_true', help='Require real Mac window and a scroll on a peer tab')
    args = parser.parse_args()
    if (
        not __debug__
        or os.getenv('OC_DISPOSABLE_TEST') != 'yes'
        or not stat.S_ISFIFO(os.fstat(0).st_mode)
    ):
        parser.error('requires disposable HOME and private pipe')
    logging.disable(logging.CRITICAL)
    config = json.loads(args.settings.read_text())
    assert set(config) == {'bot_id', 'bot_username', 'origin', 'listen', 'certificate', 'private_key'}
    assert config['origin'].endswith('.ts.net:9443')
    config['owner_id'] = sys.stdin.readline().strip()
    assert re.fullmatch('[1-9][0-9]{3,18}', config['owner_id'])
    notice = OneNotice(config)
    sender = TelegramAdapter(
        PlatformConfig(enabled=True, typing_indicator=False, extra={'disable_link_previews': True})
    )
    sender._bot = notice
    settings = {
        'execution_mode': 'independent', 'engine_runtime': str(args.runtime.resolve()), 'private_telegram': config
    }
    with TemporaryDirectory() as tmp:
        home = Path(tmp) / 'host'
        with (
            browser(initialized=not args.window_handoff, public_example=True,
                    paired=args.window_handoff, visible=args.window_handoff) as lab,
            test_host(
                home, Path(__file__).resolve().parents[1], settings=settings, discover=True
            ) as provider,
            transport(None, adapter=sender),
        ):
            wait(lambda: (lab.data / 'Local State').is_file())
            provider.data = lab.data
            adapter = sys.modules[type(provider).__module__]
            telegram = sys.modules[adapter.__package__ + '.original_engine.telegram_private']
            endpoint = telegram.MiniApp(config)
            try:
                print(json.dumps(check(endpoint, config['listen'])), flush=True)
            finally:
                endpoint.close()

            def factory(data, profile, *, profile_identity, desktop, check_device):
                assert data == lab.data and profile == 'Default' and desktop is None
                relay = TestSession(lab)
                relay.profile_identity = profile_identity
                relay.check_device = check_device
                return relay

            window = lab if args.window_handoff else None
            with task_window(adapter, lab) if window else patch.object(adapter, 'ChromeSession', factory):
                before = lab.pages()
                client = Task(home)
                try:
                    results = exercise(client, config, provider, notice, window=window)
                finally:
                    client.end()
            assert not provider.sessions and not provider.independent and before == lab.pages()
            print(json.dumps({'observed': results, 'preserved': True, 'notices': 1}), flush=True)
            assert results.get('five_tabs') and results.get('preview')
            assert results.get('selected') and results.get('paused') and results.get('resumed')
            assert results.get('stopped') == 1, 'no owner Stop before panel deadline'
            if window:
                assert results.get('taken') and results.get('other_tab_scrolled') == 1
                assert not results.get('unconfirmed_step') and results.get('handback') == 1
                assert results.get('early_cleanup') == 1


if __name__ == '__main__':
    run()
