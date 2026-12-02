from openai import AsyncOpenAI, OpenAI

from .config import settings
from .errors import E_AUTH_MISSING, HarnessError
from .services import settings_store


def _api_key() -> str:
    api_key = settings_store.get_api_key() or settings.nvidia_api_key
    if not api_key:
        raise HarnessError(E_AUTH_MISSING)
    return api_key


def get_client() -> OpenAI:
    return OpenAI(base_url=settings.nvidia_base_url, api_key=_api_key())


def get_async_client() -> AsyncOpenAI:
    return AsyncOpenAI(base_url=settings.nvidia_base_url, api_key=_api_key())
