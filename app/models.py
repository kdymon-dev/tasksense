"""Model registry: importing this module registers every model on Base.metadata."""

from app.projects.models import Project
from app.tasks.models import Task, TaskStatus

__all__ = ["Project", "Task", "TaskStatus"]
