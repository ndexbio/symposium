#!/usr/bin/env python3
"""Offline tests for the gate's acceptance ordering.

    python test_gate.py

No server and no credentials: `order_submissions` is pure, and importing the gate contacts
nothing. Nothing here uploads, and nothing here needs a server.

Publication is strictly serial (spec 1.9). Every artifact gets its own `created` and is
validated against the record as it stands, so `order_submissions` returns a FLAT list: what
a pass considers, in the order it considers it. There are no publication units. An earlier
version grouped an Analysis with its outputs and stamped the group once, which produced two
artifacts with an identical `created` — exactly what spec 1.9 says cannot refer to each
other — and needed an ordering exemption on `produced_by` to be publishable at all.

An Analysis names no outputs. An artifact produced by one names it with `produced_by`, and
outputs are found by searching for that (spec 2.5). So an Analysis is complete on its own,
while an output can be too early: it waits for exactly one thing. Cases A-D pin that down.

Case E is the one that would not announce itself. A Ground carries its evidence address in
`citation`; reading any other key returns "" for every Ground rather than raising, and the
ordering then sees no evidential references at all. The Argument is stamped and validated
before the Data it grounds on, and the member is told their citation does not resolve.

Case F guards the regression this file was rewritten for: an output submitted BEFORE its
Analysis must still be ordered after it, never beside it.
"""

from __future__ import annotations

import contextlib
import io
import pathlib
import sys
import tempfile
import types

sys.path.insert(0, ".")
import gate  # noqa: E402
from data_io import DataError  # noqa: E402


def art(name, typ, objs=(), **header):
    return {
        "canonical": {
            "artifact": dict(name=name, type=typ, **header),
            "objects": list(objs),
            "relationships": [],
        },
        "uuid": name,
    }


def names(ordered):
    return [m["canonical"]["artifact"]["name"] for m in ordered]


GROUND = {
    "name": "g",
    "type": "Ground",
    "rationale": "r",
    "citation": "@a_data_v1.values#csv.row=X&col=Y",
}

CASES = [
    (
        "an Analysis alone is accepted; it names no outputs to wait for",
        [art("a_an_v1", "Analysis")],
        set(),
        ["a_an_v1"],
        [],
    ),
    (
        "an Analysis and its output pending together are ordered serially, Analysis first",
        [art("a_an_v1", "Analysis"), art("a_out_v1", "Data", produced_by="@a_an_v1")],
        set(),
        ["a_an_v1", "a_out_v1"],
        [],
    ),
    (
        "an output alone stands when its Analysis is already in the record",
        [art("a_out_v1", "Data", produced_by="@a_an_v1")],
        {"a_an_v1"},
        ["a_out_v1"],
        [],
    ),
    (
        "an output whose Analysis is nowhere is deferred, waiting for exactly one thing",
        [art("a_out_v1", "Data", produced_by="@a_an_v1")],
        set(),
        [],
        [["a_an_v1"]],
    ),
    (
        "acceptance order follows a Ground's `citation`, so evidence is stamped first",
        [art("a_arg_v1", "Argument", objs=[GROUND]), art("a_data_v1", "Data")],
        set(),
        ["a_data_v1", "a_arg_v1"],
        [],
    ),
    (
        "an output submitted before its Analysis is ordered after it, not beside it",
        [art("a_out_v1", "Data", produced_by="@a_an_v1"), art("a_an_v1", "Analysis")],
        set(),
        ["a_an_v1", "a_out_v1"],
        [],
    ),
]


def key_error_mid_pass(mode: str) -> tuple:
    """A pass whose sign-in worked and whose sync then meets a key that does not open."""

    class Shut:
        def __init__(self, *_args, **_kwargs):
            self.members = set()

        def once(self):
            raise DataError({"error": "The key is shut.", "key_error": "retry_unlock"})

    given, gate.Sync = gate.Sync, Shut
    try:
        with tempfile.TemporaryDirectory() as tmp:
            g = gate.Gate(dry=True)
            g.data = types.SimpleNamespace(require=lambda *a: None, access=lambda: None)
            g.mirror = types.SimpleNamespace(root=pathlib.Path(tmp))
            g.alone = contextlib.nullcontext
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                code = getattr(g, mode)()
    finally:
        gate.Sync = given
    return code, said.getvalue()


def lock_of(server_id: str, community: str, kind: str) -> pathlib.Path:
    g = gate.Gate(dry=True)
    g.context = {"server_id": server_id, "community": community, "handle": "keeper"}
    return g.locks(kind)


def locks_by_server() -> bool:
    """One community name on two data servers: a lock each, held side by side; sessions of
    one server share theirs."""
    a, b = "https://a.example.org:1", "https://b.example.org:1"
    kinds = ("lock", "watch.lock")
    paths = {lock_of(s, "lab", k) for s in (a, b) for k in kinds}
    return (
        len(paths) == 4
        and {p.parent for p in paths} == {gate.GATE_LOCKS}
        and lock_of(a, "Lab", "lock") == lock_of(a, "lab", "lock")
    )


def run():
    ok = 0
    for label, subs, record_names, want_order, want_deferred in CASES:
        ordered, deferred = gate.order_submissions(subs, record_names)
        got_o, got_d = names(ordered), [missing for _, missing in deferred]
        good = got_o == want_order and got_d == want_deferred
        ok += good
        print(f"  [{'ok ' if good else 'FAIL'}] {label}")
        if not good:
            print(f"         order    want {want_order}  got {got_o}")
            print(f"         deferred want {want_deferred}  got {got_d}")
    modes = ("once", "rebuild")
    for mode in modes:
        got = key_error_mid_pass(mode)
        good = got == (4, "! The key is shut.\n  key_error: retry_unlock\n")
        ok += good
        print(f"  [{'ok ' if good else 'FAIL'}] a key error during `{mode}` exits 4")
        if not good:
            print(f"         got {got}")
    good = locks_by_server()
    ok += good
    print(
        f"  [{'ok ' if good else 'FAIL'}] gates of one community name on two servers hold "
        "their own locks"
    )
    total = len(CASES) + len(modes) + 1
    print(f"\n{ok}/{total} gate cases behaved as specified")
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(run())
