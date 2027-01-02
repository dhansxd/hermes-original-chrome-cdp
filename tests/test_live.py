"""Component coverage, not a Telegram device or Chrome integration receipt."""
import asyncio
import json
import socket
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.live import Cast, live_tasks, pointer
from original_engine.live_telegram import Gallery, LiveApp


class Live(unittest.IsolatedAsyncioTestCase):
    def test_picker_follows_task_order_not_random_chrome_ids(self):
        ledger = SimpleNamespace(live_tabs=lambda relay: ('a', 'b', 'c', 'z'))
        relay = SimpleNamespace(ledger=ledger, window_key='w', manual_window=False, closed=False,
                                disconnected=False, wire=None, main_window=1)
        task = SimpleNamespace(engine=SimpleNamespace(relay=relay), phase='active',
                               _tabs={'z', 'a', 'b', 'gone'}, _origins=dict.fromkeys(('gone', 'z', 'a', 'c')))
        provider = SimpleNamespace(lock=threading.Lock(), independent={'task': task}, unloading=False)
        with patch('original_engine.live.window_id', return_value=1) as lookup:
            self.assertEqual(live_tasks(provider)['w'][1], ('z', 'a', 'b'))
        self.assertEqual(lookup.call_count, 3)

    def test_gallery_uses_authenticated_actor_and_current_provider(self):
        provider = SimpleNamespace(independent_selected=lambda: True)
        gallery = Gallery(provider, None, '41')
        self.assertFalse(gallery.permitted(SimpleNamespace(telegram_actor='42')))
        self.assertTrue(gallery.permitted(SimpleNamespace(telegram_actor='41')))
        with patch.dict('os.environ', TELEGRAM_ALLOWED_USERS='41,42'):
            self.assertFalse(gallery.permitted(SimpleNamespace()))
        with patch.dict('os.environ', TELEGRAM_ALLOWED_USERS='41'):
            self.assertTrue(gallery.permitted(SimpleNamespace()))
        provider.independent_selected = lambda: False
        self.assertFalse(gallery.permitted(SimpleNamespace(telegram_actor='41')))

    async def test_slow_viewer_receives_both_windows_without_reordering_gallery(self):
        tasks = {}
        for tab in ('a', 'b'):
            relay = SimpleNamespace(wire=None, window_key=tab, private_phase=False,
                                    private_residue=False, dialog_sessions=set(), live_casts={})
            tasks[tab] = SimpleNamespace(phase='active', engine=SimpleNamespace(relay=relay, target=tab),
                                         _private_binding=None, pending=None, _view_epoch=0), (tab,)
        orders, pages = [], []

        def send(data):
            if isinstance(data, bytes):
                channel.bufferedAmount += len(data)
                if len(pages) == 2:
                    channel.readyState = 'closed'
                return
            message = json.loads(data)
            if message['event'] == 'windows':
                orders.append(message['ids'])
                channel.bufferedAmount = 0  # One large frame drains between updates.
            else:
                pages.append(message['tab'])

        def sample(cast, *, selected=False):
            cast.frame = ('frame', ('https://example.org', None, None, None, ['']), 0)
            return 'live', 'A' * (256 * 1024 + 1)

        channel = SimpleNamespace(readyState='open', send=send)
        with patch('original_engine.live_telegram.live_tasks', return_value=tasks), patch.object(Cast, 'sample', sample):
            await asyncio.wait_for(Gallery(None, channel).run(), 3)
        self.assertEqual(pages, ['a', 'b'])
        self.assertEqual(orders[0], orders[1])

    async def test_gallery_withdraws_a_released_window_before_sending_its_last_picture(self):
        for change in ('release', 'stop'):
            with self.subTest(change=change):
                await self.check_withdrawal(change)

    async def check_withdrawal(self, change):
        relay = SimpleNamespace(wire=None, window_key='w', private_phase=False,
                                private_residue=False, dialog_sessions=set())
        task = SimpleNamespace(phase='active', engine=SimpleNamespace(relay=relay, target='a'),
                               _private_binding=None, pending=None, _view_epoch=0)
        channel = SimpleNamespace(readyState='open', bufferedAmount=0)
        gallery = Gallery(None, channel)
        sent = []

        def send(data):
            sent.append(data if isinstance(data, bytes) else json.loads(data))
            if len(sent) == 1:
                gallery.selected = (sent[0]['ids'][0], 'a')
            else:
                channel.readyState = 'closed'

        def sample(cast, *, selected):
            cast.frame = ('frame', ('https://example.org', None, None, None, ['']), 0)
            if change == 'release':
                relay.window_key = None
            else:
                task.phase = 'stopped'  # Stop precedes release of the Chrome window.
            return 'live', 'old'

        channel.send = send
        with (patch('original_engine.live_telegram.live_tasks', return_value={'w': (task, ('a',))}),
              patch.object(Cast, 'sample', sample)):
            await asyncio.wait_for(gallery.run(), 3)
        self.assertEqual(sent[1:], [dict(event='windows', ids=[])])
        self.assertIsNone(gallery.selected)
        self.assertFalse(gallery.windows)

    async def test_input_error_invalidates_view_without_echo(self):
        replies = []
        gallery = Gallery(None, SimpleNamespace(readyState='open', send=replies.append))
        task = SimpleNamespace(engine=SimpleNamespace(relay=SimpleNamespace(wire=None, window_key='w')))
        gallery.windows['w'] = task, ('a',)
        gallery.selected = ('w', 'a')
        cast = gallery.casts['w'] = Cast(task, 'a')
        with patch.object(cast, 'interact', side_effect=RuntimeError('synthetic-error')):
            await gallery.message(json.dumps(dict(action='text', sequence=1, window='w',
                                                  tab='a', text='synthetic-input')))
        self.assertEqual([json.loads(m) for m in replies], [dict(event='changed', window='w')])
        self.assertFalse(gallery.busy)

    async def test_missing_static_preview_refreshes_only_the_matching_frame(self):
        gallery = Gallery(None, SimpleNamespace(readyState='open'))
        task = SimpleNamespace(engine=SimpleNamespace(relay=SimpleNamespace(wire=None, window_key='w')))
        gallery.windows['w'] = task, ('a', 'b')
        cast = gallery.casts['w'] = Cast(task, 'a')
        cast.frame = ('current',)
        for seq, tab, frame in [(1, 'b', 'current'), (2, 'a', 'old'), (3, 'a', 'current')]:
            await gallery.message(json.dumps(dict(action='refresh', sequence=seq, window='w',
                                                  tab=tab, frame=frame)))
            self.assertEqual(cast.frame, None if seq == 3 else ('current',))
        self.assertIsNone(gallery.selected)

    async def test_gallery_return_drops_a_capture_started_before_the_viewer_was_hidden(self):
        relay = SimpleNamespace(wire=None, window_key='w', private_phase=False,
                                private_residue=False, dialog_sessions=set())
        task = SimpleNamespace(phase='active', engine=SimpleNamespace(relay=relay, target='tab'),
                               _private_binding=None, pending=None, _view_epoch=0)
        sent = []
        channel = SimpleNamespace(readyState='open', bufferedAmount=0)
        gallery = Gallery(None, channel)
        loop = asyncio.get_running_loop()
        captures = []

        def sample(cast, *, selected=False):
            captures.append(cast)
            if len(captures) == 1:
                for seq, visible in enumerate((False, True), 1):
                    event = json.dumps(dict(action='visibility', sequence=seq, visible=visible))
                    asyncio.run_coroutine_threadsafe(gallery.message(event), loop).result(2)
            cast.frame = ('frame', ('https://example.org', None, None, None, ['']), 0)
            return 'live', 'before' if len(captures) == 1 else 'after'

        def send(data):
            if isinstance(data, bytes):
                sent.append(data)
                if data == b'after':
                    channel.readyState = 'closed'
            elif json.loads(data)['event'] == 'visibility':
                sent.append(json.loads(data)['sequence'])

        channel.send = send
        with (patch('original_engine.live_telegram.live_tasks', return_value={'w': (task, ('tab',))}),
              patch.object(Cast, 'sample', sample)):
            await asyncio.wait_for(gallery.run(), 3)
        self.assertEqual(sent, [2, b'after'])
        self.assertIsNot(captures[0], captures[1])

    async def test_reconnected_task_replaces_capture_without_replaying_old_frame(self):
        relay = SimpleNamespace(wire=object(), window_key='w', private_phase=False,
                                private_residue=False, dialog_sessions=set())
        task = SimpleNamespace(phase='active', engine=SimpleNamespace(relay=relay, target='a'),
                               _private_binding=None, pending=None, _view_epoch=0)
        captures, images = [], []
        channel = SimpleNamespace(readyState='open', bufferedAmount=0)

        def sample(cast, *, selected=False):
            captures.append(cast)
            if len(captures) == 1:
                relay.wire = object()  # Same window and target after a quick CDP reconnect.
            cast.frame = ('frame', ('https://example.org', None, None, None, ['']), 0)
            return 'live', 'new' if cast.wire is relay.wire else 'old'

        def send(data):
            if isinstance(data, bytes):
                images.append(data)
            if len(captures) == 2:
                channel.readyState = 'closed'

        channel.send = send
        with (patch('original_engine.live_telegram.live_tasks', return_value={'w': (task, ('a',))}),
              patch.object(Cast, 'sample', sample)):
            await asyncio.wait_for(Gallery(None, channel).run(), 3)
        self.assertEqual(images, [b'new'])
        self.assertIsNot(captures[0], captures[1])

    async def test_new_agent_action_between_sampling_and_sending_retires_image(self):
        relay = SimpleNamespace(wire=None, window_key='w', private_phase=False,
                                private_residue=False, dialog_sessions=set())
        task = SimpleNamespace(phase='active', engine=SimpleNamespace(relay=relay, target='a'),
                               _private_binding=None, pending=None, _view_epoch=0)
        channel = SimpleNamespace(readyState='open', bufferedAmount=0)
        images, pages = [], []

        def sample(cast, *, selected=False):
            epoch = task._view_epoch
            cast.frame = ('frame', ('https://example.org', None, None, None, ['']), epoch)
            task._view_epoch = 1
            return 'live', 'new' if epoch else 'old'

        def send(data):
            if isinstance(data, bytes):
                images.append(data)
                if data == b'new':
                    channel.readyState = 'closed'
            elif (msg := json.loads(data))['event'] == 'page':
                pages.append((msg['status'], msg['origin'], msg['size']))

        channel.send = send
        with (patch('original_engine.live_telegram.live_tasks', return_value={'w': (task, ('a',))}),
              patch.object(Cast, 'sample', sample)):
            await asyncio.wait_for(Gallery(None, channel).run(), 3)
        self.assertEqual(images, [b'new'])
        self.assertEqual(pages, [('waiting', '', 0), ('live', 'https://example.org', 3)])

    async def test_delayed_image_does_not_outlive_its_selection(self):
        relay = SimpleNamespace(wire=None, window_key='w', private_phase=False,
                                private_residue=False, dialog_sessions=set())
        task = SimpleNamespace(phase='active', engine=SimpleNamespace(relay=relay, target='a'),
                               _private_binding=None, pending=None, _view_epoch=0)
        sent = []
        channel = SimpleNamespace(readyState='open', bufferedAmount=0)
        gallery = Gallery(None, channel)
        loop = asyncio.get_running_loop()

        def send(data):
            if isinstance(data, bytes):
                sent.append(data)
                if data == b'new':
                    channel.readyState = 'closed'
            elif gallery.sequence == 0:
                gallery.selected = (json.loads(data)['ids'][0], 'a')

        def sample(cast, *, selected=False):
            old = not gallery.sequence
            if old:
                for seq, tab in enumerate(('b', 'a'), 1):
                    event = dict(action='select', sequence=seq, window=gallery.selected[0], tab=tab)
                    asyncio.run_coroutine_threadsafe(gallery.message(json.dumps(event)), loop).result(2)
            cast.frame = ('frame', ('https://example.org', None, None, None, ['']), 0)
            return 'live', 'old' if old else 'new'

        channel.send = send
        with (patch('original_engine.live_telegram.live_tasks', return_value={'w': (task, ('a', 'b'))}),
              patch.object(Cast, 'sample', sample)):
            await asyncio.wait_for(gallery.run(), 3)
        self.assertEqual(sent, [b'new'])

    async def test_input_does_not_outlive_its_selection_during_page_check(self):
        relay = SimpleNamespace(wire=None, window_key='w', private_phase=False, private_residue=False,
                                dialog_sessions=set(), lock=threading.RLock())
        task = SimpleNamespace(engine=SimpleNamespace(relay=relay), phase='active', lock=threading.Lock(),
                               _private_binding=None, pending=None, _view_epoch=0)
        replies = []
        channel = SimpleNamespace(readyState='open', send=replies.append)
        gallery = Gallery(None, channel)
        gallery.windows['w'] = task, ('a', 'b')
        cast = gallery.casts['w'] = Cast(task, 'a')
        cast.sid = 'viewer'
        view = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, False, ''])
        cast.frame = ('one', view, 0)
        loop = asyncio.get_running_loop()

        async def send(action, tab='a'):
            await gallery.message(json.dumps(dict(action=action, sequence=gallery.sequence + 1,
                                                  window='w', tab=tab, frame='one', x=.5, y=.5)))

        def inspect():
            # The page and frame still match, but the viewer left and returned.
            asyncio.run_coroutine_threadsafe(send('select', 'b'), loop).result(2)
            asyncio.run_coroutine_threadsafe(send('select'), loop).result(2)
            return view

        await send('select')
        with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'call') as gesture,
              patch.object(cast, 'inspect', side_effect=inspect) as check):
            await send('tap')
            check.assert_called_once()
            self.assertEqual(gallery.sequence, 4)
            gesture.assert_not_called()
            self.assertEqual(replies, [])
            check.side_effect = None
            check.return_value = view
            await send('tap')
            self.assertEqual([c.kwargs['type'] for c in gesture.call_args_list], ['mousePressed', 'mouseReleased'])

            def close_viewer():
                channel.readyState = 'closed'
                return view

            gesture.reset_mock()
            check.side_effect = close_viewer
            await send('tap')
            self.assertEqual(channel.readyState, 'closed')
            gesture.assert_not_called()
            self.assertEqual(replies, [])

    def test_tab_moved_during_inspection_cannot_keep_a_preview_or_receive_input(self):
        relay = SimpleNamespace(wire=None, window_key='w', private_phase=False, private_residue=False,
                                dialog_sessions=set(), lock=threading.RLock(), live_casts={})
        task = SimpleNamespace(engine=SimpleNamespace(relay=relay), phase='active', lock=threading.Lock(),
                               _private_binding=None, pending=None, _view_epoch=0, _viewer=threading.Lock())
        info = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, False, ''])
        for action in ('tap', 'preview'):
            with self.subTest(action=action):
                cast = Cast(task, 'tab')
                cast.sid, cast.document, cast.frame = 'sid', info[:4], ('frame', info, 0)
                with (patch.object(cast, 'owns', side_effect=[True, False]),
                      patch.object(cast, 'inspect', return_value=info), patch.object(cast, 'call') as dispatch):
                    if action == 'tap':
                        self.assertFalse(cast.interact(dict(action='tap', frame='frame', x=.5, y=.5)))
                    else:
                        self.assertEqual(cast.sample(), ('closed', None))
                        self.assertIsNone(cast.frame)
                    dispatch.assert_not_called()

    def test_coordinates_belong_to_the_image(self):
        self.assertEqual(pointer(dict(x=.25, y=.75), 1200, 800), dict(x=300, y=600))
        for x in [-.1, 1, float('nan'), False]:
            with self.assertRaises(ValueError):
                pointer(dict(x=x,y=0), 1200, 800)

    async def test_real_webrtc_empty_gallery_and_single_use_answer(self):
        from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        settings = dict(bot_id='123456', bot_username='test_bot', listen='127.0.0.1',
                        origin='https://example.org', listen_port=port, tls_termination='proxy')
        provider = SimpleNamespace(lock=threading.Lock(), independent={}, unloading=False)
        app = LiveApp(settings, provider, asyncio.get_running_loop())
        peer = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        gallery = asyncio.Queue()

        @peer.on('datachannel')
        def connected(channel):
            channel.on('message', gallery.put_nowait)
            self.viewer = channel

        try:
            offer = await app.offer()
            self.assertEqual(offer['iceServers'], [])
            await peer.setRemoteDescription(RTCSessionDescription(sdp=offer['offer'],type='offer'))
            await peer.setLocalDescription(await peer.createAnswer())
            response = dict(claim=offer['claim'], sdp=peer.localDescription.sdp)
            await app.answer(response)
            self.assertEqual(json.loads(await asyncio.wait_for(gallery.get(), 6)),dict(event='windows',ids=[]))
            # A returning viewer must distinguish new samples from buffered ones.
            self.viewer.send(json.dumps(dict(action='visibility', visible=True, sequence=3)))
            async with asyncio.timeout(3):
                while (event := json.loads(await gallery.get()))['event'] == 'windows':
                    pass
            self.assertEqual(event, dict(event='visibility', sequence=3))
            with self.assertRaises(KeyError):
                await app.answer(response)
        finally:
            await peer.close()
            await asyncio.to_thread(app.close)
