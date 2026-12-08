from typing import List

from pydantic_settings import BaseSettings

# Where the app's own frontend runs. Every browser-facing check below
# (CORS, the terminal websocket's Origin check) defaults to exactly these,
# so a page on any other site cannot drive this backend from the
# teacher's browser.
DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"

# Host names this backend answers to. Checked on every request so a DNS
# rebinding attack (evil.example re-pointed at 127.0.0.1, which makes the
# attacker's page same-origin with this server and sidesteps CORS) gets a
# 400 instead of the teacher's Desktop files.
DEFAULT_HOSTS = "localhost,127.0.0.1"


def _split(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseSettings):
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    cors_origins: str = DEFAULT_ORIGINS
    allowed_hosts: str = DEFAULT_HOSTS

    class Config:
        env_file = ".env"
        extra = "ignore"

    @property
    def origins(self) -> List[str]:
        """The browser origins allowed to call the API. A literal "*" (the
        old default) is no longer honoured: it let any website read the
        teacher's Desktop through /api/download and drive every endpoint,
        so it falls back to the local frontend instead."""
        origins = [o.rstrip("/") for o in _split(self.cors_origins) if o != "*"]
        return origins or _split(DEFAULT_ORIGINS)

    @property
    def hosts(self) -> List[str]:
        return _split(self.allowed_hosts) or _split(DEFAULT_HOSTS)


settings = Settings()
