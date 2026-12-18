"""Staging: a test server on the internet for invented patients, with production's security."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.demo_seed import PASSWORD, SLUG, run
from app.main import create_app

STRONG = "Staging-only-pass-2026"


def _staging(**kw: Any) -> Settings:
    base: dict[str, Any] = {
        "environment": "staging",
        "test_data_only": True,
        "jwt_secret": "x" * 40,
        "field_encryption_key": "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVowMTIzNDU=",
        "database_url": "postgresql+psycopg://aarogya_app:real-password@db/aarogya",
    }
    return Settings(**{**base, **kw})


def test_staging_needs_the_operator_to_confirm_invented_patients_only() -> None:
    with pytest.raises(ValueError, match="AAROGYA_TEST_DATA_ONLY"):
        _staging(test_data_only=False)
    assert _staging().internet_facing


def test_staging_keeps_productions_security_rules() -> None:
    for bad in (
        {"jwt_secret": "short"},
        {"cors_origins": ["*"]},
        {"database_url": "postgresql+psycopg://aarogya_app:aarogya_app@db/aarogya"},
        {"field_encryption_key": Settings().field_encryption_key},
        {"sarvam_url": "ws://insecure.example/ws"},
    ):
        with pytest.raises(ValueError):
            _staging(**bad)
    assert _staging().single_instance_guard is True
    assert _staging(redis_url="redis://cache:6379/0").single_instance_guard is False


def test_staging_chooses_providers_deliberately_and_may_use_the_stand_ins() -> None:
    s = _staging()
    assert s.speech_provider == "" and s.llm_provider == ""  # nothing is defaulted
    s = _staging(
        speech_provider="development", llm_provider="development", document_extractor="development"
    )
    assert s.document_extractor == "development"
    # Real vendors need no data-processing agreement here, because no patient data may be entered.
    assert _staging(speech_provider="sarvam", llm_provider="anthropic").llm_provider == "anthropic"
    with pytest.raises(ValueError, match="PATIENT_DATA_PROVIDERS"):
        Settings(**{**_staging().model_dump(), "environment": "production", "llm_provider": "x"})


def test_the_demo_password_must_be_the_operators_own() -> None:
    for bad in ("short", PASSWORD):
        with pytest.raises(ValueError, match="AAROGYA_DEMO_PASSWORD"):
            _staging(demo_password=bad)
    assert _staging(demo_password=STRONG).demo_password.get_secret_value() == STRONG


def test_a_staging_api_hides_its_docs_and_metrics_and_sends_hsts(settings: Settings) -> None:
    staged = settings.model_copy(update={"environment": "staging", "test_data_only": True})
    app = create_app(staged)
    with TestClient(app) as c:
        assert c.get("/docs").status_code == 404
        assert c.get("/metrics").status_code == 404  # no token configured
        assert "strict-transport-security" in c.get("/health").headers
    app.state.engine.dispose()


def test_demo_seed_on_staging_uses_the_operators_password(settings: Settings) -> None:
    staged = settings.model_copy(update={"environment": "staging", "test_data_only": True})
    assert run(staged) == 1  # no AAROGYA_DEMO_PASSWORD: refuses
    staged = staged.model_copy(update={"demo_password": SecretStr(STRONG)})
    assert run(staged) == 0
    with TestClient(create_app(settings)) as c:

        def status(password: str) -> int:
            return c.post(
                "/api/v1/auth/login",
                json={
                    "organisation_slug": SLUG,
                    "email": "doctor@demo.example.com",
                    "password": password,
                },
            ).status_code

        assert status(STRONG) == 200
        assert status(PASSWORD) == 401  # the published password does not open a staging server
