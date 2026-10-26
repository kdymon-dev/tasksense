from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.core.database import SessionDep
from app.projects.models import Project
from app.projects.schemas import ProjectCreate, ProjectRead, ProjectUpdate
from app.tasks.models import Task

router = APIRouter(prefix="/projects", tags=["projects"])


def get_project_or_404(session: SessionDep, project_id: int) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    return project


@router.get("", response_model=list[ProjectRead])
def list_projects(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Project]:
    query = select(Project).order_by(Project.id).limit(limit).offset(offset)
    return list(session.scalars(query))


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, session: SessionDep) -> Project:
    project = Project(**payload.model_dump())
    session.add(project)
    session.commit()
    return project


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(project_id: int, session: SessionDep) -> Project:
    return get_project_or_404(session, project_id)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(project_id: int, payload: ProjectUpdate, session: SessionDep) -> Project:
    project = get_project_or_404(session, project_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, field, value)
    session.commit()
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, session: SessionDep) -> None:
    has_tasks = session.scalar(select(Task.id).where(Task.project_id == project_id).limit(1))
    if has_tasks is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Project has tasks")
    session.delete(get_project_or_404(session, project_id))
    session.commit()
