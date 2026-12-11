"""Isolated demo accounts and virtual, patient-only booking simulations."""

import os

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from . import store

MANUAL_DOCTOR = "doctor@wellnexa.example"
AUTO_DOCTORS = {
    f"booking-demo-{number:02d}@wellnexa.example": f"Demo Doctor {number:02d}"
    for number in range(2, 7)
}


MANUAL_PROFILES = {
    "arjun-mehta": (MANUAL_DOCTOR, "Dr. Arjun Mehta", "General medicine"),
    "ishita-desai": ("booking-demo-07@wellnexa.example", "Dr. Ishita Desai", "Eye care"),
    "kabir-shah": ("booking-demo-08@wellnexa.example", "Dr. Kabir Shah", "Orthopedics"),
    "neha-rao": ("booking-demo-09@wellnexa.example", "Dr. Neha Rao", "Family medicine"),
    "rohan-iyer": ("booking-demo-10@wellnexa.example", "Dr. Rohan Iyer", "Sports medicine"),
}
EXTRA_MANUAL = {email: name for email, name, _ in MANUAL_PROFILES.values() if email != MANUAL_DOCTOR}
SPECIALTIES = {email: specialty for email, _, specialty in MANUAL_PROFILES.values()}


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
    if email == MANUAL_DOCTOR or email in EXTRA_MANUAL:
        return "manual" if isolated_demo() else None
    return None


def fixture_allowed(email):
    # Also hide the new fixture identities if a demo dump is ever copied into
    # the wrong environment. The historical manual fixture is retired on hosted.
    return (email not in AUTO_DOCTORS and email not in EXTRA_MANUAL or isolated_demo()) and not (
        store.PRODUCTION and email == MANUAL_DOCTOR
    )

# These are display profiles only. They have no accounts, inboxes or access grants.
PUBLIC_PROFILES = {f"sim-{slug}": (name, specialty) for slug, (_, name, specialty) in MANUAL_PROFILES.items()}


def public_profiles():
    return (PUBLIC_PROFILES if store.PRODUCTION and not store.HOSTED_DEMO
            and os.getenv("WELLNEXA_PUBLIC_SIMULATION_BOOKINGS") == "1" else {})
