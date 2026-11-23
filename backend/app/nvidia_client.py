from openai import OpenAI

from .config import settings


def get_client() -> OpenAI:
    if not settings.nvidia_api_key:
        raise RuntimeError(
            "NVIDIA_API_KEY nu este configurat. Adaugă-l în fișierul .env."
        )
    return OpenAI(base_url=settings.nvidia_base_url, api_key=settings.nvidia_api_key)
