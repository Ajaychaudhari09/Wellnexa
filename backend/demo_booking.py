"""Synthetic booking fixtures, enabled only with an isolated demo database."""

import os

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from . import store

MANUAL_DOCTOR = "doctor@wellnexa.example"
AUTO_DOCTORS = {
    f"booking-demo-{number:02d}@wellnexa.example": f"Demo Doctor {number:02d}"
    for number in range(2, 7)
}


def isolated_demo():
    if store.HOSTED_DEMO:
        return True
    if (store.PRODUCTION or os.getenv("WELLNEXA_DEMO") != "1"
            or os.getenv("WELLNEXA_LOCAL_LAUNCH") != "1" or not store.DATABASE_URL):
        return False
    try:
        url = make_url(store.DATABASE_URL.replace("postgres://", "postgresql://", 1))
    except (ArgumentError, ValueError, TypeError):
        return False
    return (
        url.host in {"127.0.0.1", "::1"}
        and url.database == "wellnexa_demo"
        and dict(url.query) == {"sslmode": "disable"}
    )


def mode_for(email):
    if email in AUTO_DOCTORS:
        return "automatic" if isolated_demo() else None
    if email == MANUAL_DOCTOR:
        return "manual" if isolated_demo() else None
    return None


def fixture_allowed(email):
    # Also hide the new fixture identities if a demo dump is ever copied into
    # the wrong environment. The historical manual fixture is retired on hosted.
    return (email not in AUTO_DOCTORS or isolated_demo()) and not (
        store.PRODUCTION and email == MANUAL_DOCTOR
    )
