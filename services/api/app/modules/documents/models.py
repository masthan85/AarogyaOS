"""An outside report (a laboratory or radiology report, a prescription, a vaccination record) read
into a proposal that a doctor reviews before anything reaches the chart.

The uploaded file itself is not kept: only what was read from it, and the decisions taken. Each
proposed item carries a stable id so a review can accept some and not others, and records the id of
the chart entry it became.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, new_uuid


class DocumentImport(Base):
    __tablename__ = "document_imports"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisations.id"), index=True)
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id"), index=True)
    uploaded_by: Mapped[uuid.UUID] = mapped_column()
    provider: Mapped[str] = mapped_column(String(30))
    mime_type: Mapped[str] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(Integer)
    # PENDING_REVIEW -> ACCEPTED | DISCARDED. FAILED when nothing could be read.
    status: Mapped[str] = mapped_column(String(15), default="PENDING_REVIEW")
    # One entry per document found in the upload: its type, pages, the patient named on it, and
    # any reason it could not be read.
    segments: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    # The proposed chart entries, each with a decision once reviewed.
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    failure: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column()
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
