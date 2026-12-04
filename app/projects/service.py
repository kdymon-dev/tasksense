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


def get_project(session: Session, project_id: int) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise ProjectNotFoundError(project_id)
    return project


def delete_project(session: Session, project_id: int) -> None:
    project = get_project(session, project_id)
    has_tasks = session.scalar(select(Task.id).where(Task.project_id == project_id).limit(1))
    if has_tasks is not None:
        raise ProjectHasTasksError(project_id)
    session.delete(project)
    session.commit()
