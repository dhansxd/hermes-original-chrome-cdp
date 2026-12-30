"""Component coverage, not a Telegram device or Chrome integration receipt."""
import asyncio
import json
import socket
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.live import Cast, pointer
from original_engine.live_telegram import Gallery, LiveApp


class Live(unittest.IsolatedAsyncioTestCase):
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
