"""V39: check an actual file-analysis form, separately from selection and publication.

Only a generated non-private .txt file can be selected. Without --receipt
the package only selects it and the network guard admits no POST at all.
"""

import argparse
import json
import os
import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import browser
from public_transfer_chrome import bound

ORIGIN = "https://file-metadata-microservice.freecodecamp.rocks"
DESTINATION = ORIGIN + "/api/fileanalyse"

# The installed package drives the real page. No replacement form, direct HTTP
# client, injected file content, network response replacement or generic inputs.
PROGRAM = '''
source = Path(inputs['file'])
meta = dict(name=source.name, type='text/plain', size=source.stat().st_size)
check = """((action,meta)=>{
 const origin='https://file-metadata-microservice.freecodecamp.rocks';
 if(location.origin!==origin || window.top!==window || document.readyState!=='complete')return false;
 if(document.querySelector('dialog[open],[role=dialog],[aria-modal=true],[popover]:popover-open,iframe,input[type=password]'))return false;
 if(action==='receipt'){
    if(location.href!==origin+'/api/fileanalyse'||document.contentType!=='application/json')return false;
    const output=document.querySelector('pre');
    if(!output)return false;
    try{
       const result=JSON.parse(output.innerText);
       return result.name===meta.name&&result.type===meta.type&&result.size===meta.size;
    }catch{return false}
 }
 if(location.href!==origin+'/'||document.forms.length!==1||
    document.querySelector('h1')?.innerText.trim()!=='API Project: File Metadata Microservice')return false;
 const form=document.forms[0], file=form.querySelector('#inputfield'), button=form.querySelector('#button');
 if(!file||!button||file.type!=='file'||file.name!=='upfile'||file.multiple||
    button.type!=='submit'||button.value!=='Upload'||form.elements.length!==2||
    form.method!=='post'||form.action!==origin+'/api/fileanalyse'||form.target||
    form.enctype!=='multipart/form-data'||button.matches('[formaction],[formtarget],[formmethod]'))return false;
 for(const el of [file,button]){
   const r=el.getBoundingClientRect();
   if(!el.checkVisibility()||el.matches(':disabled')||el.form!==form||
      document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)!==el)return false;
 }
 if(action==='empty')return file.files.length===0;
 const f=file.files[0];
 if(file.files.length!==1||f.name!==meta.name||f.type!==meta.type||f.size!==meta.size)return false;
 if(action==='send')button.click();
 return true;
})"""

def probe(action):
    return js(check+'('+json.dumps(action)+','+json.dumps(meta)+')') is True

sent = []
def inspect():
    if not sent:
        return 'ready' if probe('selected') else 'held'
    until=time.monotonic()+12
    while time.monotonic()<until:
        try:
            if probe('receipt'):return 'verified'
        except Exception:
            pass
        time.sleep(.1)
    return 'held'

def submit():
    if sent:raise RuntimeError('replay')
    sent.append(True)
    try:
        probe('send')
    except Exception:
        # Navigation may have invalidated the renderer before the reply.
        # Only inspect the receipt; never submit a second time.
        pass

result={'status':'held'}
if probe('empty'):
    upload_file('#inputfield',inputs['file'])
    if inputs['submit']:
        result=effect('file_analysis','metadata',source.name,inspect,submit)
    else:
        result={'status':inspect()}
'''


class Network:
    """Admit one exact multipart navigation. Observe the response outside the job."""

    def __init__(self, lab, executor, enabled):
        self.wire = lab.control
        self.executor = executor
        self.enabled = enabled
        self.sid = None
        self.frame = None
        self.posts = 0
        self.request = None
        self.responses = []
        self.pending = []

    def track(self, relay):
        assert self.sid is None and relay.owned_pages == {relay.initial_target}
        self.sid = self.wire.call(
            "Target.attachToTarget", {"targetId": relay.initial_target, "flatten": True}
        )["sessionId"]
        self.frame = self.wire.call("Page.getFrameTree", {}, self.sid)["frameTree"][
            "frame"
        ]["id"]
        self.wire.on_event = self.event
        self.wire.call("Network.enable", {}, self.sid)
        self.wire.call("Fetch.enable", {}, self.sid)

    def event(self, message):
        if message.get("sessionId") != self.sid:
            return
        data = message.get("params", {})
        if message["method"] == "Fetch.requestPaused":
            # Never block the one CDP reader on a round trip.
            self.pending.append(self.executor.submit(self.allow, data))
        if (
            message["method"] == "Network.responseReceived"
            and data["response"]["url"] == DESTINATION
        ):
            info = data["response"]
            self.responses.append(
                (
                    data["requestId"],
                    data.get("frameId"),
                    info["status"],
                    info["mimeType"],
                    info.get("fromDiskCache", False)
                    or info.get("fromServiceWorker", False),
                )
            )

    def allow(self, data):
        request = data["request"]
        allow = request["method"] == "GET" and request["url"] in (
            ORIGIN + "/",
            ORIGIN + "/public/style.css",
            ORIGIN + "/favicon.ico",
        )
        if request["method"] == "POST":
            self.posts += 1
            headers = {k.lower(): v for k, v in request["headers"].items()}
            allow = (
                self.enabled
                and self.posts == 1
                and request["url"] == DESTINATION
                and data.get("frameId") == self.frame
                and data["resourceType"] == "Document"
                and data.get("networkId")
                and headers.get("content-type", "").startswith(
                    "multipart/form-data; boundary="
                )
            )
            if allow:
                self.request = data["networkId"]
        args = {"requestId": data["requestId"]}
        if not allow:
            args["errorReason"] = "BlockedByClient"
        self.wire.call(
            "Fetch.continueRequest" if allow else "Fetch.failRequest", args, self.sid
        )

    def verify(self, name, size):
        for future in self.pending:
            future.result(timeout=4)
        if not self.enabled:
            assert self.posts == 0 and not self.responses
            return
        assert self.posts == 1 and self.request
        assert self.responses == [
            (self.request, self.frame, 200, "application/json", False)
        ]
        body = self.wire.call(
            "Network.getResponseBody", {"requestId": self.request}, self.sid
        )
        assert not body["base64Encoded"] and len(body["body"]) < 1024
        receipt = json.loads(body["body"])
        assert receipt == {"name": name, "size": size, "type": "text/plain"}, (
            "metadata mismatch"
        )


def run(runtime, submit):
    if (
        not __debug__
        or os.environ.get("OC_DISPOSABLE_TEST") != "yes"
        or "HERMES_HOME" in os.environ
    ):
        raise RuntimeError("disposable standalone test home required")
    with (
        TemporaryDirectory() as tmp,
        ThreadPoolExecutor(max_workers=1) as pool,
        browser(public_metadata=True) as lab,
    ):
        workspace = Path(tmp).resolve()
        text = workspace / ("browser-check-" + secrets.token_hex(6) + ".txt")
        payload = b"Original Chrome file analysis test.\n" * 3
        with text.open("xb") as handle:
            handle.write(payload)
        network = Network(lab, pool, submit)
        verified = False
        status = None
        try:
            with bound(
                lab,
                workspace,
                runtime,
                ORIGIN,
                "/",
                PROGRAM,
                {"file": str(text), "submit": submit},
                track=network.track,
                expected=None,
            ) as (result, sid):
                assert set(result) == {"status"}
                status = result["status"]
                frame = lab.control.call("Page.getFrameTree", {}, sid)["frameTree"][
                    "frame"
                ]
                assert frame["id"] == network.frame
                assert frame["url"] == (DESTINATION if submit else ORIGIN + "/")
                network.verify(text.name, len(payload))
                verified = submit
                assert status == ("verified" if submit else "ready")
                if submit:
                    with closing(
                        sqlite3.connect(
                            (workspace / "automations.sqlite3").as_uri() + "?mode=ro",
                            uri=True,
                        )
                    ) as db:
                        assert db.execute(
                            "SELECT verified FROM effects"
                        ).fetchall() == [(1,)]
        finally:
            print(
                json.dumps(
                    {
                        "job": status,
                        "metadata_match": verified,
                        "attempted": network.posts,
                        "admitted": int(bool(network.request)),
                        "http_status": [r[2] for r in network.responses],
                    }
                )
            )
    print(
        json.dumps(
            {
                "selection": 1,
                "received": int(submit),
                "bytes": len(payload),
                "same_frame": True,
                "verified_ledger": submit,
                "cleanup": True,
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("runtime", type=Path)
    parser.add_argument(
        "--receipt",
        action="store_true",
        help="send one generated file to the metadata form",
    )
    args = parser.parse_args()
    run(args.runtime.resolve(), args.receipt)
