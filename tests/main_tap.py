"""T45: tap a verified public link on the signed panel from a separate disposable Chrome."""

import base64
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

from main_bridge import ROUTES
from main_monitor import Task, browser, call, run, wait
from main_public_catalog import ORIGIN, START, check_source, history
from native_surface_chrome import ax_peer
from overlays_chrome import evaluate
from telegram_gestures import Touch


def exercise(home, provider, lab, post, identity, notices, *, endpoint, pin):
    route = ROUTES["telegram"]
    client = Task(home)
    try:
        opened = call(client, route, {"action": "open", "url": ORIGIN + START})
        assert opened["success"]
        (task,) = provider.independent.values()
        target = task.engine.target
        assert opened["target"] == target
        start, address = history(lab, task)
        assert address == ORIGIN + START
        check_source(lab, task, "Domains", "/domains", False)
        with (
            browser(local_cert_pin=pin) as phone,
            ax_peer(home.parent, task.engine.relay, target),
        ):
            assert phone.data != lab.data
            wire = phone.control.call
            tab = wire(
                "Target.createTarget", {"url": "about:blank", "newWindow": True}
            )["targetId"]
            sid = wire("Target.attachToTarget", {"targetId": tab, "flatten": True})[
                "sessionId"
            ]

            def js(expression):
                reply = wire(
                    "Runtime.evaluate",
                    {"expression": expression, "returnByValue": True},
                    sid,
                )
                return reply["result"].get("value")

            def screen(label):
                assert js("location.origin") == endpoint
                assert js(
                    "!location.hash && !localStorage.length && !sessionStorage.length && !document.cookie"
                )
                html = js("document.documentElement.outerHTML")
                assert not any(
                    s in html
                    for s in (
                        target,
                        identity.start,
                        START,
                        "/domains",
                        "tgWebAppData=",
                        signed,
                        signature,
                    )
                )
                assert js("document.documentElement.scrollWidth<=innerWidth")
                if os.getenv("OC_VIEW_AUDIT") == "yes":
                    with (Path.home() / ("tap-" + label + ".png")).open("xb") as out:
                        out.write(
                            base64.b64decode(
                                wire(
                                    "Page.captureScreenshot",
                                    {"captureBeyondViewport": True},
                                    sid,
                                )["data"]
                            )
                        )

            notice = call(client, route, {"action": "monitor"})
            assert notice["status"] == "monitor_sent"
            identity.start = notices.get(timeout=3).split("=")[-1]
            identity.now = int(time.time())
            assert post(identity.launch(43), "describe")[0] == 403
            signed = identity.launch()
            signature = signed.split("signature=", 1)[1].split("&", 1)[0][:60]
            assert len(signature) == 60
            wire(
                "Page.navigate",
                {"url": endpoint + "/#" + urlencode({"tgWebAppData": signed})},
                sid,
            )
            wait(lambda: js("!!document.querySelector('[data-action=pause]')"))
            assert post(signed, "describe")[0] == 403
            touch = Touch(wire, sid, js)
            wait(lambda: js("!!document.querySelector('canvas')?.width"))
            assert js("!document.querySelector('[data-direct]')")
            touch.tap("[data-action=pause]")
            wait(lambda: js("!!document.querySelector('[data-action=takeover]')"))
            touch.tap("[data-action=takeover]")
            wait(lambda: js("!!document.querySelector('[data-kind=follow]')"))
            assert task.phase == "paused" and task.panel.view()["takeover"]
            assert (
                call(client, route, {"action": "inspect"}).get("error") == "task_paused"
            )
            screen("before")
            assert js("""(()=>{
              const links=[...document.querySelectorAll('[data-direct=follow]')];
              const found=links.filter(b=>b.innerText.trim().endsWith('Domains'));
              const others=links.filter(b=>b.innerText.trim().endsWith('About'));
              if(found.length!==1||others.length!==1)return false;
              const b=found[0], neighbor=others[0].getBoundingClientRect();
              const box=b.getBoundingClientRect(), area=document.querySelector('canvas').getBoundingClientRect();
              window.previous=b;
              return box.width>=44&&box.height>=44&&box.left>=area.left&&box.right<=area.right&&
                  box.top>=area.top&&box.bottom<=area.bottom&&b.getAttribute('aria-label')==='Buka tautan · Domains'&&
                  neighbor.left>=box.right+5&&neighbor.width>=44&&neighbor.height>=44&&neighbor.right<=area.right;
            })()"""), "no unambiguous public Domains control on the reduced frame"
            check_source(lab, task, "Domains", "/domains", False)
            touch.tap('[data-direct=follow][aria-label="Buka tautan · Domains"]')
            wait(lambda: history(lab, task) == (start + 1, ORIGIN + "/domains"))
            wait(
                lambda: evaluate(
                    lab,
                    task,
                    "document.readyState==='complete' && document.querySelector('h1')?.innerText.trim()==='Domain Name Services'",
                )
            )
            wait(lambda: js("document.body.innerText.includes('Halaman baru di Tab')"))
            assert task.phase == "paused" and task.engine.target == target
            assert js("!previous.isConnected && (previous.click(), true)")
            wait(lambda: js("!!document.querySelector('canvas')?.width"))
            assert js("""![...document.querySelectorAll('[data-direct=follow]')]
                       .some(b=>b.innerText.trim().endsWith('Domains'))""")
            screen("arrived")
            touch.tap("[data-action=resume]")
            wait(
                lambda: (
                    task.phase == "active"
                    and js("!!document.querySelector('[data-action=pause]')")
                )
            )
            assert js(
                "!document.querySelector('[data-direct], [data-action=read_step]')"
            )
            assert js(
                "presses.start===4 && presses.end===4 && presses.click===4 && !presses.blocked"
            )
            inspect = call(client, route, {"action": "inspect"})
            assert inspect["success"] and inspect["target"] == target
            assert inspect["handback"] == {"agent_tab": "navigation_verified"}
            assert "handback" not in call(client, route, {"action": "inspect"})
            assert history(lab, task) == (start + 1, ORIGIN + "/domains")
            assert (
                task._handoff is None
                and task.router.catalog.list(ORIGIN) == []
                and notices.empty()
            )
            assert wire("Target.closeTarget", {"targetId": tab})["success"]
    finally:
        client.end()
    assert (
        task.phase == "stopped"
        and task.panel is None
        and post(signed, "describe")[0] == 403
    )
    return {
        "viewer_width": 390,
        "trusted_taps": 4,
        "public_navigations": 1,
        "adjacent_links": 2,
        "same_tab": True,
        "handback": "navigation_verified",
        "learning": 0,
        "cleanup": True,
    }


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), links=True, mobile=exercise)
