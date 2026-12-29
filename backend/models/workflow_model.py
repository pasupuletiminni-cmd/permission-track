from datetime import datetime, timezone
from pydantic import BaseModel, Field


class WorkflowModel(BaseModel):
    workflow_id: str
    category: str
    stages: list[str]
    assigned_roles: list[str]
    requires_document: bool = True
    one_time_pass: bool = True
    created_by: str
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
