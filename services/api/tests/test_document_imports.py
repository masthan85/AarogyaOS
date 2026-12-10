"""Outside reports are read into a proposal; nothing reaches the chart until a doctor reviews it.

The reader is replaced by a fake that returns a chosen FHIR response, so each test controls exactly
what the "report" says. The Medical Data Toolkit adapter itself is tested against a fake server.
"""

from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.db import set_tenant
from app.modules.documents import extractor as extractor_module
from app.modules.documents import router as router_module
from app.modules.documents.extractor import ExtractionFailed, ToolkitExtractor, address_problem
from app.modules.documents.fhir import to_proposal
from tests.clinical_helpers import Visit, get, make_visit, post
from tests.speech_helpers import grant, install_wording, put

H = dict[str, str]
PDF = b"%PDF-1.7\n" + b"0" * 200


def bundle(patient_name: str | None, *resources: dict[str, Any]) -> dict[str, Any]:
    patient = (
        {"resourceType": "Patient", "name": [{"text": patient_name}]} if patient_name else None
    )
    return {
        "resourceType": "Bundle",
        "entry": [{"resource": r} for r in ([patient] if patient else []) + list(resources)],
    }


def obs(name: str, value: float, unit: str, low: float, high: float) -> dict[str, Any]:
    return {
        "resourceType": "Observation",
        "code": {"coding": [{"system": "http://loinc.org", "code": "4548-4"}], "text": name},
        "effectiveDateTime": "2026-11-02T09:00:00Z",
        "valueQuantity": {"value": value, "unit": unit},
        "referenceRange": [
            {"low": {"value": low}, "high": {"value": high}, "text": f"{low}-{high}"}
        ],
    }


def lab_response(patient_name: str | None = "Lakshmi Devi") -> dict[str, Any]:
    return {
        "standardized_medical_documents": [
            {
                "document_type": "LABORATORY_REPORT",
                "start_page": 1,
                "end_page": 1,
                "fhir_bundle": bundle(
                    patient_name,
                    obs("HbA1c", 7.2, "%", 4.0, 5.6),
                    obs("Fasting glucose", 92, "mg/dL", 70, 100),
                    {"resourceType": "Observation", "code": {"text": "Comment"}},  # no value
                ),
            }
        ]
    }


class FakeReader:
    name = "fake_reader"

    def __init__(self, response: dict[str, Any] | Exception) -> None:
        self.response = response
        self.calls = 0

    def extract(self, data: bytes, mime_type: str) -> dict[str, Any]:
        self.calls += 1
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


@pytest.fixture
def v(client: TestClient, org_a: H) -> Visit:
    visit = make_visit(client, org_a, stage="consult")
    r = put(client, org_a, "/organisations/current/policy", {"ai_processing_enabled": True})
    assert r.status_code == 200, r.text
    install_wording(client, org_a)
    grant(client, visit.recep, visit.patient["id"], "SPEECH_TRANSCRIPTION", "AI_PROCESSING")
    return visit


def use(monkeypatch: pytest.MonkeyPatch, reader: Any) -> Any:
    monkeypatch.setattr(router_module, "extractor_from_settings", lambda _s: reader)
    return reader


def upload(
    client: TestClient, h: H, patient_id: str, data: bytes = PDF, mime: str = "application/pdf"
) -> Any:
    return client.post(
        f"/api/v1/patients/{patient_id}/document-imports",
        headers={**h, "Content-Type": mime},
        content=data,
    )


def test_a_lab_report_is_proposed_and_only_the_accepted_results_are_filed(
    client: TestClient, v: Visit, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(monkeypatch, FakeReader(lab_response()))
    pid = v.patient["id"]
    r = upload(client, v.doctor, pid)
    assert r.status_code == 201, r.text
    imp = r.json()
    assert imp["status"] == "PENDING_REVIEW"
    assert imp["segments"][0]["patient_match"] == "MATCH"
    assert imp["segments"][0]["skipped"] == 1  # the entry with no value is reported, not dropped
    hba1c, glucose = imp["items"]
    assert (hba1c["test_name"], hba1c["value_numeric"], hba1c["unit"]) == ("HbA1c", "7.2", "%")
    assert hba1c["code"] == "4548-4" and hba1c["code_system"] == "LOINC"
    # Nothing is in the chart yet.
    assert get(client, v.doctor, f"/patients/{pid}/results").json() == []

    done = post(
        client, v.doctor, f"/document-imports/{imp['id']}/review", {"accept": [hba1c["id"]]}
    )
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "ACCEPTED"
    assert [i["decision"] for i in done.json()["items"]] == ["ACCEPTED", "LEFT_OUT"]

    results = get(client, v.doctor, f"/patients/{pid}/results").json()
    assert len(results) == 1
    res = results[0]
    assert res["source"] == "IMPORTED_DOCUMENT" and res["service_request_id"] is None
    assert res["interpretation"] == "HIGH"  # 7.2 against the lab's 4.0-5.6
    assert res["reviewed_at"] is not None  # reviewed by the doctor who filed it
    assert res["reported_at"].startswith("2026-11-02")
    assert "outside report" in res["comment"] and "4.0-5.6" in res["comment"]
    # It does not reappear as a result waiting for review.
    assert get(client, v.doctor, "/results/awaiting-review").json() == []

    again = post(
        client, v.doctor, f"/document-imports/{imp['id']}/review", {"accept": [glucose["id"]]}
    )
    assert again.status_code == 409
    audit = get(client, v.admin, "/audit-logs", limit=200).json()
    actions = [a["action"] for a in audit]
    assert "DOCUMENT_READ" in actions and "DOCUMENT_IMPORT_REVIEWED" in actions
    assert "HbA1c" not in str(audit)  # the audit trail records counts, never content


def test_prescriptions_and_vaccinations_go_to_the_patients_history(
    client: TestClient, v: Visit, monkeypatch: pytest.MonkeyPatch
) -> None:
    response = {
        "standardized_medical_documents": [
            {
                "document_type": "PRESCRIPTION",
                "fhir_bundle": bundle(
                    "Lakshmi Devi",
                    {
                        "resourceType": "MedicationRequest",
                        "medicationCodeableConcept": {
                            "coding": [{"system": "http://snomed.info/sct", "code": "1145423002"}],
                            "text": "Azithromycin 250 mg oral tablet",
                        },
                        "authoredOn": "2026-10-01T10:00:00Z",
                        "dosageInstruction": [
                            {"text": "1 tablet daily", "route": {"text": "Oral"}}
                        ],
                    },
                ),
            },
            {
                "document_type": "IMMUNIZATION",
                "fhir_bundle": bundle(
                    "Lakshmi Devi",
                    {
                        "resourceType": "Immunization",
                        "vaccineCode": {"text": "Tetanus toxoid"},
                        "occurrenceDateTime": "2025-06-01T10:30:00Z",
                        "lotNumber": "TT-2025-06",
                        "protocolApplied": [{"doseNumberPositiveInt": 2}],
                    },
                ),
            },
        ]
    }
    use(monkeypatch, FakeReader(response))
    pid = v.patient["id"]
    imp = upload(client, v.doctor, pid).json()
    ids = [i["id"] for i in imp["items"]]
    assert (
        post(client, v.doctor, f"/document-imports/{imp['id']}/review", {"accept": ids}).status_code
        == 200
    )

    meds = get(client, v.doctor, f"/patients/{pid}/clinical-state").json()["medications"]
    assert [m["name"] for m in meds] == ["Azithromycin 250 mg oral tablet"]
    vaccines = get(client, v.doctor, f"/patients/{pid}/history").json()["immunisations"]
    assert len(vaccines) == 1
    assert (vaccines[0]["vaccine"], vaccines[0]["given_on"], vaccines[0]["dose_number"]) == (
        "Tetanus toxoid",
        "2025-06-01",
        2,
    )
    assert vaccines[0]["given_here"] is False


def test_a_report_for_someone_else_must_be_confirmed_before_filing(
    client: TestClient, v: Visit, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(monkeypatch, FakeReader(lab_response("Ravi Teja")))
    imp = upload(client, v.doctor, v.patient["id"]).json()
    assert imp["segments"][0]["patient_match"] == "MISMATCH"
    assert imp["segments"][0]["patient"]["name"] == "Ravi Teja"
    first = imp["items"][0]["id"]
    refused = post(client, v.doctor, f"/document-imports/{imp['id']}/review", {"accept": [first]})
    assert refused.status_code == 409 and refused.json()["title"] == "patient_mismatch"
    assert get(client, v.doctor, f"/patients/{v.patient['id']}/results").json() == []
    ok = post(
        client,
        v.doctor,
        f"/document-imports/{imp['id']}/review",
        {"accept": [first], "patient_confirmed": True},
    )
    assert ok.status_code == 200, ok.text
    # Discarding needs no confirmation: nothing is filed.
    use(monkeypatch, FakeReader(lab_response(None)))
    other = upload(client, v.doctor, v.patient["id"]).json()
    assert other["segments"][0]["patient_match"] == "UNKNOWN"
    gone = post(client, v.doctor, f"/document-imports/{other['id']}/discard")
    assert gone.status_code == 200 and gone.json()["status"] == "DISCARDED"


def test_reading_needs_a_reader_ai_switched_on_and_the_patients_consent(
    client: TestClient, org_a: H, monkeypatch: pytest.MonkeyPatch
) -> None:
    visit = make_visit(client, org_a, stage="consult")
    pid = visit.patient["id"]
    reader = use(monkeypatch, None)
    r = upload(client, visit.doctor, pid)
    assert r.status_code == 409 and r.json()["title"] == "document_import_not_allowed"

    reader = use(monkeypatch, FakeReader(lab_response()))
    r = upload(client, visit.doctor, pid)  # AI processing is off for the organisation
    assert r.status_code == 409 and "switched off" in r.json()["detail"]
    put(client, org_a, "/organisations/current/policy", {"ai_processing_enabled": True})
    r = upload(client, visit.doctor, pid)
    assert r.status_code == 409 and r.json()["title"] == "consent_required"
    assert reader.calls == 0  # the file never reached the reader

    install_wording(client, org_a)
    grant(client, visit.recep, pid, "SPEECH_TRANSCRIPTION", "AI_PROCESSING")
    assert upload(client, visit.nurse, pid).status_code == 403  # importing is a doctor's task
    assert upload(client, visit.doctor, pid).status_code == 201


def test_only_real_pdfs_and_images_are_accepted(
    client: TestClient, v: Visit, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = use(monkeypatch, FakeReader(lab_response()))
    pid = v.patient["id"]
    assert upload(client, v.doctor, pid, mime="text/plain").status_code == 415
    assert upload(client, v.doctor, pid, data=b"<html>" + b"x" * 200).status_code == 415
    assert upload(client, v.doctor, pid, data=b"%PDF").status_code == 415  # too short
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 200
    assert upload(client, v.doctor, pid, data=png, mime="image/png").status_code == 201
    assert reader.calls == 1


def test_a_reader_failure_is_reported_and_metered_and_nothing_is_stored(
    client: TestClient, v: Visit, monkeypatch: pytest.MonkeyPatch, db: Session
) -> None:
    use(monkeypatch, FakeReader(ExtractionFailed("reader answered 500")))
    r = upload(client, v.doctor, v.patient["id"])
    assert r.status_code == 503 and "could not be read" in r.json()["detail"]
    set_tenant(db, None, bypass=True)
    assert db.execute(text("select count(*) from document_imports")).scalar() == 0
    status = db.execute(
        text("select status from ai_usage where feature = 'document_import'")
    ).scalar()
    assert status == "ERROR"


def test_imports_are_private_to_the_organisation(
    client: TestClient, v: Visit, org_b: H, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(monkeypatch, FakeReader(lab_response()))
    imp = upload(client, v.doctor, v.patient["id"]).json()
    assert get(client, org_b, f"/document-imports/{imp['id']}").status_code in (403, 404)
    assert len(get(client, v.doctor, f"/patients/{v.patient['id']}/document-imports").json()) == 1


def test_the_database_refuses_a_result_with_neither_an_order_nor_an_import(
    client: TestClient, v: Visit, db: Session
) -> None:
    set_tenant(db, None, bypass=True)
    with pytest.raises(IntegrityError, match="ck_investigation_results_order_or_import"):
        db.execute(
            text(
                "insert into investigation_results (id, organisation_id, patient_id, test_name, "
                "interpretation, source, reported_at) select gen_random_uuid(), organisation_id, "
                "id, 'Hb', 'UNKNOWN', 'LAB_RESULT', now() from patients where id = :p"
            ),
            {"p": v.patient["id"]},
        )
    db.rollback()


# ---- reading the toolkit's answer ------------------------------------------------------------


def test_the_proposal_takes_only_what_the_report_states() -> None:
    response = {
        "standardized_medical_documents": [
            {
                "document_type": "RADIOLOGY_REPORT",
                "fhir_bundle": bundle(
                    None,
                    {"resourceType": "Observation", "code": {"text": "CT Brain"}},
                    {
                        "resourceType": "DiagnosticReport",
                        "code": {
                            "coding": [{"system": "http://loinc.org", "code": "18748-4"}],
                            "text": "CT Brain",
                        },
                        "conclusion": "Normal CT Brain.",
                        "issued": "2026-01-01T18:00:00Z",
                    },
                ),
            },
            {"document_type": "DISCHARGE_SUMMARY", "fhir_bundle": bundle(None)},
            {"document_type": "LABORATORY_REPORT", "error": "ValueError"},
            {
                "document_type": "LABORATORY_REPORT",
                "fhir_bundle": bundle(
                    None,
                    {
                        "resourceType": "Observation",
                        "code": {"text": "Platelets"},
                        "valueQuantity": {"value": "not a number"},
                    },
                    {
                        "resourceType": "Observation",
                        "code": {"text": "Culture"},
                        "valueString": "No growth",
                    },
                ),
            },
        ]
    }
    segments, items = to_proposal(response)
    assert [s["note"] is None for s in segments] == [True, False, False, True]
    assert "not imported" in segments[1]["note"] and "could not be read" in segments[2]["note"]
    assert segments[0]["skipped"] == 0  # the radiology report's own observation is not an omission
    assert segments[3]["skipped"] == 1  # an unreadable number is skipped, not guessed
    ct, culture = items
    assert (ct["kind"], ct["conclusion"], ct["observed_on"], ct["code"]) == (
        "RADIOLOGY_REPORT",
        "Normal CT Brain.",
        "2026-01-01",
        "18748-4",
    )
    assert (culture["value_text"], culture["value_numeric"]) == ("No growth", None)


def test_the_toolkit_adapter_reports_failures_without_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: dict[str, Any] = {}

    def fake_post(url: str, **kw: Any) -> httpx.Response:
        sent.update(url=url, **kw)
        return httpx.Response(200, json={"standardized_medical_documents": []})

    monkeypatch.setattr(extractor_module.httpx, "post", fake_post)
    reader = ToolkitExtractor("http://10.0.0.5:8080/")
    assert reader.extract(PDF, "application/pdf") == {"standardized_medical_documents": []}
    assert sent["url"] == "http://10.0.0.5:8080/document_to_fhir"
    assert sent["headers"]["Content-Type"] == "application/pdf" and sent["content"] == PDF

    for answer in (
        httpx.Response(500, text="secret patient text"),
        httpx.Response(200, text="oops"),
    ):
        monkeypatch.setattr(extractor_module.httpx, "post", lambda url, **kw: answer)  # noqa: B023
        with pytest.raises(ExtractionFailed) as err:
            reader.extract(PDF, "application/pdf")
        assert "secret" not in str(err.value)


def test_the_reader_address_and_production_rules() -> None:
    assert address_problem("https://reader.example.com") is None
    assert address_problem("http://10.1.2.3:8080") is None
    assert address_problem("http://localhost:8080") is None
    assert address_problem("http://reader.example.com") is not None
    assert address_problem("http://8.8.8.8") is not None
    with pytest.raises(ValueError, match="DOCUMENT_EXTRACTOR_URL"):
        Settings(document_extractor="medical_data_toolkit")
    strong = {
        "environment": "production",
        "jwt_secret": "s" * 40,
        "field_encryption_key": "MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE=",
        "database_url": "postgresql+psycopg://app:long-password@db.internal:5432/aarogya",
    }
    with pytest.raises(ValueError, match="invents reports"):
        Settings(**strong, document_extractor="development")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="PATIENT_DATA_PROVIDERS"):
        Settings(  # type: ignore[arg-type]
            **strong,
            document_extractor="medical_data_toolkit",
            document_extractor_url="https://r.example.com",
        )
    ok = Settings(  # type: ignore[arg-type]
        **strong,
        document_extractor="medical_data_toolkit",
        document_extractor_url="https://r.example.com",
        patient_data_providers=["medical_data_toolkit"],
    )
    assert ok.document_extractor == "medical_data_toolkit"
