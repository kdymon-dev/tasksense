from fastapi import FastAPI

from app.core.config import settings
from app.projects.router import router as projects_router
from app.tasks.router import router as tasks_router

app = FastAPI(title=settings.app_name)
app.include_router(projects_router)
app.include_router(tasks_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
