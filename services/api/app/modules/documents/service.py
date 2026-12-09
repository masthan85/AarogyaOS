"""Read an outside report into a proposal, and file what a doctor accepts.

Nothing reaches the chart until a doctor reviews the proposal. Reading counts as AI processing: the
organisation must have it switched on, the patient must have consented to it, and it uses the
monthly AI allowance. If the name or date of birth on the report does not clearly match the chart,
the doctor must confirm the report belongs to this patient before filing it.
"""

import re
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.context import Principal
from app.core.errors import AppError, Conflict, NotFound, ServiceUnavailable, TooManyRequests
from app.modules.ai.models import AiUsage
from app.modules.audit.service import record_audit
from app.modules.clinical.models import Immunisation, InvestigationResult, PatientMedication
from app.modules.clinical.reference_ranges import interpret_lab
from app.modules.consent.queries import active_consent
from app.modules.documents.extractor import DocumentExtractor, ExtractionFailed
from app.modules.documents.fhir import to_proposal
from app.modules.documents.models import DocumentImport
from app.modules.ops import limits
from app.modules.patients.models import Patient
from app.modules.tenancy.policy import load_policy

SOURCE = "IMPORTED_DOCUMENT"
TITLES = {"mr", "mrs", "ms", "miss", "dr", "shri", "smt", "kumari", "master", "baby", "late"}


class NotAllowed(AppError):
    status_code = 409
    code = "document_import_not_allowed"


class ConsentRequired(AppError):
    status_code = 409
    code = "consent_required"


class PatientMismatch(AppError):
    status_code = 409
    code = "patient_mismatch"


def _org(principal: Principal) -> uuid.UUID:
    assert principal.org_id is not None
    return principal.org_id


def _tokens(name: str | None) -> set[str]:
    words = re.findall(r"[a-z]+", (name or "").lower())
    return {w for w in words if w not in TITLES and len(w) > 1}


def identity_check(patient: Patient, on_document: dict[str, Any] | None) -> str:
    """MATCH, MISMATCH or UNKNOWN for the patient named on a report against the chart."""
    if not on_document or not on_document.get("name"):
        return "UNKNOWN"
    chart, doc = _tokens(patient.full_name), _tokens(on_document["name"])
    if not chart or not doc:
        return "UNKNOWN"
    named = doc <= chart or chart <= doc  # "Ravi Kumar" on a report for "Ravi Kumar Sharma"
    born = on_document.get("birth_date")
    dob_clash = (
        bool(born)
        and patient.date_of_birth is not None
        and not patient.dob_is_estimated
        and born != patient.date_of_birth.isoformat()
    )
    return "MATCH" if named and not dob_clash else "MISMATCH"


def _usage(
    session: Session,
    principal: Principal,
    provider: str,
    patient_id: uuid.UUID,
    status: str,
    ms: int,
) -> None:
    session.add(
        AiUsage(
            organisation_id=_org(principal),
            feature="document_import",
            provider=provider,
            model=provider,
            patient_id=patient_id,
            user_id=principal.user_id,
            latency_ms=ms,
            status=status,
        )
    )


def _audit(
    session: Session, principal: Principal, action: str, imp: DocumentImport, **after: object
) -> None:
    record_audit(
        session,
        principal.meta,
        org_id=_org(principal),
        actor_user_id=principal.user_id,
        action=action,
        resource_type="document_import",
        resource_id=imp.id,
        after={"patient_id": str(imp.patient_id), **after},
        ai_involved=True,
    )


def create_import(
    session: Session,
    principal: Principal,
    settings: Settings,
    extractor: DocumentExtractor | None,
    patient_id: uuid.UUID,
    data: bytes,
    mime_type: str,
) -> DocumentImport:
    org_id = _org(principal)
    patient = session.get(Patient, patient_id)
    if patient is None:
        raise NotFound("Patient not found")
    if extractor is None:
        raise NotAllowed("Reading outside reports is not set up for this clinic.")
    policy = load_policy(session, org_id)
    if not policy.ai_processing_enabled:
        raise NotAllowed("AI processing is switched off for this organisation.")
    if active_consent(session, patient_id, "AI_PROCESSING") is None:
        raise ConsentRequired(
            "The patient has not consented to AI processing, which reading a report needs.",
            extra={"missing": ["AI_PROCESSING"]},
        )
    if limits.ai_reached(session, org_id, policy):
        raise NotAllowed("This month's AI allowance is used up. Record the report by hand.")
    recent = session.scalar(
        select(func.count())
        .select_from(AiUsage)
        .where(
            AiUsage.organisation_id == org_id,
            AiUsage.created_at >= datetime.now(UTC) - timedelta(minutes=1),
        )
    )
    if (recent or 0) >= settings.ai_analyses_per_minute:
        raise TooManyRequests("Too many requests in a minute. Wait a moment and try again.")

    started = time.monotonic()
    try:
        response = extractor.extract(data, mime_type)
    except ExtractionFailed as exc:
        _usage(session, principal, extractor.name, patient_id, "ERROR", 0)
        session.commit()
        raise ServiceUnavailable(f"The report could not be read: {exc}.") from None
    ms = int((time.monotonic() - started) * 1000)
    segments, items = to_proposal(response)
    for seg in segments:
        seg["patient_match"] = identity_check(patient, seg.get("patient"))
    imp = DocumentImport(
        organisation_id=org_id,
        patient_id=patient_id,
        uploaded_by=principal.user_id,
        provider=extractor.name,
        mime_type=mime_type,
        size_bytes=len(data),
        status="PENDING_REVIEW",
        segments=segments,
        items=items,
    )
    session.add(imp)
    _usage(session, principal, extractor.name, patient_id, "OK" if segments else "INVALID", ms)
    session.flush()
    _audit(session, principal, "DOCUMENT_READ", imp, items=len(items), parts=len(segments))
    session.commit()
    return imp


def get_import(session: Session, import_id: uuid.UUID, *, lock: bool = False) -> DocumentImport:
    stmt = select(DocumentImport).where(DocumentImport.id == import_id)
    imp = session.scalar(stmt.with_for_update() if lock else stmt)
    if imp is None:
        raise NotFound("Import not found")
    return imp


def list_for_patient(session: Session, patient_id: uuid.UUID) -> list[DocumentImport]:
    return list(
        session.scalars(
            select(DocumentImport)
            .where(DocumentImport.patient_id == patient_id)
            .order_by(DocumentImport.created_at.desc(), DocumentImport.id.desc())
            .limit(50)
        )
    )


def _dec(v: str | None) -> Decimal | None:
    return Decimal(v) if v is not None else None


def _day(v: str | None) -> date | None:
    return date.fromisoformat(v) if v else None


def _file(
    session: Session, principal: Principal, imp: DocumentImport, item: dict[str, Any], now: datetime
) -> uuid.UUID:
    """Create the chart entry for one accepted item and return its id."""
    org_id, kind = _org(principal), item["kind"]
    if kind in ("LAB_RESULT", "RADIOLOGY_REPORT"):
        observed = _day(item.get("observed_on"))
        lab = kind == "LAB_RESULT"
        value = _dec(item.get("value_numeric")) if lab else None
        low, high = (_dec(item.get("ref_low")), _dec(item.get("ref_high"))) if lab else (None, None)
        note = "From an outside report" + (f" dated {observed.isoformat()}" if observed else "")
        if lab and item.get("ref_text"):
            note += f". Printed range: {item['ref_text']}"
        res = InvestigationResult(
            organisation_id=org_id,
            patient_id=imp.patient_id,
            service_request_id=None,
            document_import_id=imp.id,
            test_name=item["test_name"] if lab else item["study"],
            value_numeric=value,
            value_text=item.get("value_text") if lab else item["conclusion"],
            unit=item.get("unit") if lab else None,
            ref_low=low,
            ref_high=high,
            interpretation=interpret_lab(value, low, high, None, None) if lab else "UNKNOWN",
            comment=note[:500],
            source=SOURCE,
            reported_by=principal.user_id,
            reported_at=datetime(observed.year, observed.month, observed.day, tzinfo=UTC)
            if observed
            else now,
            reviewed_by=principal.user_id,
            reviewed_at=now,
        )
        session.add(res)
        session.flush()
        return res.id
    common = {
        "organisation_id": org_id,
        "patient_id": imp.patient_id,
        "source": SOURCE,
        "verification_state": "VERIFIED",
        "recorded_by": principal.user_id,
        "verified_by": principal.user_id,
        "verified_at": now,
    }
    row: PatientMedication | Immunisation
    if kind == "MEDICATION":
        row = PatientMedication(
            **common,
            name=item["name"],
            dose=item.get("dosage"),
            route=item.get("route"),
            frequency=(item.get("instructions") or "")[:100] or None,
            status="ACTIVE",
            started_on=_day(item.get("prescribed_on")),
        )
    elif kind == "IMMUNISATION":
        row = Immunisation(
            **common,
            vaccine=item["vaccine"],
            code=item.get("code"),
            code_system=item.get("code_system"),
            dose_number=item.get("dose_number"),
            given_on=_day(item["given_on"]),
            given_here=False,
            batch_number=item.get("batch_number"),
            note="From an outside record",
        )
    else:
        raise Conflict("This kind of item cannot be filed.")
    session.add(row)
    session.flush()
    return row.id


def review(
    session: Session,
    principal: Principal,
    import_id: uuid.UUID,
    accept: list[str],
    patient_confirmed: bool,
) -> DocumentImport:
    imp = get_import(session, import_id, lock=True)
    if imp.status != "PENDING_REVIEW":
        raise Conflict("This report has already been reviewed.")
    by_id = {i["id"]: i for i in imp.items}
    unknown = [a for a in accept if a not in by_id]
    if unknown:
        raise Conflict("Some accepted items are not part of this report.")
    chosen = set(accept)
    unsure = {s for s, seg in enumerate(imp.segments) if seg.get("patient_match") != "MATCH"}
    if not patient_confirmed and any(by_id[a]["segment"] in unsure for a in chosen):
        raise PatientMismatch(
            "The name or date of birth on the report does not clearly match this patient. "
            "Confirm the report belongs to them before filing it."
        )
    now = datetime.now(UTC)
    items = []
    for item in imp.items:
        item = dict(item)
        if item["id"] in chosen:
            item["decision"] = "ACCEPTED"
            item["created_id"] = str(_file(session, principal, imp, item, now))
        else:
            item["decision"] = "LEFT_OUT"
        items.append(item)
    imp.items = items  # a new list, so the change is saved
    imp.status = "ACCEPTED" if chosen else "DISCARDED"
    imp.reviewed_by, imp.reviewed_at = principal.user_id, now
    _audit(
        session,
        principal,
        "DOCUMENT_IMPORT_REVIEWED",
        imp,
        accepted=len(chosen),
        left_out=len(items) - len(chosen),
        identity_confirmed=bool(patient_confirmed and unsure),
    )
    session.commit()
    return imp


def discard(session: Session, principal: Principal, import_id: uuid.UUID) -> DocumentImport:
    return review(session, principal, import_id, [], False)
