from openai import AsyncOpenAI, OpenAI

from .config import settings
from .services import settings_store


def _api_key() -> str:
    api_key = settings_store.get_api_key() or settings.nvidia_api_key
    if not api_key:
        raise RuntimeError(
            "Nu există o cheie API NVIDIA configurată. Adaug-o în secțiunea "
            "Setări din interfață, sau în fișierul .env."
        )
    return api_key


def get_client() -> OpenAI:
    return OpenAI(base_url=settings.nvidia_base_url, api_key=_api_key())


def get_async_client() -> AsyncOpenAI:
    return AsyncOpenAI(base_url=settings.nvidia_base_url, api_key=_api_key())
