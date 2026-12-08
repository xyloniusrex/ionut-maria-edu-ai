import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from .config import settings
from .routers import generate, memories, models, plugins, settings as settings_router
from .routers import skills, terminal
from .services import model_finder

# Without this, every `logger.info` in this app is dropped: uvicorn
# configures its own loggers and leaves the root logger at WARNING, so
# the lines that explain a degraded generation — "agent slide_writer
# attempt 1/2 on <model> failed", "post-processing finished in 158s" —
# were written and then thrown away. The window running `docker compose
# up` is the only diagnostic surface this app has; a failed generation
# showing nothing there but `200 OK` is how a plain NameError in our own
# code came to be reported to the teacher as "the NVIDIA API call
# failed".
logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s:    %(name)s: %(message)s",
)
# httpx logs one INFO line per request, which on a thirty-call generation
# buries every line that actually says something. The SDK's own errors
# still surface — they are raised, not logged.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Re-measures the models in the background when the stored results
    # are missing, older than a week, or from a different key. A no-op
    # otherwise — so the dev server's reload-on-save does not re-probe.
    model_finder.start()
    yield


app = FastAPI(title="Asistent Educațional AI", version="0.1.0", lifespan=lifespan)

if "*" in settings.cors_origins:
    logging.getLogger(__name__).warning(
        "CORS_ORIGINS=* is ignored (it let any website use this backend); allowing only %s",
        ", ".join(settings.origins),
    )

# Order matters: the host check is added last so it runs first, before
# CORS has a chance to answer a rebinding attacker's preflight.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.hosts)

app.include_router(models.router)
app.include_router(generate.router)
app.include_router(settings_router.router)
app.include_router(memories.router)
app.include_router(skills.router)
app.include_router(plugins.router)
app.include_router(terminal.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
