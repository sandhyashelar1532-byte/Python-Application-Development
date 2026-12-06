"""Task Manager REST API (FastAPI + SQLite).

Run:   uvicorn app.main:app --reload
Docs:  http://127.0.0.1:8000/docs   (Swagger UI)
       http://127.0.0.1:8000/redoc
"""
import sqlite3
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status

from . import auth
from .database import get_db, init_db
from .schemas import (Status, TaskCreate, TaskOut, TaskUpdate, TokenOut,
                      UserCreate, UserOut)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # create tables on startup
    yield


app = FastAPI(
    title="Task Manager API",
    description="A small REST API with token authentication, SQLite storage and full CRUD for tasks.",
    version="1.0.0",
    lifespan=lifespan,
    openapi_tags=[
        {"name": "Auth", "description": "Register and obtain a bearer token."},
        {"name": "Tasks", "description": "CRUD operations. All endpoints require authentication "
                                         "and only touch the caller's own tasks."},
        {"name": "Health", "description": "Service status."},
    ],
)


# ======================= Health =======================
@app.get("/", tags=["Health"], summary="Health check")
def root():
    return {"status": "ok", "docs": "/docs"}


# ======================= Auth =======================
@app.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED,
          tags=["Auth"], summary="Create a new user account")
def register(payload: UserCreate, db: sqlite3.Connection = Depends(get_db)):
    try:
        cur = db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                         (payload.username, auth.hash_password(payload.password)))
        db.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken")
    return {"id": cur.lastrowid, "username": payload.username}


@app.post("/auth/login", response_model=TokenOut, tags=["Auth"],
          summary="Log in and receive a bearer token")
def login(payload: UserCreate, db: sqlite3.Connection = Depends(get_db)):
    user = db.execute("SELECT id, password_hash FROM users WHERE username = ?",
                      (payload.username,)).fetchone()
    if user is None or not auth.verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect username or password")
    return {"access_token": auth.create_token(db, user["id"]), "token_type": "bearer"}


@app.get("/auth/me", response_model=UserOut, tags=["Auth"], summary="Current user")
def me(user: sqlite3.Row = Depends(auth.get_current_user)):
    return dict(user)


# ======================= Tasks =======================
def _get_owned_task(db: sqlite3.Connection, task_id: int, owner_id: int) -> sqlite3.Row:
    row = db.execute("SELECT * FROM tasks WHERE id = ? AND owner_id = ?",
                     (task_id, owner_id)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return row


@app.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED,
          tags=["Tasks"], summary="Create a task")
def create_task(payload: TaskCreate, db: sqlite3.Connection = Depends(get_db),
                user: sqlite3.Row = Depends(auth.get_current_user)):
    cur = db.execute(
        "INSERT INTO tasks (owner_id, title, description, status, priority) VALUES (?, ?, ?, ?, ?)",
        (user["id"], payload.title, payload.description, payload.status.value, payload.priority),
    )
    db.commit()
    return dict(_get_owned_task(db, cur.lastrowid, user["id"]))


@app.get("/tasks", response_model=List[TaskOut], tags=["Tasks"],
         summary="List your tasks (filter + pagination)")
def list_tasks(
    status_filter: Optional[Status] = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(auth.get_current_user),
):
    sql, params = "SELECT * FROM tasks WHERE owner_id = ?", [user["id"]]
    if status_filter:
        sql += " AND status = ?"
        params.append(status_filter.value)
    sql += " ORDER BY id LIMIT ? OFFSET ?"
    params += [limit, offset]
    return [dict(r) for r in db.execute(sql, params).fetchall()]


@app.get("/tasks/{task_id}", response_model=TaskOut, tags=["Tasks"], summary="Get one task")
def get_task(task_id: int, db: sqlite3.Connection = Depends(get_db),
             user: sqlite3.Row = Depends(auth.get_current_user)):
    return dict(_get_owned_task(db, task_id, user["id"]))


@app.put("/tasks/{task_id}", response_model=TaskOut, tags=["Tasks"],
         summary="Replace a task (all fields)")
def replace_task(task_id: int, payload: TaskCreate, db: sqlite3.Connection = Depends(get_db),
                 user: sqlite3.Row = Depends(auth.get_current_user)):
    _get_owned_task(db, task_id, user["id"])
    db.execute(
        """UPDATE tasks SET title=?, description=?, status=?, priority=?,
           updated_at=datetime('now') WHERE id=? AND owner_id=?""",
        (payload.title, payload.description, payload.status.value, payload.priority,
         task_id, user["id"]),
    )
    db.commit()
    return dict(_get_owned_task(db, task_id, user["id"]))


@app.patch("/tasks/{task_id}", response_model=TaskOut, tags=["Tasks"],
           summary="Partially update a task")
def update_task(task_id: int, payload: TaskUpdate, db: sqlite3.Connection = Depends(get_db),
                user: sqlite3.Row = Depends(auth.get_current_user)):
    current = _get_owned_task(db, task_id, user["id"])
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return dict(current)
    if "status" in changes and changes["status"] is not None:
        changes["status"] = changes["status"].value
    # Column names come from the validated Pydantic model, never from user input directly.
    set_clause = ", ".join(f"{col} = ?" for col in changes)
    db.execute(
        f"UPDATE tasks SET {set_clause}, updated_at = datetime('now') WHERE id = ? AND owner_id = ?",
        [*changes.values(), task_id, user["id"]],
    )
    db.commit()
    return dict(_get_owned_task(db, task_id, user["id"]))


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Tasks"],
            summary="Delete a task")
def delete_task(task_id: int, db: sqlite3.Connection = Depends(get_db),
                user: sqlite3.Row = Depends(auth.get_current_user)):
    _get_owned_task(db, task_id, user["id"])
    db.execute("DELETE FROM tasks WHERE id = ? AND owner_id = ?", (task_id, user["id"]))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
