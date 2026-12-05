from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.projects.models import Project
from app.tasks.models import Task, TaskStatus


def test_creates_task(client: TestClient, session: Session) -> None:
    response = client.post("/tasks", json={"title": "Write tests", "due_date": "2026-11-01"})

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Write tests"
    assert body["status"] == "todo"
    assert session.get(Task, body["id"]) is not None


def test_rejects_empty_title(client: TestClient) -> None:
    response = client.post("/tasks", json={"title": ""})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "title"]


def test_filters_tasks_by_status(client: TestClient, session: Session, user: User) -> None:
    session.add_all(
        [
            Task(title="Open", owner_id=user.id),
            Task(title="Closed", status=TaskStatus.DONE, owner_id=user.id),
        ]
    )
    session.commit()

    response = client.get("/tasks", params={"status": "done"})

    assert [task["title"] for task in response.json()] == ["Closed"]


def test_updates_only_sent_fields(client: TestClient, session: Session, user: User) -> None:
    task = Task(title="Draft", description="Keep me", owner_id=user.id)
    session.add(task)
    session.commit()

    response = client.patch(f"/tasks/{task.id}", json={"status": "in_progress"})

    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"
    assert response.json()["description"] == "Keep me"


def test_deletes_task(client: TestClient, session: Session, user: User) -> None:
    task = Task(title="Obsolete", owner_id=user.id)
    session.add(task)
    session.commit()

    assert client.delete(f"/tasks/{task.id}").status_code == 204
    assert client.get(f"/tasks/{task.id}").status_code == 404


def test_creates_task_in_project(client: TestClient, session: Session, user: User) -> None:
    project = Project(name="Website relaunch", owner_id=user.id)
    session.add(project)
    session.commit()

    response = client.post("/tasks", json={"title": "Write copy", "project_id": project.id})

    assert response.status_code == 201
    assert response.json()["project_id"] == project.id


def test_rejects_missing_project(client: TestClient, session: Session) -> None:
    response = client.post("/tasks", json={"title": "Orphan", "project_id": 999})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "project_id"]
    assert session.scalars(select(Task)).first() is None


def test_detaches_task_from_project(client: TestClient, session: Session, user: User) -> None:
    project = Project(name="Website relaunch", owner_id=user.id)
    session.add(project)
    session.flush()
    task = Task(title="Write copy", project_id=project.id, owner_id=user.id)
    session.add(task)
    session.commit()

    response = client.patch(f"/tasks/{task.id}", json={"project_id": None})

    assert response.status_code == 200
    assert response.json()["project_id"] is None


def test_rejects_missing_project_on_update(
    client: TestClient, session: Session, user: User
) -> None:
    task = Task(title="Draft", owner_id=user.id)
    session.add(task)
    session.commit()

    response = client.patch(f"/tasks/{task.id}", json={"title": "Renamed", "project_id": 999})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "project_id"]
    session.refresh(task)
    assert task.title == "Draft"


def test_rejects_null_for_required_field_on_update(
    client: TestClient, session: Session, user: User
) -> None:
    task = Task(title="Draft", owner_id=user.id)
    session.add(task)
    session.commit()

    response = client.patch(f"/tasks/{task.id}", json={"title": None})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "title"]


def test_lists_only_own_tasks(
    client: TestClient, session: Session, user: User, other_user: User
) -> None:
    session.add_all(
        [Task(title="Mine", owner_id=user.id), Task(title="Theirs", owner_id=other_user.id)]
    )
    session.commit()

    response = client.get("/tasks")

    assert [task["title"] for task in response.json()] == ["Mine"]


def test_cannot_update_other_users_task(
    client: TestClient, session: Session, other_user: User
) -> None:
    task = Task(title="Theirs", owner_id=other_user.id)
    session.add(task)
    session.commit()

    response = client.patch(f"/tasks/{task.id}", json={"title": "Hijacked"})

    assert response.status_code == 404
    session.refresh(task)
    assert task.title == "Theirs"


def test_rejects_other_users_project(
    client: TestClient, session: Session, other_user: User
) -> None:
    project = Project(name="Theirs", owner_id=other_user.id)
    session.add(project)
    session.commit()

    response = client.post("/tasks", json={"title": "Sneaky", "project_id": project.id})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "project_id"]
