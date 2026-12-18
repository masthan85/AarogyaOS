"""Demo data for trying the app on a development machine: `python -m app.cli demo-seed`.

Creates (once) an organisation "demo-clinic" with one user per role, a facility, a doctor profile
with working hours, recording and AI switched on, consent wording published, and an invented
patient. Every account uses the same password. In development that is the published demo password.
On a staging server (a test system on the internet, invented patients only) it is the operator's
own AAROGYA_DEMO_PASSWORD, and the seed refuses to run without one. It never runs in production.
Nothing here is real: names, numbers and the patient are made up.
"""

import logging
import sys
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.db import create_db_engine, create_sessionmaker, set_tenant
from app.core.security import hash_password
from app.main import create_app
from app.modules.identity.models import Role, User, UserRole
from app.modules.identity.seed import sync_reference_data

PASSWORD = "Demo-pass-2026!"  # noqa: S105  (published on purpose; development only)
SLUG = "demo-clinic"
PLATFORM_EMAIL = "platform@demo.example.com"
API = "/api/v1"
STAFF = [
    ("doctor", "doctor@demo.example.com", "Dr Demo Doctor"),
    ("nurse", "nurse@demo.example.com", "Demo Nurse"),
    ("receptionist", "reception@demo.example.com", "Demo Receptionist"),
    ("pharmacist", "pharmacist@demo.example.com", "Demo Pharmacist"),
    ("lab_technician", "lab@demo.example.com", "Demo Lab Technician"),
    ("billing_staff", "billing@demo.example.com", "Demo Billing Clerk"),
]


def _ensure_platform_admin(settings: Settings, password: str) -> None:
    engine = create_db_engine(settings.database_url)
    try:
        with create_sessionmaker(engine)() as session:
            sync_reference_data(session)
            set_tenant(session, None, bypass=True)
            if session.scalar(
                select(User).where(User.organisation_id.is_(None), User.email == PLATFORM_EMAIL)
            ):
                return
            user = User(
                organisation_id=None,
                email=PLATFORM_EMAIL,
                full_name="Demo Platform Administrator",
                password_hash=hash_password(password),
            )
            session.add(user)
            session.flush()
            role = session.scalar(select(Role).where(Role.key == "super_admin"))
            assert role is not None
            session.add(UserRole(user_id=user.id, role_id=role.id, organisation_id=None))
            session.commit()
    finally:
        engine.dispose()


def _login(client: TestClient, email: str, org: str | None, password: str) -> dict[str, str]:
    r = client.post(
        f"{API}/auth/login", json={"organisation_slug": org, "email": email, "password": password}
    )
    if r.status_code != 200:
        raise SystemExit(
            f"Could not sign in as {email} ({r.status_code}). Was its password changed?"
        )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _ok(r: Any, what: str) -> Any:
    if r.status_code not in (200, 201):
        raise SystemExit(f"{what} failed: {r.status_code} {r.text[:300]}")
    return r.json()


def run(settings: Settings) -> int:
    logging.disable(
        logging.INFO
    )  # the seed drives the API in-process; keep its request log out of view
    try:
        return _run(settings)
    finally:
        logging.disable(logging.NOTSET)


def _run(settings: Settings) -> int:
    if settings.environment == "production":
        print("Refusing to create demo accounts in production.")
        return 1
    password = PASSWORD
    if settings.environment == "staging":
        password = settings.demo_password.get_secret_value()
        if not password:
            print(
                "Set AAROGYA_DEMO_PASSWORD (12 or more characters) first: on a staging server the "
                "demo accounts must not use the published development password."
            )
            return 1
    _ensure_platform_admin(settings, password)
    with TestClient(create_app(settings)) as client:
        platform = _login(client, PLATFORM_EMAIL, None, password)
        exists = any(
            o["slug"] == SLUG
            for o in _ok(client.get(f"{API}/organisations", headers=platform), "List")
        )
        if exists:
            print(f"Organisation '{SLUG}' already exists; leaving it as it is.")
        else:
            _ok(
                client.post(
                    f"{API}/organisations",
                    headers=platform,
                    json={
                        "name": "Demo Clinic",
                        "slug": SLUG,
                        "admin_email": "admin@demo.example.com",
                        "admin_full_name": "Demo Administrator",
                        "admin_password": password,
                    },
                ),
                "Create organisation",
            )
            admin = _login(client, "admin@demo.example.com", SLUG, password)
            facility = _ok(
                client.post(
                    f"{API}/facilities",
                    headers=admin,
                    json={"name": "Demo Clinic Main", "code": "MAIN"},
                ),
                "Create facility",
            )
            users: dict[str, Any] = {}
            for role, email, name in STAFF:
                users[role] = _ok(
                    client.post(
                        f"{API}/users",
                        headers=admin,
                        json={
                            "email": email,
                            "full_name": name,
                            "password": password,
                            "roles": [role],
                        },
                    ),
                    f"Create {role}",
                )
            prac = _ok(
                client.post(
                    f"{API}/practitioners",
                    headers=admin,
                    json={
                        "user_id": users["doctor"]["id"],
                        "facility_id": facility["id"],
                        "specialty": "Neurosurgery",
                        "consultation_minutes": 15,
                    },
                ),
                "Create doctor profile",
            )
            hours = [
                {"weekday": d, "start_time": "09:00:00", "end_time": "17:00:00"} for d in range(7)
            ]
            _ok(
                client.put(
                    f"{API}/practitioners/{prac['id']}/working-hours",
                    headers=admin,
                    json={"hours": hours},
                ),
                "Set working hours",
            )
            _ok(
                client.put(
                    f"{API}/organisations/current/policy",
                    headers=admin,
                    json={"recording_enabled": True, "ai_processing_enabled": True},
                ),
                "Switch on recording and AI",
            )
            _ok(
                client.post(f"{API}/consent-policies/install-templates", headers=admin),
                "Consent wording",
            )
            reception = _login(client, "reception@demo.example.com", SLUG, password)
            _ok(
                client.post(
                    f"{API}/patients",
                    headers=reception,
                    json={
                        "full_name": "Demo Patient",
                        "age_years": 42,
                        "administrative_gender": "male",
                        "mobile": "9876543210",
                        "confirm_not_duplicate": True,
                    },
                ),
                "Register patient",
            )
            print("Demo organisation created.")
    shown = PASSWORD if password == PASSWORD else "the one in AAROGYA_DEMO_PASSWORD"
    print(f"\nSign in with organisation '{SLUG}' and password {shown!r}:")
    print("  admin@demo.example.com  doctor@demo.example.com  nurse@demo.example.com")
    print("  reception@demo.example.com  billing@demo.example.com")
    print("  pharmacist@demo.example.com  lab@demo.example.com")
    print("These are demo accounts for invented patients: never use them with real data.")
    return 0


def main() -> int:
    from app.core.config import get_settings

    return run(get_settings())


if __name__ == "__main__":
    sys.exit(main())
