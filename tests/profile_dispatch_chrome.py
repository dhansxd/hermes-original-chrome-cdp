"""V05: change a disposable profile after a real CDP round trip, before the next dispatch."""

import json
import os
import time
from contextlib import ExitStack, closing
from unittest.mock import patch

from isolated_chrome import Handler, browser, different_profile, server
from private_window import wait
from websockets.sync.client import connect

from profiles import get_profile, live_profile
from relay import CDPError, Connection


class Landing(Handler):
    hits = 0

    def do_GET(self):
        if self.path == "/destination":
            type(self).hits += 1
        super().do_GET()


def exercise(case, replace):
    # Each browser process owns an unrelated page plus only this case's test task.
    with browser(initialized=True, profile="Default") as lab, server(Landing) as url:
        before = lab.pages()
        assert len(before) == 1
        selected = get_profile("Default", lab.data)
        destination = url + "/destination"
        Landing.hits = 0
        error = ""
        writes = []
        held = []
        with (
            lab.task() as relay,
            closing(
                Connection(connect(relay.url, proxy=None), lambda _: None)
            ) as client,
        ):
            relay.profile_identity = selected.identity
            relay.check_device = live_profile(selected, lab.data)
            if case != "startup":
                assert len(client.call("Target.getTargets")["targetInfos"]) == 1
                assert relay.ready and relay.initial_target in relay.owned_pages
            original = Connection.call
            boundary = {
                "startup": "Target.setDiscoverTargets",
                "window": "Target.getTargets",
                "tab": "Page.createIsolatedWorld",
                "navigate": "Runtime.evaluate",
            }[case]

            with ExitStack() as stack:

                def observe(wire, method, params=None, *args, **kwargs):
                    data = params or {}
                    active = wire is relay.wire
                    if active and data.get("url") == destination:
                        writes.append(method)
                    reply = original(wire, method, params, *args, **kwargs)
                    if (
                        active
                        and not held
                        and method == boundary
                        and (
                            case != "navigate"
                            or data.get("expression") == "window.opener = null"
                        )
                    ):
                        # The browser exchanged real messages. Only pause the caller
                        # long enough to move its own test directory, never another PID.
                        held.append(method)
                        if replace:
                            stack.enter_context(different_profile(lab))
                    return reply

                stack.enter_context(patch.object(Connection, "call", observe))
                try:
                    if case == "startup":
                        client.call("Target.getTargets")
                    else:
                        client.call(
                            "Target.createTarget",
                            {"url": destination, "newWindow": case == "window"},
                        )
                except CDPError as exc:
                    error = str(exc)
                assert held == [boundary], (case, held)
                if not replace and case != "startup":
                    wait(lambda: Landing.hits == 1)
                else:
                    time.sleep(0.16)
                count = len(lab.pages() - before)
                assert before <= lab.pages()
                state = {
                    "case": case,
                    "replacement": replace,
                    "profile_denied": "profile was replaced" in error,
                    "ready": relay.ready,
                    "destinations": len(writes),
                    "hits": Landing.hits,
                    "owned": count,
                }
                assert not error or state["profile_denied"], (
                    case,
                    "unexpected refusal",
                )
                if replace and state["profile_denied"]:
                    # A second request while invalid must never replay the operation.
                    try:
                        client.call("Target.getTargets")
                    except CDPError as exc:
                        assert "profile was replaced" in str(exc)
                    else:
                        raise AssertionError("profile change ignored on next command")
                assert lab.pages() == before | relay.owned_pages
            assert get_profile("Default", lab.data).identity == selected.identity
        assert lab.pages() == before
        return state


def run():
    if (
        not __debug__
        or os.environ.get("OC_DISPOSABLE_TEST") != "yes"
        or "HERMES_HOME" in os.environ
    ):
        raise RuntimeError("disposable standalone home required")
    outcomes = []
    for replace in (True, False):
        for case in ("navigate", "tab", "window", "startup"):
            state = exercise(case, replace)
            outcomes.append(state)
            print(json.dumps(state), flush=True)
    for state in outcomes:
        changed = state["replacement"]
        startup = state["case"] == "startup"
        assert state["profile_denied"] == changed, state
        assert state["ready"] == (not startup or not changed), state
        assert (
            state["destinations"] == state["hits"] == int(not changed and not startup)
        ), state
        assert state["owned"] == 1 + int(
            not startup and (not changed or state["case"] == "navigate")
        ), state
    print(
        json.dumps(
            {
                "cases": len(outcomes),
                "denied": 4,
                "unrelated_pages_preserved": 8,
                "cleanup": True,
            }
        )
    )


if __name__ == "__main__":
    run()
