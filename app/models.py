"""Model registry: importing this module registers every model on Base.metadata."""

from app.auth.models import AuthSession, RefreshToken, User
from app.projects.models import Project
from app.tasks.models import Task, TaskStatus

__all__ = ["AuthSession", "Project", "RefreshToken", "Task", "TaskStatus", "User"]
