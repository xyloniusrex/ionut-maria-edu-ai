"""The timeout rules, checked.

    docker compose exec backend python tests/timeouts.py

(or `docker compose run --rm backend python tests/timeouts.py` when nothing
is running).

No test framework, for the same reason `frontend/src/slideArrange.test.ts`
has none: the repo has no runner, and a file that runs under plain python
is cheaper to keep working than a dependency nobody else uses. Exits
non-zero on failure.

Why these particular cases: every one of them is a generation that used to
be killed while it was working, or a stall that has to keep being caught.
The rule under all of them is the same — *nothing* limits how long a
generation may take, only how long it may go quiet:

  - the wait for the first token is its own, much longer allowance, since
    it covers connecting plus however long a reasoning model thinks
    before its first character;
  - after one sign of life, only silence counts;
  - post-processing measures silence since the last agent step, not total
    elapsed time.

Fast (a few seconds): the real timeouts are replaced by fractions of a
second, and nothing here touches the network.
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.routers import generate as g  # noqa: E402

FAILURES: list = []


def check(name: str, got, want) -> None:
    if got != want:
        FAILURES.append(f"{name}: got {got!r}, want {want!r}")
        print(f"FAIL {name}: got {got!r}, want {want!r}")
    else:
        print(f"ok   {name}: {got!r}")


async def _ticker(gaps):
    """One item after each gap, in seconds — a stand-in for a model
    streaming tokens at an uneven pace."""
    for gap in gaps:
        await asyncio.sleep(gap)
        yield ("content", "x")


async def _drain(gaps, idle, first):
    items = 0
    try:
        async for _ in g._with_idle_timeout(_ticker(gaps), idle, first_timeout=first):
            items += 1
        return items, "completed"
    except asyncio.TimeoutError:
        return items, "TIMEOUT"


class _Skill:
    """A `finalize` that takes `seconds` and reports `beats` agent steps,
    evenly spread — so `beats=1` is a long silence and `beats=8` is a
    pipeline that keeps saying what it is doing."""

    def __init__(self, seconds: float, queue: asyncio.Queue, beats: int):
        self.seconds, self.queue, self.beats = seconds, queue, beats

    async def finalize(self, raw, ctx):
        for _ in range(self.beats):
            await asyncio.sleep(self.seconds / max(self.beats, 1))
            self.queue.put_nowait(
                {"phase": "agent", "agent": "a", "label": "l", "step": "s", "status": "ok"}
            )
        return "RESULT"


async def _finalize(total: float, beats: int, budget: float):
    queue: asyncio.Queue = asyncio.Queue()
    result = None
    try:
        async for event in g._finalize_with_progress(_Skill(total, queue, beats), "", None, queue, budget):
            if not isinstance(event, bytes):
                result = event
        return result or "no result"
    except asyncio.TimeoutError:
        return "TIMEOUT"


async def main() -> None:
    # --- the streamed call ------------------------------------------------
    # The regression this whole change exists for: the upstream call is made
    # lazily, on the first read, so a model that thinks for a while before
    # its first token used to be charged against the stall timeout.
    check("slow first token, then fast", await _drain([1.5, 0.1, 0.1], 0.5, 3.0), (3, "completed"))
    # A connection that never produces anything still has to fail.
    check("first token past its own allowance", await _drain([2.0], 0.5, 1.0), (0, "TIMEOUT"))
    # And a stream that dies halfway still has to fail, at the right point.
    check("stall after output", await _drain([0.1, 0.1, 2.0], 0.5, 3.0), (2, "TIMEOUT"))
    # Steady but slow: 6s of streaming under a 0.5s stall timeout. There is
    # no total budget, so this completes.
    check("slow but never quiet", await _drain([0.3] * 20, 0.5, 3.0), (20, "completed"))

    # --- post-processing --------------------------------------------------
    # Four seconds of work under a one-second budget. As a *total* budget
    # this died at one second; as a silence budget it finishes, because
    # every agent step resets the clock.
    check("long work, steady reports", await _finalize(4.0, 8, 1.0), "RESULT")
    # The same four seconds with nothing reported: a genuine stall.
    check("long work, no reports", await _finalize(4.0, 1, 1.0), "TIMEOUT")

    # --- the derived allowances ------------------------------------------
    # The first-token allowance is never below its floor, and scales with a
    # raised stall timeout rather than being overtaken by it.
    check("first-token allowance at the default", g._first_token_timeout(60), 240.0)
    check("first-token allowance has a floor", g._first_token_timeout(20), 180.0)
    check("first-token allowance scales up", g._first_token_timeout(120), 480.0)


if __name__ == "__main__":
    asyncio.run(main())
    if FAILURES:
        raise SystemExit(f"\n{len(FAILURES)} check(s) failed")
    print("\nALL PASS")
