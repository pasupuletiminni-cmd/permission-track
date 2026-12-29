from typing import Optional
from pydantic import BaseModel, Field, model_validator


class WorkflowCreateRequest(BaseModel):
    category: str = Field(..., min_length=2, max_length=80)
    stages: list[str] = Field(..., min_length=1)
    assigned_roles: list[str] = Field(..., min_length=1)
    requires_document: bool = True
    one_time_pass: bool = True

    @model_validator(mode="after")
    def validate_lengths(self):
        if len(self.stages) != len(self.assigned_roles):
            raise ValueError("stages and assigned_roles must have the same length.")
        return self


class WorkflowUpdateRequest(BaseModel):
    stages: Optional[list[str]] = None
    assigned_roles: Optional[list[str]] = None
    requires_document: Optional[bool] = None
    one_time_pass: Optional[bool] = None
