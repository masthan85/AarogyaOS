"""Readers that turn an outside report into FHIR, behind one small interface.

`medical_data_toolkit` calls Google Health's open-source Medical Data Toolkit
(github.com/Google-Health/medical-data-toolkit) run as a service you host. It classifies the
document, extracts its contents with a language model of its own configuration, codes tests to
LOINC and medicines and vaccines to SNOMED CT India, and returns ABDM-profile FHIR bundles. Which
model it uses, and therefore where the document goes, is decided where it is deployed: run it
against a model you host (for example MedGemma) and nothing leaves your network.

`development` returns invented reports and never reads the file. It is refused in production.
"""

import ipaddress
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

ACCEPTED_TYPES = ("application/pdf", "image/jpeg", "image/png")


class ExtractionFailed(Exception):
    """The reader could not be reached or returned something unusable. Never carries content."""


class DocumentExtractor(Protocol):
    name: str

    def extract(self, data: bytes, mime_type: str) -> dict[str, Any]:
        """The toolkit's response: {"standardized_medical_documents": [...]}."""
        ...


def _bundle(patient: dict[str, Any], *resources: dict[str, Any]) -> dict[str, Any]:
    return {
        "resourceType": "Bundle",
        "type": "document",
        "entry": [{"resource": r} for r in (patient, *resources)],
    }


_DEV_PATIENT = {
    "resourceType": "Patient",
    "name": [{"text": "Demo Patient"}],
    "gender": "male",
}


class DevelopmentExtractor:
    """Invented reports for trying the flow. The file is never read."""

    name = "development"

    def extract(self, data: bytes, mime_type: str) -> dict[str, Any]:
        lab = _bundle(
            _DEV_PATIENT,
            {
                "resourceType": "Observation",
                "status": "final",
                "code": {
                    "coding": [{"system": "http://loinc.org", "code": "4548-4"}],
                    "text": "Hemoglobin A1c/Hemoglobin.total in Blood",
                },
                "effectiveDateTime": "2026-01-01T10:00:00Z",
                "valueQuantity": {"value": 7.2, "unit": "%"},
                "referenceRange": [{"low": {"value": 4.0}, "high": {"value": 5.6}}],
            },
            {
                "resourceType": "Observation",
                "status": "final",
                "code": {
                    "coding": [{"system": "http://loinc.org", "code": "2345-7"}],
                    "text": "Glucose [Mass/volume] in Serum or Plasma",
                },
                "effectiveDateTime": "2026-01-01T10:00:00Z",
                "valueQuantity": {"value": 104, "unit": "mg/dL"},
                "referenceRange": [{"low": {"value": 70}, "high": {"value": 100}}],
            },
        )
        rx = _bundle(
            _DEV_PATIENT,
            {
                "resourceType": "MedicationRequest",
                "status": "active",
                # No code: an invented report must not carry codes that look real.
                "medicationCodeableConcept": {"text": "Metformin 500 mg oral tablet"},
                "authoredOn": "2026-01-01T10:00:00Z",
                "dosageInstruction": [
                    {"text": "1 tablet twice daily after food", "route": {"text": "Oral"}}
                ],
            },
        )
        return {
            "standardized_medical_documents": [
                {
                    "document_type": "LABORATORY_REPORT",
                    "start_page": 1,
                    "end_page": 1,
                    "fhir_bundle": lab,
                },
                {
                    "document_type": "PRESCRIPTION",
                    "start_page": 2,
                    "end_page": 2,
                    "fhir_bundle": rx,
                },
            ]
        }


def address_problem(url: str) -> str | None:
    """Why this address may not be used, or None. https, or plain http on a private network."""
    parsed = urlparse(url)
    if parsed.scheme not in ("https", "http") or not parsed.hostname:
        return "must be an http(s) address"
    if parsed.scheme == "https":
        return None
    host = parsed.hostname
    if host == "localhost":
        return None
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        # A plain-http name could resolve anywhere; only allow names that are clearly internal.
        return None if "." not in host else "must use https unless it is on a private network"
    return None if ip.is_private or ip.is_loopback else "must use https on a public address"


class ToolkitExtractor:
    name = "medical_data_toolkit"

    def __init__(self, base_url: str, *, timeout_seconds: float = 180.0) -> None:
        self._url = base_url.rstrip("/") + "/document_to_fhir"
        self._timeout = timeout_seconds

    def extract(self, data: bytes, mime_type: str) -> dict[str, Any]:
        try:
            r = httpx.post(
                self._url,
                content=data,
                headers={"Content-Type": mime_type},
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise ExtractionFailed(f"reader unreachable ({type(exc).__name__})") from None
        if r.status_code != 200:
            raise ExtractionFailed(f"reader answered {r.status_code}")
        try:
            body = r.json()
        except ValueError:
            raise ExtractionFailed("reader answered with something other than JSON") from None
        if not isinstance(body, dict) or not isinstance(
            body.get("standardized_medical_documents"), list
        ):
            raise ExtractionFailed("reader answered in an unexpected shape")
        return body


def extractor_from_settings(settings: Any) -> DocumentExtractor | None:
    choice = settings.document_extractor
    if choice == "medical_data_toolkit":
        return ToolkitExtractor(settings.document_extractor_url)
    if choice == "development":
        return DevelopmentExtractor()
    return None
