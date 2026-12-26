"""T25/T28: consistent site proof and handback on public-looking pages with private fields."""

import json
import os
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import browser, server
from overlays_chrome import Site, blocked, evaluate
from private_chrome import local_tls
from private_window import wait

from original_engine.continuity import wait_for
from original_engine.distribution import Distribution
from original_engine.panel import Panel
from original_engine.preview import read_layout
from original_engine.private_session import prompt
from original_engine.task import Identity, Task

CASES = {
    "shadow_expiry": ("shadow", "select", "section-card billing cc-exp-month"),
    "aria_code": ("aria", "input", "one-time-code"),
    "aria_frame": ("aria-frame", "input", "one-time-code"),
    "aria_shadow": ("aria-shadow", "password", ""),
    "inert_shadow_frame": ("inert-shadow-frame", "password", ""),
    "frame_code": ("frame", "input", "one-time-code"),
    "frame_password": ("frame", "password", ""),
    "frame_shadow": ("frame-shadow", "input", "current-password"),
    "shadow_frame": ("shadow-frame", "input", "one-time-code"),
    "nested_frame": ("frame-frame", "password", ""),
    "revealed": ("", "input", "current-password"),
    "signup": ("", "input", "section-registration new-password"),
    "textarea": ("", "textarea", "one-time-code"),
    "payment": ("", "input", "section-card billing cc-number"),
    "security_code": ("", "input", "cc-csc"),
    "shadow_payment": ("shadow", "input", "section-pay cc-csc"),
    "frame_payment": ("frame", "input", "billing cc-number"),
}

ATTACH = """([path,type,hint])=>{
 const host=document.createElement('div');
 host.id='holder';
 document.body.append(host);
 let area=host;
 for(const step of path.split('-').filter(Boolean)){
    if(step==='aria'||step==='inert'){
      area.setAttribute(step==='aria'?'aria-hidden':'inert','true');
      continue;
    }
    const child=document.createElement(step==='frame'?'iframe':'oc-step');
    if(step==='frame')child.style='display:block;width:230px;height:95px';
    area.append(child);
    area=step==='frame'?child.contentDocument.body:child.attachShadow({mode:'open'});
 }
 const field=document.createElement(type==='password'?'input':type);
 if(type==='password')field.type='password';
 if(hint)field.setAttribute('autocomplete',hint);
 area.append(field);
 return field.checkVisibility()&&field.getBoundingClientRect().width>0;
}"""

REMOVE = "document.getElementById('holder')?.remove();true"


def exercise(task, lab, site, case):
    def js(exp):
        return evaluate(lab, task, exp)

    def insert():
        assert js("(" + ATTACH + ")(" + json.dumps(CASES[case]) + ")")

    target = task.perform("open", url=site + "/passive")["target"]
    account = secrets.token_hex(18)
    assert js(
        "const n=document.createElement('p');n.setAttribute('aria-label','Akun');"
        "n.innerText=" + json.dumps(account) + ";document.body.append(n);true"
    )
    proof = {"origin": site, "expect": "Welcome", "account": account, "seconds": 3}
    report = {
        "origin": site,
        "action": "reports.open",
        "label": "Report",
        "expect": "Report ready",
    }
    assert read_layout(task.engine, target, site)
    insert()
    signals = []

    def observed(signal):
        signals.append(signal)
        assert task.phase == "observing" and task.engine.relay.private_phase
        assert js("actions") == []
        assert js(REMOVE)

    outcome = wait_for(task, proof, interval=0.05, announce=observed)
    assert signals == ["verification_pending"], (
        case,
        "did not wait for private field",
        outcome["status"],
    )
    assert outcome["status"] == "verified" and outcome["submits"] == 0
    assert account not in json.dumps(outcome)
    panel = Panel(task, "owner", revoke=lambda _: None)
    ctl = panel.bind(100, 100)
    panel.view()

    def ask(action):
        return ctl.receive("owner", action, {"revision": panel.seq})

    assert json.loads(ask("preview"))["boxes"]
    assert ask("pause") == "paused"
    insert()
    assert ask("resume") == "reconcile" and task.phase == "paused", (
        case,
        "returned too soon",
    )
    assert js(REMOVE)
    wait(lambda: not js("window.length"))
    assert ask("resume") == "resumed" and task.phase == "active"
    insert()
    assert ask("preview") == "hidden", (case, "preview visible")
    inspected = task.perform("inspect")
    assert inspected["state"]["interruption"] == "private_or_verification"
    assert account not in json.dumps(inspected)
    blocked(task, "private_or_verification", "act", intent=report)
    assert not js("actions") and not task.router.catalog.list(site)
    assert js(REMOVE)
    assert not task.perform("inspect")["state"].get("interruption")
    assert task.perform("act", intent=report)["success"]
    assert js("actions") == ["report"] and task.engine.target == target


def check_late_field(task, lab, site):
    task.perform("open", url=site + "/passive")
    assert evaluate(
        lab,
        task,
        """(()=>{
       const form=document.createElement('form');
       form.method='post';
       form.innerHTML='<input type="password" aria-label="Document">';
       form.oninput=()=>mark('input');form.onsubmit=e=>{e.preventDefault();mark('submit')};
       document.body.append(form);
       return true;
    })()""",
    )
    marker = secrets.token_hex(18)

    def present(request):
        assert task.engine.relay.private_phase and not task.engine.relay.clients
        assert evaluate(
            lab, task, "(" + ATTACH + ")(" + json.dumps(CASES["frame_shadow"]) + ")"
        )
        assert request.receive("owner", "use", marker) == "destination_changed"
        assert request.receive("owner", "use", marker) == "inactive"
        return request.status

    result = prompt(
        task,
        "owner",
        {
            "origin": site,
            "purpose": "document",
            "kind": "password",
            "field": "Document",
        },
        present,
    )
    assert not result["success"] and result["status"] == "destination_changed"
    assert result["storage"] == "not_requested" and marker not in json.dumps(result)
    assert evaluate(
        lab, task, "!actions.length&&!document.querySelector('input').value"
    )
    assert task.pending is None and not task.engine.relay.private_phase


def check_siblings(task, lab, site):
    def js(exp):
        return evaluate(lab, task, exp)

    task.perform("open", url=site + "/passive")
    assert js("""(()=>{
      for(const name of ['Work','Check']){
        const f=document.createElement('iframe');
        f.title=name;f.src='/passive';
        f.style='width:265px;height:140px';
        document.body.append(f);
      }
      return true;
    })()""")
    wait(lambda: js("!!(frames[0].actions && frames[1].actions)"))
    report = {
        "origin": site,
        "action": "reports.open",
        "label": "Report",
        "expect": "Report ready",
        "frame": "Work",
    }
    assert js("""(()=>{
       const d=frames[1].document;
       const field=d.createElement('input');
       field.autocomplete='section-mobile ONE-TIME-CODE';d.body.prepend(field);
       return field.checkVisibility();
    })()""")
    blocked(task, "private_or_verification", "act", intent=report)
    assert js("[actions,frames[0].actions,frames[1].actions]") == [[], [], []]
    # A field no longer rendered is different from a visible but aria-hidden field.
    assert js("frames[1].document.querySelector('input').hidden=true")
    assert not task.perform("inspect")["state"].get("interruption")
    assert task.perform("act", intent=report)["success"]
    assert js("[actions,frames[0].actions,frames[1].actions]") == [[], ["report"], []]


def check_public(task, lab, site):
    task.perform("open", url=site + "/passive")
    assert evaluate(
        lab,
        task,
        """(()=>{
       document.body.insertAdjacentHTML('beforeend',
         '<input autocomplete="section-cc-number billing postal-code">'+
         '<input type="search" autocomplete="off"><input type="email" autocomplete="username">'+
         '<textarea autocomplete="street-address"></textarea>');
       return true;
    })()""",
    )
    assert not task.perform("inspect")["state"].get("interruption")
    assert read_layout(task.engine, task.engine.target, site)
    result = wait_for(
        task, {"origin": site, "expect": "Welcome", "seconds": 2}, interval=0.05
    )
    assert result["success"] and not result["notified"] and result["submits"] == 0
    assert evaluate(lab, task, "actions") == []
    # An excluded subtree cannot supply an account or an actionable dialog.
    # CSS-hidden fields should not delay the site result.
    assert evaluate(
        lab,
        task,
        """(()=>{
           const host=document.createElement('oc-inactive');
           host.setAttribute('aria-hidden','true');
           document.body.append(host);
           const root=host.attachShadow({mode:'open'});
           root.innerHTML='<input type=password style="display:none"><iframe></iframe>';
           const d=root.querySelector('iframe').contentDocument;
           d.body.innerHTML='<dialog open><button>Accept</button></dialog>'+
             '<p aria-label="Account">Inactive</p><input autocomplete="one-time-code" hidden>';
           return d.querySelector('button').checkVisibility();
        })()""",
    )
    assert not task.perform("inspect")["state"].get("interruption")
    outcome = wait_for(
        task, {"origin": site, "expect": "Welcome", "seconds": 2}, interval=0.05
    )
    assert outcome["success"] and not outcome["notified"] and outcome["submits"] == 0
    assert evaluate(lab, task, "actions") == []


def run(runtime):
    if not __debug__ or os.getenv("OC_DISPOSABLE_TEST") != "yes":
        raise RuntimeError("requires disposable tests")
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as root,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as site,
    ):
        initial = lab.pages()
        checks = {
            "late": check_late_field,
            "siblings": check_siblings,
            "public": check_public,
        }
        for case in [*CASES, *checks]:
            with lab.task() as relay:
                home = Path(root) / case
                home.mkdir()
                task = Task(
                    Identity(home, "chat", case, "local", "Default"), python, relay
                )
                try:
                    if case in checks:
                        checks[case](task, lab, site)
                    else:
                        exercise(task, lab, site, case)
                finally:
                    task.stop()
            assert lab.pages() == initial
    print(
        json.dumps(
            {
                "cases": len(CASES) + len(checks),
                "controls": list(checks),
                "proof_holds": len(CASES),
                "preview_holds": len(CASES),
                "resume_holds": len(CASES),
                "private_actions": 0,
                "post_resolution": len(CASES),
            }
        )
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
