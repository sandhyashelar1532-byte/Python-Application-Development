"""API tests. Run with:  pytest -v"""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))  # fresh DB per test
    with TestClient(app) as c:
        yield c


def make_user(client, name="alice", pw="password123"):
    assert client.post("/auth/register", json={"username": name, "password": pw}).status_code == 201
    token = client.post("/auth/login", json={"username": name, "password": pw}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ---------- auth ----------
def test_register_duplicate_rejected(client):
    make_user(client)
    r = client.post("/auth/register", json={"username": "alice", "password": "password123"})
    assert r.status_code == 409


def test_register_validation(client):
    assert client.post("/auth/register", json={"username": "a", "password": "password123"}).status_code == 422
    assert client.post("/auth/register", json={"username": "bob", "password": "short"}).status_code == 422


def test_login_wrong_password(client):
    make_user(client)
    r = client.post("/auth/login", json={"username": "alice", "password": "wrongpass1"})
    assert r.status_code == 401


def test_tasks_require_auth(client):
    assert client.get("/tasks").status_code in (401, 403)
    r = client.get("/tasks", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


def test_me(client):
    h = make_user(client)
    assert client.get("/auth/me", headers=h).json()["username"] == "alice"


# ---------- CRUD ----------
def test_full_crud_cycle(client):
    h = make_user(client)

    r = client.post("/tasks", json={"title": "Write report", "priority": 4}, headers=h)
    assert r.status_code == 201
    task = r.json()
    assert task["status"] == "todo" and task["priority"] == 4
    tid = task["id"]

    assert client.get(f"/tasks/{tid}", headers=h).json()["title"] == "Write report"

    r = client.patch(f"/tasks/{tid}", json={"status": "in_progress"}, headers=h)
    assert r.json()["status"] == "in_progress" and r.json()["title"] == "Write report"

    r = client.put(f"/tasks/{tid}", json={"title": "Final report", "status": "done", "priority": 1}, headers=h)
    assert r.json()["title"] == "Final report" and r.json()["status"] == "done"

    assert client.delete(f"/tasks/{tid}", headers=h).status_code == 204
    assert client.get(f"/tasks/{tid}", headers=h).status_code == 404


def test_task_validation(client):
    h = make_user(client)
    assert client.post("/tasks", json={"title": ""}, headers=h).status_code == 422
    assert client.post("/tasks", json={"title": "x", "priority": 9}, headers=h).status_code == 422
    assert client.post("/tasks", json={"title": "x", "status": "bogus"}, headers=h).status_code == 422


def test_list_filter_and_pagination(client):
    h = make_user(client)
    for i in range(5):
        client.post("/tasks", json={"title": f"t{i}", "status": "done" if i % 2 == 0 else "todo"}, headers=h)
    assert len(client.get("/tasks", headers=h).json()) == 5
    assert len(client.get("/tasks?status=done", headers=h).json()) == 3
    assert len(client.get("/tasks?limit=2&offset=1", headers=h).json()) == 2
    assert client.get("/tasks?limit=0", headers=h).status_code == 422


def test_users_cannot_see_each_others_tasks(client):
    h1 = make_user(client, "alice")
    h2 = make_user(client, "bobby")
    tid = client.post("/tasks", json={"title": "private"}, headers=h1).json()["id"]
    assert client.get(f"/tasks/{tid}", headers=h2).status_code == 404
    assert client.delete(f"/tasks/{tid}", headers=h2).status_code == 404
    assert client.get("/tasks", headers=h2).json() == []
