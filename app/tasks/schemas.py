from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.tasks.models import TaskStatus


class TaskCreate(BaseModel):
    """Request body for creating a task (like a Laravel FormRequest)."""

    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    due_date: date | None = None
    project_id: int | None = None


class TaskUpdate(BaseModel):
    """Partial update: only the fields sent by the client are applied."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: TaskStatus | None = None
    due_date: date | None = None
    project_id: int | None = None

    @field_validator("title", "status")
    @classmethod
    def reject_null[T](cls, value: T | None) -> T:
        """Omitting a field keeps it; an explicit null would violate the NOT NULL column."""
        if value is None:
            raise ValueError("Field cannot be null")
        return value


class TaskRead(BaseModel):
    """Response shape (like a Laravel API Resource)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    status: TaskStatus
    due_date: date | None
    created_at: datetime
    project_id: int | None
