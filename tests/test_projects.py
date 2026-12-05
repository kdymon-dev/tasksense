from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth.models import User
from app.projects.models import Project
from app.tasks.models import Task


def test_creates_project(client: TestClient, session: Session) -> None:
    response = client.post("/projects", json={"name": "Website relaunch"})

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Website relaunch"
    assert session.get(Project, body["id"]) is not None


def test_rejects_empty_name(client: TestClient) -> None:
    response = client.post("/projects", json={"name": ""})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "name"]


def test_updates_only_sent_fields(client: TestClient, session: Session, user: User) -> None:
    project = Project(name="Draft", owner_id=user.id)
    session.add(project)
    session.commit()
    created_at = client.get(f"/projects/{project.id}").json()["created_at"]

    response = client.patch(f"/projects/{project.id}", json={"name": "Final"})

    assert response.status_code == 200
    assert response.json()["name"] == "Final"
    assert response.json()["created_at"] == created_at


def test_deletes_project_without_tasks(client: TestClient, session: Session, user: User) -> None:
    project = Project(name="Obsolete", owner_id=user.id)
    session.add(project)
    session.commit()

    assert client.delete(f"/projects/{project.id}").status_code == 204
    assert client.get(f"/projects/{project.id}").status_code == 404


def test_does_not_delete_project_with_tasks(
    client: TestClient, session: Session, user: User
) -> None:
    project = Project(name="Active", owner_id=user.id)
    session.add(project)
    session.flush()
    session.add(Task(title="Pending", project_id=project.id, owner_id=user.id))
    session.commit()

    response = client.delete(f"/projects/{project.id}")

    assert response.status_code == 409
    assert session.get(Project, project.id) is not None


def test_returns_404_for_missing_project(client: TestClient) -> None:
    response = client.get("/projects/999")

    assert response.status_code == 404


def test_requires_access_token(anonymous_client: TestClient) -> None:
    response = anonymous_client.get("/projects")

    assert response.status_code == 401


def test_lists_only_own_projects(
    client: TestClient, session: Session, user: User, other_user: User
) -> None:
    session.add_all(
        [Project(name="Mine", owner_id=user.id), Project(name="Theirs", owner_id=other_user.id)]
    )
    session.commit()

    response = client.get("/projects")

    assert [project["name"] for project in response.json()] == ["Mine"]


def test_hides_other_users_project(client: TestClient, session: Session, other_user: User) -> None:
    project = Project(name="Theirs", owner_id=other_user.id)
    session.add(project)
    session.commit()

    response = client.get(f"/projects/{project.id}")

    assert response.status_code == 404
