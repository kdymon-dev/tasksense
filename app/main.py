from fastapi import FastAPI

from app.config import settings
from app.routers import projects, tasks

app = FastAPI(title=settings.app_name)
app.include_router(tasks.router)
app.include_router(projects.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
