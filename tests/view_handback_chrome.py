"""T45: a scroll or disclosure on another tab does not authorize its new account or document."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from isolated_chrome import browser, server
from private_chrome import local_tls
from private_window import wait
from reading_chrome import Page, tab

from original_engine.distribution import Distribution
from original_engine.panel import Panel
from original_engine.task import Identity, Task


def run(runtime):
    if not __debug__ or os.environ.get("OC_DISPOSABLE_TEST") != "yes":
        raise RuntimeError("disposable test host required")
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Page, tls=tls) as site,
        server(Page, tls=tls) as other,
        lab.task() as relay,
    ):
        task = Task(
            Identity(Path(tmp), "session", "handoff", "local", "Default"),
            Distribution(runtime).python(),
            relay,
        )

        def native(session, target, *, report=False):
            return (
                session is relay and target in relay.owned_pages and target not in busy
            )

        busy = set()
        holds = []
        try:
            first = task.perform("open", url=other + "/first")["target"]
            second = task.perform("new_tab", url=other + "/second")["target"]
            agent = task.perform("new_tab", url=site + "/agent")["target"]
            js, scroll, current = [
                tab(lab, target) for target in (first, second, agent)
            ]
            panel = Panel(task, "42", revoke=lambda p: None)
            ctl = panel.bind(100, 100)
            panel.view()

            def cmd(name, **params):
                result = ctl.receive("42", name, dict(revision=panel.seq, **params))
                assert all(
                    value not in result for value in (Page.marker, first, second, agent)
                )
                return result

            def select(target):
                assert cmd("select", slot=panel.slots[target]) == "selected"

            def offer(name):
                raw = cmd("preview")
                assert "salt" not in raw and "receipt" not in raw and "stamp" not in raw
                frame = json.loads(raw)
                index = next(
                    i for i, entry in enumerate(frame["choices"]) if entry[0] == name
                )
                return {
                    "revision": panel.seq,
                    "serial": frame["serial"],
                    "index": index,
                }

            def change(name):
                command = offer(name)
                assert ctl.receive("42", "read_step", command) == "view_changed"
                assert ctl.receive("42", "read_step", command) == "stale"
                return command

            def held(reason):
                result = cmd("resume")
                assert result == "reconcile" and task.phase == "paused", (
                    reason,
                    result,
                )
                assert task.engine.target == agent and not task._handback
                holds.append(reason)

            with patch("original_engine.reading._native_ready", side_effect=native):
                assert cmd("pause") == "paused" and cmd("takeover") == "taken"
                select(first)
                change("expand")
                wait(lambda: js("report.open && openings===1"))
                select(second)
                old = change("down")
                assert scroll("scrollY>0")
                select(agent)
                original = json.dumps(Page.marker)
                assert js("document.querySelector('p').textContent='Different';true")
                held("changed account in first tab")
                assert cmd("cancel") == "closed"
                ctl = panel.bind(101, 101)
                assert cmd("takeover") == "reconcile"
                held("renewed controller")
                assert ctl.receive("42", "read_step", old) == "stale"
                assert js(
                    "document.querySelector('p').textContent=" + original + ";true"
                )
                assert cmd("takeover") == "taken"
                for run_js, markup in (
                    (scroll, "<dialog open>Continue</dialog>"),
                    (js, '<input autocomplete="one-time-code">'),
                    (scroll, '<p aria-label="Akun">Other</p>'),
                ):
                    assert run_js(
                        "document.body.insertAdjacentHTML('beforeend',"
                        + json.dumps(markup)
                        + ");true"
                    )
                    held("verification, dialog or conflicting account")
                    assert run_js("document.body.lastElementChild.remove();true")
                busy.add(second)
                held("native surface in second tab")
                busy.clear()
                assert scroll("document.querySelector('p').hidden=true")
                stale = offer("expand")
                assert ctl.receive("42", "read_step", stale) == "reconcile"
                held("hidden account")
                assert scroll("document.querySelector('p').hidden=false;true")
                assert current("!report.open && !presses && !scrollY")
                assert js("openings===1 && !presses") and scroll(
                    "scrollY>0 && !presses"
                )
                assert cmd("resume") == "resumed"
                result = task.perform("inspect")
                assert result["target"] == agent and result["handback"] == {
                    "other_tabs": "view_requested"
                }
                assert Page.marker not in json.dumps(result)
                assert task.router.catalog.list(other) == []

                # A later view must not downgrade exact evidence of a link
                # followed on the same tab. A replaced path blocks handback.
                assert cmd("pause") == "paused" and cmd("takeover") == "taken"
                select(first)
                change("collapse")
                assert js("""(()=>{
                   const a=document.createElement('a');
                   a.textContent='Help';a.href='/linked';
                   a.style='display:inline-block;padding:12px';
                   a.addEventListener('click',()=>sessionStorage.links=1+Number(sessionStorage.links||0));
                   document.querySelector('main').prepend(a);return true;
                })()""")
                change("follow")
                assert js("location.pathname==='/linked' && sessionStorage.links==='1'")
                change("down")
                select(agent)
                assert js("history.replaceState({},'', '/different');true")
                held("changed route after link and scroll")
                assert js("history.replaceState({},'', '/linked');true")
                assert cmd("resume") == "resumed"
                result = task.perform("inspect")
                assert result["target"] == agent and result["handback"] == {
                    "other_tabs": "navigation_verified"
                }
                assert js("sessionStorage.links==='1' && scrollY>0 && !presses")
                assert not task.router.catalog.list(other)

                # Even when the new document renders identical content, its previous action is not proof.
                assert cmd("pause") == "paused" and cmd("takeover") == "taken"
                select(second)
                change("up")
                select(agent)
                previous = scroll("performance.timeOrigin")
                assert scroll("setTimeout(()=>location.reload(),10);true")
                wait(
                    lambda: scroll(
                        "document.readyState==='complete' && performance.timeOrigin!=="
                        + str(previous)
                    )
                )
                held("same address and account, different document")
                assert cmd("stop") == "stopped" and task.phase == "stopped"
                assert ctl.receive("42", "read_step", old) == "stale"
        finally:
            task.stop()
    assert len(holds) == 9
    print(
        json.dumps(
            {
                "tabs": 3,
                "held": len(holds),
                "blocked_repeat": True,
                "recovered": 2,
                "view_link_view": True,
                "reload_held": True,
                "learned": 0,
            }
        )
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
