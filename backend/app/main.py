from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import generate, memories, models, plugins, settings as settings_router
from .routers import skills, terminal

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
