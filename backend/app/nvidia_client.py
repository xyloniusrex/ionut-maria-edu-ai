from typing import Optional

from openai import AsyncOpenAI, OpenAI

from .config import settings
from .errors import E_AUTH_MISSING, HarnessError
from .services import settings_store

# No deadline on anything that is part of generating material.
#
# The SDK's own default is a 600-second read timeout, and this app used to
# replace it with a tighter one. Both were wrong for the same reason: a
# model that takes a long time is not a model that has failed, and the
# only thing a deadline here can do is throw away work the teacher is
# waiting for. A reasoning model on a long prompt genuinely runs for
# minutes, and there is no number that tells "slow" apart from "stuck"
# from out here.
#
# So generation has exactly one stop: the ⏹ button. Pressing it aborts the
# HTTP request, which the server sees as a disconnect and which cancels
# the whole pipeline (see routers/generate.py).
#
# `timeout=None` is passed explicitly — the SDK's "not given" default is
# the 600s one, so leaving it out would quietly reinstate a deadline.
NO_TIMEOUT = None

# The one exception, and it is not a generation: listing models is a
# metadata call made on page load to fill the picker. It cannot interrupt
# anything a teacher is waiting on, and without a deadline a hung one
# leaves the picker empty forever with nothing to retry.
MODELS_LIST_TIMEOUT_SECONDS = 12.0


def _api_key() -> str:
    api_key = settings_store.get_api_key() or settings.nvidia_api_key
    if not api_key:
        raise HarnessError(E_AUTH_MISSING)
    return api_key


def get_client(timeout: Optional[float] = NO_TIMEOUT) -> OpenAI:
    """No deadline by default. `timeout` is only ever passed by the model
    list (see `MODELS_LIST_TIMEOUT_SECONDS`)."""
    return OpenAI(base_url=settings.nvidia_base_url, api_key=_api_key(), timeout=timeout)


def get_async_client(timeout: Optional[float] = NO_TIMEOUT) -> AsyncOpenAI:
    """No deadline: a generation runs until the model finishes or the
    teacher presses ⏹."""
    return AsyncOpenAI(base_url=settings.nvidia_base_url, api_key=_api_key(), timeout=timeout)
