"""Pydantic models: request validation and response shapes."""
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Status(str, Enum):
    todo = "todo"
    in_progress = "in_progress"
    done = "done"


# ---------- Auth ----------
class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_]+$",
                          examples=["alice"])
    password: str = Field(min_length=8, max_length=128, examples=["s3cretpass"])


class UserOut(BaseModel):
    id: int
    username: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- Tasks ----------
class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200, examples=["Write report"])
    description: Optional[str] = Field(default=None, max_length=2000)
    status: Status = Status.todo
    priority: int = Field(default=3, ge=1, le=5, description="1 (low) to 5 (high)")


class TaskUpdate(BaseModel):
    """Used for PATCH: every field optional."""
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[Status] = None
    priority: Optional[int] = Field(default=None, ge=1, le=5)


class TaskOut(BaseModel):
    id: int
    title: str
    description: Optional[str]
    status: Status
    priority: int
    created_at: str
    updated_at: str
