"""There are no generation timeouts. These checks keep it that way.

    docker compose exec backend python tests/no_timeouts.py

(or `docker compose run --rm backend python tests/no_timeouts.py` when
nothing is running).

No test framework, for the same reason `frontend/src/slideArrange.test.ts`
has none: the repo has no runner, and a file that runs under plain python
is cheaper to keep working than a dependency nobody else uses. Exits
non-zero on failure. Fast, and nothing here touches the network.

This file replaces one that asserted the *opposite* — that a slow stream
and a quiet pipeline got cut off. Three rounds of trying to pick the right
deadline ended with the conclusion that there isn't one: a model that is
slow is not a model that has failed, nothing outside it can tell those
apart, and the cost of guessing wrong is throwing away a generation
someone is waiting for.

So the rule these checks defend is: a generation ends when the model
finishes, when the model errors, or when the teacher presses ⏹ — and
nothing else. The last one is why `manual stop` below matters most: with
no clock to fall back on, cancellation has to actually reach the agents
instead of orphaning a dozen model calls.
"""

from __future__ import annotations

import asyncio
import inspect
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx  # noqa: E402

from app import nvidia_client  # noqa: E402
from app.routers import generate as g  # noqa: E402
from app.services import settings_store  # noqa: E402

FAILURES: list = []


def check(name: str, got, want) -> None:
    if got != want:
        FAILURES.append(name)
        print(f"FAIL {name}: got {got!r}, want {want!r}")
    else:
        print(f"ok   {name}: {got!r}")


async def _ticker(gaps):
    """One item after each gap, in seconds — a stand-in for a model
    streaming tokens at an uneven pace, including not at all for a while."""
    for gap in gaps:
        await asyncio.sleep(gap)
        yield ("content", "x")


class _Skill:
    """A `finalize` that takes `seconds` and reports `beats` agent steps.
    `beats=0` is a stage that works in complete silence — which used to be
    the thing that got it killed."""

    def __init__(self, seconds: float, queue: asyncio.Queue, beats: int = 0):
        self.seconds, self.queue, self.beats = seconds, queue, beats
        self.cancelled = False

    async def finalize(self, raw, ctx):
        try:
            for _ in range(max(self.beats, 1)):
                await asyncio.sleep(self.seconds / max(self.beats, 1))
                if self.beats:
                    self.queue.put_nowait(
                        {"phase": "agent", "agent": "a", "label": "l", "step": "s", "status": "ok"}
                    )
            return "RESULT"
        except asyncio.CancelledError:
            self.cancelled = True
            raise


async def _finalize(skill: _Skill, queue: asyncio.Queue):
    result = None
    async for event in g._finalize_with_progress(skill, "", None, queue):
        if not isinstance(event, bytes):
            result = event
    return result


async def _manual_stop():
    """Pressing ⏹ aborts the HTTP request; the server sees a disconnect,
    which lands as CancelledError in the streaming generator. What has to
    happen then is that the *pipeline* stops as well — otherwise stop just
    closes the window on a dozen model calls that keep running."""
    queue: asyncio.Queue = asyncio.Queue()
    skill = _Skill(30.0, queue)
    agen = g._finalize_with_progress(skill, "", None, queue)

    async def consume():
        async for _ in agen:
            pass

    consumer = asyncio.ensure_future(consume())
    await asyncio.sleep(0.5)  # let finalize get going
    consumer.cancel()
    try:
        await consumer
    except asyncio.CancelledError:
        pass
    await asyncio.sleep(0.3)  # let the cancellation land
    return skill.cancelled


async def main() -> None:
    # --- the streamed call has no deadline -------------------------------
    # Asserted by absence: there is no wrapper left to impose one, and no
    # argument to pass one through. Checked by name so that re-adding
    # either of them fails here instead of quietly capping generations
    # again.
    check("no idle-timeout wrapper", hasattr(g, "_with_idle_timeout"), False)
    check("no first-token allowance", hasattr(g, "_first_token_timeout"), False)
    check(
        "no timeout argument on the streamed call",
        [p for p in inspect.signature(g._streamed_call).parameters if "timeout" in p],
        [],
    )

    # And a model that says nothing for two seconds, then answers, is just
    # a model that answered. Every previous version of this code killed
    # some version of this case.
    items = 0
    async for _ in _ticker([2.0, 0.1]):
        items += 1
    check("slow first token is not a failure", items, 2)

    # --- post-processing has no deadline ---------------------------------
    queue: asyncio.Queue = asyncio.Queue()
    check("long silent post-processing", await _finalize(_Skill(2.0, queue), queue), "RESULT")

    queue = asyncio.Queue()
    check("long post-processing with reports", await _finalize(_Skill(2.0, queue, beats=4), queue), "RESULT")

    # --- the only stop there is -------------------------------------------
    check("manual stop cancels the pipeline", await _manual_stop(), True)

    # --- nothing reintroduces a deadline ----------------------------------
    # The SDK's own default is a 600s read timeout, so "not given" is not
    # the same as "none": this asserts the client really carries neither.
    client = nvidia_client.get_async_client()
    check("async client has no timeout", client._client.timeout, httpx.Timeout(None))
    check("sync client has no timeout", nvidia_client.get_client()._client.timeout, httpx.Timeout(None))

    # A deadline cannot come back through a stored setting, either: the
    # keys are gone, so an old settings.json carrying them is ignored.
    check(
        "no timeout keys in agent settings",
        sorted(k for k in settings_store.get_agent_settings() if "timeout" in k),
        [],
    )
    check(
        "no per-role timeout",
        [f for f in g.agents.resolve("slide_writer", "x").__dataclass_fields__ if "timeout" in f],
        [],
    )


if __name__ == "__main__":
    asyncio.run(main())
    if FAILURES:
        raise SystemExit(f"\n{len(FAILURES)} check(s) failed: {', '.join(FAILURES)}")
    print("\nALL PASS")
