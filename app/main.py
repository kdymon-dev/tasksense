from fastapi import FastAPI
from slowapi.errors import RateLimitExceeded

from app.auth.router import router as auth_router
from app.core.config import settings
from app.core.rate_limit import limiter, rate_limit_exceeded_handler
from app.projects.router import router as projects_router
from app.tasks.router import router as tasks_router

app = FastAPI(title=settings.app_name)
app.state.limiter = limiter
app.exception_handler(RateLimitExceeded)(rate_limit_exceeded_handler)
app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(tasks_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
