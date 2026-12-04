import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, delete, select, text
from sqlalchemy.orm import Session

from app.projects import service
from app.projects.models import Project
from app.tasks.models import Task

LOCK_WAIT_TIMEOUT_SECONDS = 5


@pytest.fixture
def committed_project(engine: Engine) -> Iterator[int]:
    """Committed rows, visible to other connections (the rolled-back `session` can't do that)."""
    with Session(engine) as session:
        project = Project(name="Shared")
        session.add(project)
        session.commit()
        project_id = project.id
    yield project_id
    with Session(engine) as session:
        session.execute(delete(Task).where(Task.project_id == project_id))
        session.execute(delete(Project).where(Project.id == project_id))
        session.commit()


def wait_for_blocked_query(engine: Engine) -> None:
    with engine.connect() as connection:
        deadline = time.monotonic() + LOCK_WAIT_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            waiting = connection.scalar(text("SELECT count(*) FROM pg_locks WHERE NOT granted"))
            if waiting:
                return
            time.sleep(0.01)
    pytest.fail("Delete never waited for the assignment's lock")


def delete_in_own_session(engine: Engine, project_id: int) -> None:
    with Session(engine) as session:
        service.delete_project(session, project_id)


def test_delete_waits_for_concurrent_task_assignment(
    engine: Engine, committed_project: int
) -> None:
    with Session(engine) as assigning, ThreadPoolExecutor(max_workers=1) as executor:
        service.get_project(assigning, committed_project, lock="share")
        assigning.add(Task(title="Assigned meanwhile", project_id=committed_project))
        assigning.flush()

        deleting = executor.submit(delete_in_own_session, engine, committed_project)
        wait_for_blocked_query(engine)
        assigning.commit()

        with pytest.raises(service.ProjectHasTasksError):
            deleting.result(timeout=LOCK_WAIT_TIMEOUT_SECONDS)

    with Session(engine) as session:
        assert session.scalar(select(Project.id).where(Project.id == committed_project))
