"""Status and cancellation only. Neither Telegram callbacks nor chat carry input."""
import secrets
import threading


class Cards:
    prefix = 'ocprivate'

    def __init__(self):
        self._requests = {}
        self._lock = threading.RLock()
        self._closed = False

    def attach(self, request, *, user_id, chat_id):
        if not user_id or str(user_id) != str(chat_id) or str(user_id) != request.destination.owner:
            raise ValueError('owner_dm_required')
        with self._lock:
            if self._closed:
                raise ValueError('channel_offline')
            self._requests = {key: item for key, item in self._requests.items() if item.status == 'waiting'}
            key = secrets.token_urlsafe(18)
            self._requests[key] = request
            return {action: f'{self.prefix}:{action}:{key}' for action in ('status', 'cancel')}

    def press(self, tap):
        action, _, key = tap.payload.partition(':')
        with self._lock:
            request = self._requests.get(key)
            if (self._closed or tap.platform != 'telegram' or tap.user_id != tap.chat_id
                    or not request or request.destination.owner != tap.user_id
                    or action not in ('status', 'cancel')):
                return 'unavailable'
            if action == 'cancel':
                return request.receive(tap.user_id, 'cancel')
            return request.status

    def close(self):
        with self._lock:
            self._closed = True
            for request in self._requests.values():
                request.receive(request.destination.owner, 'cancel')
            self._requests.clear()
