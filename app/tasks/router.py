from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.auth.dependencies import CurrentUserDep
from app.core.database import SessionDep
from app.projects import service as project_service
from app.tasks.models import Task, TaskStatus
from app.tasks.schemas import TaskCreate, TaskRead, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["tasks"])


def get_task_or_404(session: SessionDep, task_id: int, owner_id: int) -> Task:
    """Another user's task is reported as not found."""
    task = session.scalar(select(Task).where(Task.id == task_id, Task.owner_id == owner_id))
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return task


def ensure_project_exists(session: SessionDep, project_id: int | None, owner_id: int) -> None:
    if project_id is None:
        return
    try:
        project_service.get_project(session, project_id, owner_id=owner_id, lock="share")
    except project_service.ProjectNotFoundError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            [
                {
                    "loc": ["body", "project_id"],
                    "msg": "Project not found",
                    "type": "project_not_found",
                }
            ],
        ) from None


@router.get("", response_model=list[TaskRead])
def list_tasks(
    session: SessionDep,
    user: CurrentUserDep,
    status_filter: Annotated[TaskStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Task]:
    query = (
        select(Task).where(Task.owner_id == user.id).order_by(Task.id).limit(limit).offset(offset)
    )
    if status_filter is not None:
        query = query.where(Task.status == status_filter)
    return list(session.scalars(query))


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, session: SessionDep, user: CurrentUserDep) -> Task:
    ensure_project_exists(session, payload.project_id, user.id)
    task = Task(**payload.model_dump(), owner_id=user.id)
    session.add(task)
    session.commit()
    return task


@router.get("/{task_id}", response_model=TaskRead)
def get_task(task_id: int, session: SessionDep, user: CurrentUserDep) -> Task:
    return get_task_or_404(session, task_id, user.id)


@router.patch("/{task_id}", response_model=TaskRead)
def update_task(
    task_id: int, payload: TaskUpdate, session: SessionDep, user: CurrentUserDep
) -> Task:
    task = get_task_or_404(session, task_id, user.id)
    changes = payload.model_dump(exclude_unset=True)
    ensure_project_exists(session, changes.get("project_id"), user.id)
    for field, value in changes.items():
        setattr(task, field, value)
    session.commit()
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, session: SessionDep, user: CurrentUserDep) -> None:
    session.delete(get_task_or_404(session, task_id, user.id))
    session.commit()
