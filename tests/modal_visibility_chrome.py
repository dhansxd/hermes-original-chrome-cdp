"""V41: rendered modals can veto a task even outside its actionable tree."""

import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from frame_decisions_chrome import INSTALL
from isolated_chrome import browser, server
from overlays_chrome import Site, blocked, evaluate, rules
from private_chrome import local_tls
from private_window import wait

from original_engine.continuity import wait_for
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.panel import Panel
from original_engine.task import Identity, Task

# Leave both the task's Report and the configured first-party preference exposed.
# Hit testing those controls alone cannot prove there is no decision outstanding.
MOUNT = """kind=>{
  const host=document.createElement('oc-dialog');
  window.holder=host;document.body.append(host);
  if(kind.includes('shadow'))host.setAttribute('aria-hidden','true');
  let root=kind.includes('shadow')?host.attachShadow({mode:'open'}):host;
  if(kind.includes('frame')){
    const f=document.createElement('iframe');
    f.style='position:fixed;top:105px;left:10px;width:205px;height:98px';
    f.title='Question';root.append(f);
    if(kind==='excluded-frame'||kind==='parked-frame')f.inert=true;
    if(kind==='parked-frame')f.style.left='-5000px';
    if(kind.startsWith('inline-')){f.inert=true;f.style.position='static'}
    root=f.contentDocument.body;
  }
  const html=kind.startsWith('native');
  const box=root.ownerDocument.createElement(html?'dialog':'aside');
  root.append(box);window.question=box;
  box.style='position:fixed;top:6px;left:110px;bottom:auto;right:auto;background:white;'+
      'padding:4px;width:75px;z-index:8';
  if(!html)box.setAttribute('role','dialog');
  box.setAttribute('aria-label','Cookies');
  box.innerHTML='<button type="button">Necessary</button>';
  box.firstChild.onclick=()=>actions.push('question');
  if(kind.startsWith('inline-'))box.style.position='static';
  if(kind==='inline-modal-frame')box.setAttribute('aria-modal','true');
  if(kind==='aria'||kind==='frame')box.setAttribute('aria-hidden','true');
  if(kind==='inert')host.inert=true;
  if(kind==='alert'){box.setAttribute('role','alertdialog');host.inert=true}
  if(kind==='modal'){box.removeAttribute('role');box.setAttribute('aria-modal','true');host.inert=true}
  if(kind==='override'){host.hidden=true;host.style.display='block'}
  if(kind==='native-excluded'){box.setAttribute('aria-hidden','true');box.open=true}
  if(kind==='native-transparent'){box.style.opacity=0;box.showModal()}
  if(kind==='native-closed')box.show(),box.close();
  if(kind==='parked'){box.setAttribute('aria-hidden','true');box.style.left='-5000px'}
  if(kind==='passive'){box.setAttribute('role','status');box.textContent='Connected'}
  if(kind==='dismissed')host.hidden=true;
  if(kind==='transparent'){box.style.opacity=0;box.setAttribute('aria-hidden','true')}
  const rect=box.getBoundingClientRect();
  if(kind==='parked-frame')return root.ownerDocument.defaultView.frameElement.getBoundingClientRect().right>0;
  return box.matches(':modal')||(
      box.checkVisibility({opacityProperty:true,visibilityProperty:true})&&
      rect.width>0&&rect.height>0&&rect.right>0&&rect.bottom>0);
}"""

HELD = (
    "aria",
    "inert",
    "alert",
    "modal",
    "override",
    "native-excluded",
    "native-transparent",
    "shadow",
    "frame",
    "excluded-frame",
    "shadow-frame",
    "inline-modal-frame",
)
CLEAR = (
    "passive",
    "native-closed",
    "parked",
    "parked-frame",
    "dismissed",
    "inline-frame",
    "transparent",
)


def run(runtime):
    if not __debug__ or os.environ.get("OC_DISPOSABLE_TEST") != "yes":
        raise RuntimeError("disposable test home required")
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as site,
    ):
        before = lab.pages()
        report = {
            "origin": site,
            "action": "reports.open",
            "label": "Report",
            "expect": "Report ready",
        }
        cookie = {
            "origin": site,
            "action": "dialog.choose",
            "area": "Cookies",
            "label": "Necessary",
            "expect": "Saved",
        }

        @contextmanager
        def page(name, path="/changed"):
            with lab.task() as relay:
                task = Task(
                    Identity(Path(tmp) / name, "chat", name, "local", "Default"),
                    python,
                    relay,
                )
                try:
                    task.perform("open", url=site + path)
                    yield task, lambda expr: evaluate(lab, task, expr)
                finally:
                    task.stop()
            assert lab.pages() == before

        def mount(js, kind):
            visible = js("(" + MOUNT + ")(" + json.dumps(kind) + ")")
            assert visible == (kind in HELD or kind in ("passive", "inline-frame")), kind

        failures = []
        for kind in HELD + CLEAR:
            with page(kind) as (task, js):
                mount(js, kind)
                state = task.perform("inspect")["state"]
                try:
                    result = task.perform("act", intent=report)
                    outcome = "ok" if result["success"] else result["status"]
                except EngineError as exc:
                    outcome = str(exc)
                expected = kind in HELD
                info = (state.get("interruption"), outcome, js("actions"))
                if info != (
                    ("dialog_pending", "dialog_pending", [])
                    if expected
                    else (None, "ok", ["report"])
                ):
                    failures.append((kind, *info))
                    continue
                if expected:
                    assert not task.router.catalog.list(site)
                    blocked(task, "dialog_pending", "new_tab", url=site + "/changed")
                    assert js("holder.remove();true")
                    assert task.perform("act", intent=report)["success"]
                    assert js("actions") == ["report"]
        with page("stack", "/stack") as (task, js):
            # The page temporarily excludes the lower layer while its
            # foreground HTML modal is awaiting its own configured choice.
            assert js("""base.setAttribute('aria-hidden','true');
              detail.querySelector('button').addEventListener('click',()=>base.removeAttribute('aria-hidden'));
              detail.matches(':modal') && base.matches(':modal')""")
            task.router.dialog_preferences = rules(site)
            try:
                task.perform("act", intent=report)
            except EngineError as exc:
                failures.append(("stack", str(exc)))
            if js("actions") != ["detail", "base", "report"]:
                failures.append(("stack_order", js("actions")))
        print(
            json.dumps(
                {
                    "held": len(HELD),
                    "controls": len(CLEAR),
                    "stack": 1,
                    "failures": failures,
                }
            ),
            flush=True,
        )
        assert not failures

        with page("stack-top", "/stack") as (task, js):
            assert js(
                """detail.setAttribute('aria-hidden','true');detail.matches(':modal')"""
            )
            task.router.dialog_preferences = rules(site)
            blocked(task, "dialog_pending", "act", intent=report)
            blocked(task, "dialog_pending", "act", intent=cookie)
            assert js("actions") == []
            assert js("detail.removeAttribute('aria-hidden');true")
            assert task.perform("act", intent=report)["success"]
            assert js("actions") == ["detail", "base", "report"]

        for scope in ("top", "frame"):
            with page(
                "paired-" + scope, "/cookie" if scope == "top" else "/changed"
            ) as (task, js):
                task.router.dialog_preferences = rules(site)
                choice = cookie
                if scope == "frame":
                    assert js(INSTALL)
                    wait(
                        lambda: js(
                            '!!(notice.contentDocument?.querySelector("section") && work.contentWindow.actions)'
                        )
                    )
                    task.router.dialog_preferences[site]["Cookies"]["frame"] = "Notice"
                    choice = dict(cookie, frame="Notice")
                mount(js, "shadow-frame")
                blocked(task, "dialog_pending", "act", intent=report)
                blocked(task, "dialog_pending", "act", intent=choice)
                assert not task.router.decisions.pending and js("actions") == []
                if scope == "frame":
                    assert js("notice.contentWindow.actions") == []
                assert js("holder.remove();true")
                assert task.perform("act", intent=report)["success"]
                if scope == "frame":
                    assert js("notice.contentWindow.actions") == ["cookie"]
                    assert js("actions") == ["report"]
                else:
                    assert js("actions") == ["cookie", "report"]

        with page("handback") as (task, js):
            panel = Panel(task, "owner", revoke=lambda _: None)
            ctl = panel.bind(100, 100)
            panel.view()

            def ask(name):
                return ctl.receive("owner", name, {"revision": panel.seq})

            assert json.loads(ask("preview"))["boxes"]
            assert ask("pause") == "paused"
            mount(js, "shadow")
            assert ask("preview") == "hidden"
            assert ask("resume") == "reconcile" and task.phase == "paused"
            assert js("holder.remove();true")
            assert ask("resume") == "resumed"
            assert json.loads(ask("preview"))["boxes"]
            assert js("actions") == []

        with page("proof") as (task, js):
            signals = []
            assert js(
                """document.body.insertAdjacentHTML('beforeend','<p aria-label="Akun">Tester</p>');true"""
            )
            mount(js, "excluded-frame")

            def announce(signal):
                signals.append(signal)
                assert js("holder.remove();true")

            proof = {
                "origin": site,
                "expect": "Welcome",
                "account": "Tester",
                "seconds": 3,
            }
            result = wait_for(task, proof, interval=0.05, announce=announce)
            assert signals == ["dialog_pending"] and result["status"] == "verified"
            assert js("actions") == [] and result["submits"] == 0

        print(
            json.dumps(
                {
                    "paired": 2,
                    "blocked_top": True,
                    "protected_view": True,
                    "handback": True,
                    "delayed_proof": True,
                    "cleanup": True,
                }
            )
        )


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
