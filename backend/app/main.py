import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import generate, memories, models, plugins, settings as settings_router
from .routers import skills, terminal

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

app = FastAPI(title="Asistent Educațional AI", version="0.1.0")

origins = ["*"] if settings.cors_origins == "*" else settings.cors_origins.split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
