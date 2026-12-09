import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PatientOnDocument(BaseModel):
    name: str | None = None
    birth_date: str | None = None
    gender: str | None = None


class SegmentOut(BaseModel):
    document_type: str
    pages: list[int | None]
    patient: PatientOnDocument | None = None
    # MATCH, MISMATCH, or UNKNOWN when the report names no patient.
    patient_match: Literal["MATCH", "MISMATCH", "UNKNOWN"] = "UNKNOWN"
    skipped: int = 0
    note: str | None = None


class ItemOut(BaseModel):
    """One proposed chart entry. Only the fields of its kind are set; values are as printed."""

    id: str
    kind: Literal["LAB_RESULT", "RADIOLOGY_REPORT", "MEDICATION", "IMMUNISATION"]
    segment: int
    decision: Literal["ACCEPTED", "LEFT_OUT"] | None = None
    created_id: str | None = None
    code: str | None = None
    code_system: str | None = None
    test_name: str | None = None
    value_numeric: str | None = None
    value_text: str | None = None
    unit: str | None = None
    ref_low: str | None = None
    ref_high: str | None = None
    ref_text: str | None = None
    observed_on: str | None = None
    study: str | None = None
    conclusion: str | None = None
    name: str | None = None
    dosage: str | None = None
    instructions: str | None = None
    route: str | None = None
    prescribed_on: str | None = None
    vaccine: str | None = None
    given_on: str | None = None
    dose_number: int | None = None
    batch_number: str | None = None


class DocumentImportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    status: Literal["PENDING_REVIEW", "ACCEPTED", "DISCARDED"]
    provider: str
    mime_type: str
    size_bytes: int
    segments: list[SegmentOut]
    items: list[ItemOut]
    created_at: datetime
    reviewed_at: datetime | None


class ReviewIn(BaseModel):
    accept: list[str] = Field(default_factory=list, max_length=500)
    # Required when the report's name or date of birth does not clearly match the chart.
    patient_confirmed: bool = False
