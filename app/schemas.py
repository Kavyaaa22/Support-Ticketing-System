"""Pydantic request and response models with strict input validation."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

CategoryType = Literal["Payment", "Profile change", "Survey issue", "Eligibility", "Other"]
PriorityType = Literal["High", "Medium", "Low"]
StatusType = Literal["Open", "In Progress", "Resolved", "Closed", "Reopened", "Escalated"]
InternalTeamType = Literal["Rewards", "Tech", "Operations"]


def _strip_non_empty(value: str, field_name: str, min_len: int = 1) -> str:
    cleaned = value.strip()
    if len(cleaned) < min_len:
        raise ValueError(f"{field_name} must be at least {min_len} character(s).")
    return cleaned


class TicketCreateRequest(BaseModel):
    member_id: int = Field(..., gt=0)
    category: CategoryType
    subject: str = Field(..., min_length=3, max_length=160)
    description: str = Field(..., min_length=5, max_length=3000)

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, v: str) -> str:
        return _strip_non_empty(v, "Subject", min_len=3)

    @field_validator("description")
    @classmethod
    def validate_description(cls, v: str) -> str:
        return _strip_non_empty(v, "Description", min_len=5)


class TicketReplyRequest(BaseModel):
    sender_id: int = Field(..., gt=0)
    message: str = Field(..., min_length=1, max_length=3000)
    wait_for_member: bool = False
    is_internal_note: bool = False

    @field_validator("message")
    @classmethod
    def validate_message(cls, v: str) -> str:
        return _strip_non_empty(v, "Message", min_len=1)


class TicketAssignRequest(BaseModel):
    actor_id: int = Field(..., gt=0)
    agent_id: int = Field(..., gt=0)


class TicketPriorityRequest(BaseModel):
    actor_id: int = Field(..., gt=0)
    priority: PriorityType
    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        return _strip_non_empty(v, "Priority change reason", min_len=3)


class TicketResolveRequest(BaseModel):
    actor_id: int = Field(..., gt=0)
    resolution_note: Optional[str] = Field(default=None, max_length=2000)


class TicketConfirmCloseRequest(BaseModel):
    member_id: int = Field(..., gt=0)


class TicketReopenRequest(BaseModel):
    member_id: int = Field(..., gt=0)
    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        return _strip_non_empty(v, "Reopen reason", min_len=3)


class TicketEscalateRequest(BaseModel):
    actor_id: int = Field(..., gt=0)
    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        return _strip_non_empty(v, "Escalation reason", min_len=3)


class InternalTicketCreateRequest(BaseModel):
    actor_id: int = Field(..., gt=0)
    target_team: InternalTeamType
    summary: str = Field(..., min_length=3, max_length=500)

    @field_validator("summary")
    @classmethod
    def validate_summary(cls, v: str) -> str:
        return _strip_non_empty(v, "Summary", min_len=3)


class InternalTicketCompleteRequest(BaseModel):
    actor_id: int = Field(..., gt=0)


class AdminSettingsUpdateRequest(BaseModel):
    actor_id: int = Field(..., gt=0)
    tat_hours: Dict[PriorityType, int]
    reopen_window_days: int = Field(..., ge=0, le=90)
    max_reopen_count: int = Field(..., ge=0, le=20)
    auto_close_days: int = Field(default=5, ge=1, le=90)

    @field_validator("tat_hours")
    @classmethod
    def validate_tat_hours(cls, v: Dict[PriorityType, int]) -> Dict[PriorityType, int]:
        for key in ("High", "Medium", "Low"):
            if key not in v:
                raise ValueError(f"Missing TAT hours for priority '{key}'.")
            if v[key] < 1 or v[key] > 720:
                raise ValueError(f"TAT hours for '{key}' must be between 1 and 720.")
        return v
