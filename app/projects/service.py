from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.projects.models import Project
from app.tasks.models import Task


class ProjectNotFoundError(Exception):
    def __init__(self, project_id: int) -> None:
        super().__init__(f"Project {project_id} not found")
        self.project_id = project_id


class ProjectHasTasksError(Exception):
    def __init__(self, project_id: int) -> None:
        super().__init__(f"Project {project_id} has tasks")
        self.project_id = project_id


# Deleting a project and assigning a task to it lock the project row, so they run one after
# the other: the delete takes FOR UPDATE before checking for tasks, an assignment takes FOR SHARE
# before writing `tasks.project_id` (shared locks don't block each other). Each path takes only
# this one lock, so there is no lock order to keep. Without it, the losing request hit the FK
# and failed with a 500.
LOCK_MODES: dict[Literal["share", "update"], bool | dict[str, bool]] = {
    "share": {"read": True},
    "update": True,
}


def get_project(
    session: Session, project_id: int, *, lock: Literal["share", "update"] | None = None
) -> Project:
    project = session.get(
        Project, project_id, with_for_update=LOCK_MODES[lock] if lock is not None else None
    )
    if project is None:
        raise ProjectNotFoundError(project_id)
    return project


def delete_project(session: Session, project_id: int) -> None:
    project = get_project(session, project_id, lock="update")
    has_tasks = session.scalar(select(Task.id).where(Task.project_id == project_id).limit(1))
    if has_tasks is not None:
        raise ProjectHasTasksError(project_id)
    session.delete(project)
    session.commit()
