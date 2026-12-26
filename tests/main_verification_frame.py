"""V25/V27/V31: do not hand a task back on an optimistic parent heading during verification."""

import json
import os
import secrets
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from unittest.mock import patch

from isolated_chrome import Handler
from main_bridge import ROUTES
from main_channels import (
    Task,
    TestSession,
    browser,
    call,
    local_tls,
    server,
    test_host,
    transport,
    wait,
)
from overlays_chrome import evaluate
from viewport_chrome import settings


class Portal(Handler):
    """Loopback only. An external test event can settle the site; no code or password is entered."""

    def do_POST(self):
        type(self).posts += 1
        self.send_error(405)

    def do_GET(self):
        if self.path == "/":
            body = """<!doctype html><h1>Dashboard</h1><p aria-label="Account">Example</p>
            <iframe src="/confirm"></iframe><script>
            window.addEventListener('load',async()=>{
              const reply=await fetch('/outcome',{cache:'no-store'});
              if(!reply.ok)return;
              document.querySelector('p').innerText=await reply.text();
              document.querySelector('iframe').remove();
            })</script>"""
        elif self.path == "/confirm":
            body = (
                "<!doctype html><label>"
                + self.marker
                + '<input autocomplete="one-time-code"></label>'
            )
        elif self.path == "/outcome":
            if not self.release.wait(12):
                return self.send_error(408)
            body = self.account
        else:
            return self.send_error(404)
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def check(home, lab, provider, notices, pool, tls, channel, route, expected):
    client = Task(home)
    try:
        state = call(client, route, {"action": "inspect"})
        target = state["target"]
        (task,) = provider.independent.values()
        wire = lab.control.call
        gate = threading.Event()
        marker = secrets.token_hex(24)

        class TestPortal(Portal):
            release = gate
            account = "Other" if expected == "account_mismatch" else "Example"
            posts = 0

        TestPortal.marker = marker
        with server(TestPortal, tls=tls) as origin:
            sid = wire("Target.attachToTarget", {"targetId": target, "flatten": True})[
                "sessionId"
            ]
            try:
                wire("Page.navigate", {"url": origin + "/"}, sid)
            finally:
                wire("Target.detachFromTarget", {"sessionId": sid})

            def visible():
                return evaluate(
                    lab,
                    task,
                    """document.readyState==='complete'&&
                    document.querySelector('h1')?.innerText==='Dashboard'&&
                    frames[0]?.document.querySelector('input')?.checkVisibility()===true""",
                )

            try:
                wait(visible)
                inspection = call(client, route, {"action": "inspect"})
                assert inspection["state"]["interruption"] == "private_or_verification"
                proof = {
                    "origin": origin,
                    "expect": "Dashboard",
                    "account": "Example",
                    "seconds": 7,
                }
                result = pool.submit(
                    call, client, route, {"action": "wait_for", "proof": proof}
                )
                wait(
                    lambda: (
                        result.done()
                        or task.observation_signal == "verification_pending"
                    )
                )
                assert not result.done() and task.phase == "observing"
                assert task.engine.relay.private_phase and not task.engine.relay.clients
                notice = None
                if channel == "telegram":
                    notice = notices.get(timeout=3)
                    assert "https://t.me/test_bot?startapp=" in notice
                    status = task.panel.view()
                    assert (
                        status["private"]
                        and status["attention"] == "verification_pending"
                    )
                    assert marker not in json.dumps(status)
                # More than the normal gap between two positive checks. The
                # parent remains stable the entire time, but the child is open.
                time.sleep(0.8)
                assert visible() and not result.done() and notices.empty()
            finally:
                gate.set()
            outcome = result.result(timeout=10)
            assert outcome["site_result"] == outcome["status"] == expected
            assert outcome["success"] == (expected == "verified")
            assert outcome["submits"] == TestPortal.posts == 0
            assert outcome["notified"] == (channel == "telegram") and notices.empty()
            assert task.phase == ("active" if expected == "verified" else "unconfirmed")
            assert task.engine.target == target and not task.engine.relay.private_phase
            assert marker not in json.dumps([state, inspection, notice, outcome])
            assert not any(
                marker.encode() in f.read_bytes()
                for f in home.rglob("*")
                if f.is_file()
            )
    finally:
        client.end()


def run(runtime):
    if not __debug__ or os.environ.get("OC_DISPOSABLE_TEST") != "yes":
        raise RuntimeError("disposable test home required")
    with TemporaryDirectory() as tmp:
        home = Path(tmp) / "host"
        pem = Path(tmp) / "tls.pem"
        root = Path(__file__).resolve().parents[1]
        notices = Queue()
        config = {"execution_mode": "independent", "engine_runtime": str(runtime)}
        with (
            local_tls(export=pem) as (tls, pin),
            browser(initialized=True, local_cert_pin=pin) as lab,
            transport(notices),
        ):
            config["private_telegram"] = settings(pem)
            wait(lambda: (lab.data / "Local State").is_file())
            before = lab.pages()

            def factory(data, profile, *, profile_identity, desktop, check_device):
                assert data == lab.data and profile == "Default" and desktop is None
                session = TestSession(lab)
                session.profile_identity = profile_identity
                session.check_device = check_device
                return session

            with test_host(home, root, settings=config, discover=True) as provider:
                provider.data = lab.data
                with (
                    patch.object(
                        sys.modules[type(provider).__module__], "ChromeSession", factory
                    ),
                    ThreadPoolExecutor(max_workers=1) as pool,
                ):
                    for name, route in ROUTES.items():
                        for expected in ("verified", "account_mismatch"):
                            check(
                                home,
                                lab,
                                provider,
                                notices,
                                pool,
                                tls,
                                name,
                                route,
                                expected,
                            )
                            assert (
                                not provider.sessions
                                and not provider.independent
                                and lab.pages() == before
                            )
    print(
        json.dumps(
            {
                "channels": sorted(ROUTES),
                "held": 6,
                "verified": 3,
                "mismatch": 3,
                "submits": 0,
                "notices": 2,
                "cleanup": True,
            }
        )
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
