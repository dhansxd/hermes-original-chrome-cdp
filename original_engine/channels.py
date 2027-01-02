"""Deliver the optional Live Browser through the current Telegram session."""

import threading

from .harness import EngineError
from .telegram_private import LaunchQueries


class Channels:
    def __init__(self, post):
        self.post = post
        self.queries = LaunchQueries()
        self._live = None
        self.lock = threading.Lock()
        self.closed = False

    def close(self):
        with self.lock:
            self.closed = True
            if self._live:
                self._live.close()
                self._live = None

    def live(self, provider, settings, *, platform, actor, chat_id, chat_type):
        if (platform != 'telegram' or not actor or not actor.isdecimal() or actor != chat_id
                or chat_type not in ('dm', 'private')):
            raise EngineError('owner_dm_required')
        if not settings or not self.post.binding:
            raise EngineError('live_browser_offline')
        try:
            from .live_telegram import LiveApp

            with self.lock:
                if self.closed:
                    raise EngineError('live_browser_offline')
                if not self._live:
                    self._live = LiveApp(settings, provider, self.post.binding[1], queries=self.queries)
                app = self._live
            if app.settings == settings and app.announce(actor, self.post):
                return dict(success=True, status='live_button_sent')
        except ImportError:
            raise EngineError('webrtc_unavailable') from None
        except Exception:
            pass
        raise EngineError('live_browser_offline')
