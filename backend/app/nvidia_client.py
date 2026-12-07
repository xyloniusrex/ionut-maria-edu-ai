from typing import Optional

from openai import AsyncOpenAI, OpenAI

from .config import settings
from .errors import E_AUTH_MISSING, HarnessError
from .services import settings_store

# The OpenAI SDK's own default is a 600-second read timeout. Nothing in
# this app wants that: an NVIDIA endpoint that accepts the connection and
# then goes quiet would hold a request open for ten minutes while the UI
# sat on a spinner with nothing to show. Every client built here carries a
# real deadline instead.
#
# The streaming generation path does NOT rely on this — it has its own,
# better idle timeout (`generate._with_idle_timeout`), which tolerates a
# slow-but-active model. This covers the calls that aren't streamed: the
# model list, and the illustration subagents.
DEFAULT_REQUEST_TIMEOUT_SECONDS = 90.0

# Listing models is a metadata call that is either fast or broken; waiting
# longer than this just leaves the model picker empty for longer.
MODELS_LIST_TIMEOUT_SECONDS = 12.0


def _api_key() -> str:
    api_key = settings_store.get_api_key() or settings.nvidia_api_key
    if not api_key:
        raise HarnessError(E_AUTH_MISSING)
    return api_key


def get_client(timeout: Optional[float] = DEFAULT_REQUEST_TIMEOUT_SECONDS) -> OpenAI:
    return OpenAI(base_url=settings.nvidia_base_url, api_key=_api_key(), timeout=timeout)


def get_async_client(timeout: Optional[float] = DEFAULT_REQUEST_TIMEOUT_SECONDS) -> AsyncOpenAI:
    """`timeout` is a whole-request deadline in seconds. Pass None only for
    a streamed call that installs its own idle timeout — a stream's total
    duration is legitimately unbounded as long as tokens keep arriving."""
    return AsyncOpenAI(base_url=settings.nvidia_base_url, api_key=_api_key(), timeout=timeout)
