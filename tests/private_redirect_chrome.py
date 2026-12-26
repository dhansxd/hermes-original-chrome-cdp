"""Fault-inject same-origin redirects into disposable private form responses.

Only loopback servers and per-request test markers. Do not record headers,
request bodies or URLs. The application itself does not issue redirects.
"""

import json
import secrets
import sys
import time
from contextlib import contextmanager
from unittest.mock import patch
from urllib.parse import urlencode

from private_window import edit_test_marker, wait
from telegram_visibility import CLEARED, SHOWN, mini_lab

from original_engine.private import LocalForm, Request


@contextmanager
def redirect(server, operation, code, marker, secondary):
    assert server.server_address[0] == "127.0.0.1"
    base = server.RequestHandlerClass
    replies = []

    class Handler(base):
        def _input(self):
            body = super()._input()
            self.action = body["action"]
            return body

        def _reply(self, status, body="", nonce=None):
            if status == 200 and getattr(self, "action", None) == operation:
                replies.append(status)
                if code:
                    self.send_response(code)
                    self.send_header("Location", "/retired")
                    self.send_header("Content-Length", "0")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return
            return super()._reply(status, body, nonce)

        def retired(self):
            length = int(self.headers.get("Content-Length", "0"))
            assert 0 <= length <= 49152
            secondary.append(
                (
                    self.command,
                    bool(self.headers.get("X-Private-Request")),
                    marker.encode() in self.rfile.read(length),
                )
            )
            super()._reply(409)

        def do_GET(self):
            return self.retired() if self.path == "/retired" else super().do_GET()

        def do_POST(self):
            return self.retired() if self.path == "/retired" else super().do_POST()

    with patch.object(server, "RequestHandlerClass", Handler):
        yield
    assert replies == [200], (operation, code, len(replies))


@contextmanager
def endpoint(app, identity, request, client):
    if client == "mini":
        identity.start = app.launches.add(request)
        try:
            identity.now = int(time.time())
            url = app.origin + "/#" + urlencode({"tgWebAppData": identity.launch()})
            yield app._server, url
        finally:
            app.launches.drop(identity.start)
    else:
        with LocalForm(request) as form:
            if client == "webkit":
                yield form._srv, form
            else:
                links = []
                form.open_private(links.append)
                yield form._srv, links[0]


def chrome(lab, url, operation, code, marker):
    before = lab.pages()
    wire = lab.control.call
    tab = wire("Target.createTarget", {"url": "about:blank", "newWindow": True})[
        "targetId"
    ]
    try:
        sid = wire("Target.attachToTarget", {"targetId": tab, "flatten": True})[
            "sessionId"
        ]

        def js(source):
            result = wire(
                "Runtime.evaluate", {"expression": source, "returnByValue": True}, sid
            )
            return result.get("result", {}).get("value")

        wire("Page.navigate", {"url": url}, sid)
        if operation == "use":
            wait(lambda: js(SHOWN))
            edit_test_marker(lab, sid, js, marker)
            js("document.querySelector('[value=use]').click();void 0")
        expected = (
            {
                "describe": "Permintaan tidak tersedia.",
                "resume_input": "Koneksi terputus. Input dihapus dari formulir.",
                "use": "Koneksi terputus. Periksa status tugas sebelum mencoba lagi.",
            }[operation]
            if code
            else "Input telah digunakan."
        )
        wait(
            lambda: js(
                f"document.querySelector('#scope')?.textContent.startsWith({json.dumps(expected)})"
            )
        )
        assert js(CLEARED)
        assert js("!location.hash && !localStorage.length && !sessionStorage.length")
    finally:
        wire("Target.closeTarget", {"targetId": tab})
        wait(lambda: lab.pages() == before)


def webkit(form, code, marker):
    from desktop_webkit import viewer

    from original_engine import channels

    old = secrets.token_urlsafe(23)
    action = "redirect" if code else "delivered"
    with (
        viewer(channels, marker, old, action, [].append, [marker, old], []),
        form.launch(channels._open_window) as child,
    ):
        assert child.wait(timeout=10) == 0


def exercise(app, identity, lab, client, operation, code, secondary):
    marker = secrets.token_urlsafe(23)
    delivered = []

    def accept(where, value, save):
        delivered.append(where == identity.d and value == marker and not save)
        return delivered[-1]

    request = Request(identity.d, lambda: identity.d, accept, ttl=40)
    with (
        endpoint(app, identity, request, client) as (server, target),
        redirect(server, operation, code, marker, secondary),
    ):
        if client == "webkit":
            webkit(target, code, marker)
        else:
            chrome(lab, target, operation, code, marker)
        # A lost response is not proof of cancellation. The original request
        # already ran. Neither the UI nor the transport may submit again.
        assert delivered == ([True] if operation == "use" else [])
        assert request.status == ("used" if operation == "use" else "waiting")


def run():
    cases = [
        ("describe", 301),
        ("describe", 302),
        ("resume_input", 303),
        ("use", 307),
        ("use", 308),
        ("use", 0),
    ]
    with mini_lab() as (app, identity, lab):
        results = {}
        clients = ["local", "mini"]
        if sys.platform == "darwin":
            clients.append("webkit")
        for client in clients:
            secondary = []
            selected = cases if client != "webkit" else cases[-3:]
            for operation, code in selected:
                exercise(app, identity, lab, client, operation, code, secondary)
            results[client] = {
                "cases": len(selected),
                "secondary": len(secondary),
                "headers": sum(header for _, header, _ in secondary),
                "values": sum(value for _, _, value in secondary),
            }
        assert not app.launches.pending
    print(json.dumps(results))
    assert not any(result["secondary"] for result in results.values())


if __name__ == "__main__":
    run()
