"""Pydantic request/response models for the public API (the full analysis payload is documented in docs/API.md)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class TextIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=200_000)
    session_id: str | None = None


class ValidationReason(BaseModel):
    code: str
    message: str
    effect: Literal["supports", "concern", "reject"]
    points: int = 0


class ValidationResult(BaseModel):
    decision: Literal["ACCEPT", "REVIEW", "REJECT"]
    summary: str
    points: int
    reasons: list[ValidationReason]
    stats: dict
    method: str


class ExtractResponse(BaseModel):
    session_id: str
    text: str
    source: dict
    warnings: list[str]
    validation: ValidationResult


class Preferences(BaseModel):
    location: str = Field("", max_length=80)
    country: str = Field("us", max_length=4)
    experience_stage: Literal["", "fresher", "early", "experienced", "career_change"] = ""
    interests: str = Field("", max_length=500)
    use_interests_for_ranking: bool = False


class AnalyzeIn(BaseModel):
    session_id: str
    text: str = Field(..., min_length=1, max_length=200_000)
    confirm_review: bool = False
    preferences: Preferences = Preferences()


CAREER_CODE_PATTERN = r"^(?:\d{2}-\d{4}\.\d{2}|custom:[a-z0-9-]+)$"


class JobsIn(BaseModel):
    session_id: str
    code: str = Field(..., pattern=CAREER_CODE_PATTERN)
    location: str = Field("", max_length=80)
    country: str = Field("us", max_length=4)


class AssistantIn(BaseModel):
    session_id: str
    message: str = Field(..., min_length=1, max_length=1000)
    career_code: str | None = None
    mode: Literal["guided", "external"] = "guided"
    consent_external: bool = False


class AssistantOut(BaseModel):
    mode: Literal["guided", "external"]
    answer: str
    intent: str
    sources: list[str] = []
    suggestions: list[str] = []
    notice: str | None = None


class TargetCareerIn(BaseModel):
    session_id: str
    query: str = Field("", max_length=120)
    code: str | None = Field(None, pattern=r"^\d{2}-\d{4}\.\d{2}$")
    clarification: str = Field("", max_length=160)
    consent_external: bool = False
    force_refresh: bool = False
    preferences: Preferences = Preferences()


class RoadmapIn(BaseModel):
    session_id: str
    code: str = Field(..., pattern=CAREER_CODE_PATTERN)
    consent_external: bool = False
    pace: Literal["relaxed", "balanced", "intensive"] = "balanced"
    weekly_hours: int = Field(8, ge=2, le=40)
    career_objective: str = Field("", max_length=140)
    force_refresh: bool = False


class StandardRoadmapIn(BaseModel):
    session_id: str
    code: str = Field(..., pattern=CAREER_CODE_PATTERN)
    pace: Literal["relaxed", "balanced", "intensive"] = "balanced"
    weekly_hours: int = Field(8, ge=2, le=40)
    career_objective: str = Field("", max_length=140)


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    app_version: str
    model: dict
    index: dict
    predictor: dict | None
    sessions: int
    problems: list[str]
    ready: bool = False
    warm_up: Literal["warming", "ready", "failed"] = "warming"
