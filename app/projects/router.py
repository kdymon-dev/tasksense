from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.auth.dependencies import CurrentUserDep
from app.core.database import SessionDep
from app.projects import service
from app.projects.models import Project
from app.projects.schemas import ProjectCreate, ProjectRead, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["projects"])


def get_project_or_404(session: SessionDep, project_id: int, owner_id: int) -> Project:
    try:
        return service.get_project(session, project_id, owner_id=owner_id)
    except service.ProjectNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found") from None


@router.get("", response_model=list[ProjectRead])
def list_projects(
    session: SessionDep,
    user: CurrentUserDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Project]:
    query = (
        select(Project)
        .where(Project.owner_id == user.id)
        .order_by(Project.id)
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(query))


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, session: SessionDep, user: CurrentUserDep) -> Project:
    project = Project(**payload.model_dump(), owner_id=user.id)
    session.add(project)
    session.commit()
    return project


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(project_id: int, session: SessionDep, user: CurrentUserDep) -> Project:
    return get_project_or_404(session, project_id, user.id)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: int, payload: ProjectUpdate, session: SessionDep, user: CurrentUserDep
) -> Project:
    project = get_project_or_404(session, project_id, user.id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, field, value)
    session.commit()
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, session: SessionDep, user: CurrentUserDep) -> None:
    try:
        service.delete_project(session, project_id, owner_id=user.id)
    except service.ProjectNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found") from None
    except service.ProjectHasTasksError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Project has tasks") from None
