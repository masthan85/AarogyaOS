"""Turn the reader's FHIR bundles into items a doctor can accept or leave out.

Only what the bundle states is used: no value is guessed, converted or rounded. Codes are kept with
their system. Anything not understood is reported as skipped rather than silently dropped, so the
doctor knows the proposal may be incomplete.
"""

import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

LOINC = "http://loinc.org"
SNOMED = "http://snomed.info/sct"
SYSTEM_NAMES = {LOINC: "LOINC", SNOMED: "SNOMED-CT"}
# Segment types this importer turns into chart entries. Others are listed but not imported.
SUPPORTED = {"LABORATORY_REPORT", "RADIOLOGY_REPORT", "PRESCRIPTION", "IMMUNIZATION"}


def _text(v: Any, limit: int) -> str | None:
    if not isinstance(v, str):
        return None
    v = " ".join(v.split())
    return v[:limit] if v else None


def _dict(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _coded(concept: Any) -> tuple[str | None, str | None, str | None]:
    """(text, code, system name) from a CodeableConcept."""
    if not isinstance(concept, dict):
        return None, None, None
    coding: dict[str, Any] = next(
        (c for c in concept.get("coding") or [] if isinstance(c, dict)), {}
    )
    text = _text(concept.get("text"), 200) or _text(coding.get("display"), 200)
    code = _text(coding.get("code"), 40)
    system = SYSTEM_NAMES.get(str(coding.get("system"))) if code else None
    return text, code if system else None, system


def _number(v: Any) -> str | None:
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        return None
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return None
    return str(d) if d.is_finite() and abs(d) < Decimal("1e9") else None


def _date(v: Any) -> str | None:
    return v[:10] if isinstance(v, str) and len(v) >= 10 and v[4] == "-" and v[7] == "-" else None


def _patient(bundle: dict[str, Any]) -> dict[str, Any] | None:
    for r in _resources(bundle):
        if r.get("resourceType") == "Patient":
            name = _dict(next((n for n in r.get("name") or [] if isinstance(n, dict)), {}))
            text = _text(name.get("text"), 200) or _text(
                " ".join([*(name.get("given") or []), name.get("family") or ""]), 200
            )
            return {
                "name": text,
                "birth_date": _date(r.get("birthDate")),
                "gender": _text(r.get("gender"), 20),
            }
    return None


def _resources(bundle: Any) -> list[dict[str, Any]]:
    if not isinstance(bundle, dict):
        return []
    return [
        e["resource"]
        for e in bundle.get("entry") or []
        if isinstance(e, dict) and isinstance(e.get("resource"), dict)
    ]


def _item(kind: str, segment: int, **fields: Any) -> dict[str, Any]:
    return {
        "id": uuid.uuid4().hex[:12],
        "kind": kind,
        "segment": segment,
        "decision": None,
        **fields,
    }


def _lab(r: dict[str, Any], seg: int) -> dict[str, Any] | None:
    name, code, system = _coded(r.get("code"))
    qty = _dict(r.get("valueQuantity"))
    value_numeric = _number(qty.get("value"))
    value_text = _text(r.get("valueString"), 500) or (
        _coded(r.get("valueCodeableConcept"))[0] if r.get("valueCodeableConcept") else None
    )
    if not name or (value_numeric is None and value_text is None):
        return None
    rng = _dict(next((x for x in r.get("referenceRange") or [] if isinstance(x, dict)), {}))
    low, high = _dict(rng.get("low")), _dict(rng.get("high"))
    return _item(
        "LAB_RESULT",
        seg,
        test_name=name,
        code=code,
        code_system=system,
        value_numeric=value_numeric,
        value_text=value_text,
        unit=_text(qty.get("unit"), 30),
        ref_low=_number(low.get("value")),
        ref_high=_number(high.get("value")),
        ref_text=_text(rng.get("text"), 300),
        observed_on=_date(r.get("effectiveDateTime")),
    )


def _radiology(r: dict[str, Any], seg: int) -> dict[str, Any] | None:
    name, code, system = _coded(r.get("code"))
    conclusion = _text(r.get("conclusion"), 500)
    if not name or not conclusion or conclusion.upper() in ("NA", "N/A"):
        return None
    return _item(
        "RADIOLOGY_REPORT",
        seg,
        study=name,
        code=code,
        code_system=system,
        conclusion=conclusion,
        observed_on=_date(r.get("effectiveDateTime") or r.get("issued")),
    )


def _medication(r: dict[str, Any], seg: int) -> dict[str, Any] | None:
    name, code, system = _coded(r.get("medicationCodeableConcept"))
    if not name:
        return None
    dosage = _dict(next((d for d in r.get("dosageInstruction") or [] if isinstance(d, dict)), {}))
    route = _coded(dosage.get("route"))[0]
    return _item(
        "MEDICATION",
        seg,
        name=name,
        code=code,
        code_system=system,
        dosage=_text(dosage.get("text"), 100),
        instructions=_text(dosage.get("patientInstruction"), 200),
        route=_text(route, 30),
        prescribed_on=_date(r.get("authoredOn")),
    )


def _immunisation(r: dict[str, Any], seg: int) -> dict[str, Any] | None:
    name, code, system = _coded(r.get("vaccineCode"))
    given_on = _date(r.get("occurrenceDateTime"))
    if not name or not given_on:
        return None
    applied = _dict(next((p for p in r.get("protocolApplied") or [] if isinstance(p, dict)), {}))
    dose = applied.get("doseNumberPositiveInt")
    return _item(
        "IMMUNISATION",
        seg,
        vaccine=name,
        code=code,
        code_system=system,
        given_on=given_on,
        dose_number=dose if isinstance(dose, int) and 0 < dose < 20 else None,
        batch_number=_text(r.get("lotNumber"), 60),
    )


def to_proposal(response: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(segments, items) from the reader's response."""
    segments: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    docs = response.get("standardized_medical_documents") or []
    for seg, doc in enumerate(d for d in docs if isinstance(d, dict)):
        kind = _text(doc.get("document_type"), 40) or "UNKNOWN"
        bundle = doc.get("fhir_bundle")
        entry: dict[str, Any] = {
            "document_type": kind,
            "pages": [doc.get("start_page"), doc.get("end_page")],
            "patient": _patient(bundle) if isinstance(bundle, dict) else None,
            "skipped": 0,
            "note": None,
        }
        if doc.get("error"):
            entry["note"] = "This part could not be read."
        elif kind not in SUPPORTED:
            entry["note"] = "This kind of document is not imported. Read it and record by hand."
        elif not isinstance(bundle, dict):
            entry["note"] = "Nothing was read from this part."
        else:
            found = 0
            for r in _resources(bundle):
                t = r.get("resourceType")
                parsed = None
                if kind == "LABORATORY_REPORT" and t == "Observation":
                    parsed = _lab(r, seg)
                elif kind == "RADIOLOGY_REPORT" and t == "DiagnosticReport":
                    parsed = _radiology(r, seg)
                elif kind == "PRESCRIPTION" and t == "MedicationRequest":
                    parsed = _medication(r, seg)
                elif kind == "IMMUNIZATION" and t == "Immunization":
                    parsed = _immunisation(r, seg)
                elif kind == "RADIOLOGY_REPORT" and t == "Observation":
                    continue  # the report's conclusion carries the finding
                elif t in ("Observation", "MedicationRequest", "Immunization"):
                    entry["skipped"] += 1  # a clinical entry this kind of document does not carry
                    continue
                else:
                    continue
                if parsed is None:
                    entry["skipped"] += 1  # incomplete: a name or a value was missing
                else:
                    items.append(parsed)
                    found += 1
            if not found:
                entry["note"] = "Nothing usable was found in this part."
        segments.append(entry)
    return segments, items
