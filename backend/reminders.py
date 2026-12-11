"""Consent-gated email dispatch for the same occurrence that appears in-app."""
import hashlib
import logging
import os

from fastapi import APIRouter, Depends, HTTPException

from . import email_service, schemas
from .auth import transaction
from .care import appointments, patient
from .health import get_profile, schedule
from .store import PRODUCTION, account_active, audit, connect, entries, now

router = APIRouter(prefix="/api/health/reminder-preferences", tags=["Reminders"])
GRACE = 60 * 60
APPOINTMENT_EMAIL_WINDOW = 24 * 60 * 60
LEASE = 90
MAX_ATTEMPTS = 3
MAX_DAILY_OCCURRENCES = 40
log = logging.getLogger("wellnexa")


def provider():
    if os.getenv("WELLNEXA_REMINDER_EMAIL_ENABLED") != "1":
        return None
    name = os.getenv("EMAIL_PROVIDER", "").strip().lower()
    hosted = PRODUCTION or os.getenv("RENDER", "").strip().lower() == "true"
    if hosted and name in {"resend", "gmail_vercel"} and email_service.hosted_mail_configured():
        return name
    if not hosted and name == "mailpit":
        return name
    return None


def preference(db, user):
    if PRODUCTION and not provider():
        return {"email_enabled": False, "email_available": False,
                "email_verified": bool(user["email_verified"])}
    enabled = db.execute("SELECT 1 FROM reminder_preferences WHERE user_id=?", (user["id"],)).fetchone()
    return {"email_enabled": enabled is not None, "email_available": provider() is not None,
            "email_verified": bool(user["email_verified"])}


@router.get("")
def get_preferences(db=Depends(transaction, scope="function"), user=Depends(patient)):
    return preference(db, user)


@router.put("")
def set_preferences(data: schemas.ReminderPreferences, db=Depends(transaction, scope="function"), user=Depends(patient)):
    if PRODUCTION and not provider():
        raise HTTPException(503, "Reminder email is disabled. In-app reminders still work.")
    if data.email_enabled:
        if not user["email_verified"]:
            raise HTTPException(409, "Verify your email before turning on reminder emails.")
        if not provider():
            raise HTTPException(503, "Reminder email is not configured. In-app reminders still work.")
        db.execute("INSERT INTO reminder_preferences(user_id,enabled_since) VALUES(?,?) ON CONFLICT(user_id) DO NOTHING",
                   (user["id"], now()))
    else:
        db.execute("DELETE FROM reminder_preferences WHERE user_id=?", (user["id"],))
    audit(db, user["id"], "updated", "reminder_preferences")
    return preference(db, user)


def occurrence_fingerprint(owner, item):
    # Snoozing an occurrence must not generate a second external email.
    value = f"{owner}:{item['id']}:{item['occurrence_at']}"
    return hashlib.sha256(value.encode()).hexdigest()


def email_due_at(item, enabled_since, clock):
    """Return the eligible dispatch time; in-app due times are independent."""
    if item["snoozed"] or item["category"] == "refill":
        return None
    if "appointment_at" in item:
        visit_at = item["appointment_at"]
        window = max(visit_at - APPOINTMENT_EMAIL_WINDOW, item["reminder_ready_at"], enabled_since)
        return window if window <= clock < visit_at else None
    # A high label can start an hour in advance, but do not mail before due.
    at = item["when"]
    return at if max(enabled_since, clock - GRACE) <= at <= clock else None


def claim(owner, expected_provider, clock):
    with connect() as db:
        user = db.execute("""SELECT u.id,u.role,u.email,u.email_verified,p.enabled_since
                             FROM users u JOIN reminder_preferences p ON p.user_id=u.id
                             WHERE u.id=? AND u.role='patient' AND u.email_verified=1""", (owner,)).fetchone()
        if not user or not account_active(db, owner) or provider() != expected_provider:
            return None
        rows = entries(db, owner, ["reminder", "reminder_state", "medicine", "dose"])
        occurrences = schedule(db, user, rows, appointments(db, user), get_profile(db, owner), stamp=clock)
        # An appointment expires at its start time. Other due reminders should
        # not delay it when several items become eligible on the same pass.
        for item in sorted(occurrences, key=lambda item: ("appointment_at" not in item, item.get("appointment_at", item["when"]))):
            due_at = email_due_at(item, user["enabled_since"], clock)
            if due_at is None:
                continue
            fingerprint = occurrence_fingerprint(owner, item)
            previous = db.execute("SELECT * FROM reminder_delivery WHERE fingerprint=?", (fingerprint,)).fetchone()
            if previous:
                if (expected_provider != "resend" or previous["channel"] != expected_provider
                    or previous["state"] not in ("retry", "attempting") or previous["attempts"] >= MAX_ATTEMPTS
                    or previous["changed"] + LEASE > clock):
                    continue
                claimed = db.execute("""UPDATE reminder_delivery SET state='attempting',changed=?,attempts=attempts+1
                    WHERE fingerprint=? AND state=? AND changed=? RETURNING attempts""",
                    (clock, fingerprint, previous["state"], previous["changed"])).fetchone()
            else:
                attempted = db.execute("SELECT count(*) FROM reminder_delivery WHERE user_id=? AND due_at>=?",
                                       (owner, clock - 86400)).fetchone()[0]
                if attempted >= MAX_DAILY_OCCURRENCES:
                    continue
                claimed = db.execute("""INSERT INTO reminder_delivery (fingerprint,user_id,due_at,changed,state,attempts,channel)
                    VALUES(?,?,?,?,'attempting',1,?) ON CONFLICT(fingerprint) DO NOTHING RETURNING attempts""",
                    (fingerprint, owner, clock, clock, expected_provider)).fetchone()
            if claimed:
                return fingerprint, claimed["attempts"]
    return None


def current_recipient(owner, expected_provider, fingerprint, clock):
    # Revalidate consent/address and occurrence just before provider handoff.
    # An email already handed to the provider cannot be recalled.
    if provider() != expected_provider:
        return None
    with connect(write=False) as db:
        user = db.execute("""SELECT u.id,u.role,u.email,u.email_verified,p.enabled_since
                             FROM users u JOIN reminder_preferences p ON p.user_id=u.id
                             WHERE u.id=? AND u.role='patient' AND u.email_verified=1""", (owner,)).fetchone()
        if not user or not account_active(db, owner):
            return None
        rows = entries(db, owner, ["reminder", "reminder_state", "medicine", "dose"])
        if any(occurrence_fingerprint(owner, item) == fingerprint
               and email_due_at(item, user["enabled_since"], clock) is not None
               for item in schedule(db, user, rows, appointments(db, user), get_profile(db, owner), stamp=clock)):
            return user["email"]
    return None


def dispatch_one(owner, expected_provider, clock):
    job = claim(owner, expected_provider, clock)
    if not job:
        return False
    fingerprint, attempts = job
    email = current_recipient(owner, expected_provider, fingerprint, clock)
    try:
        accepted = bool(email and email_service.send_reminder(email, idempotency_key=f"wellnexa-reminder-{fingerprint}"))
    except Exception:
        accepted = False
        log.warning("WellNexa reminder acceptance could not be confirmed.")
    # Gmail/SMTP is not idempotent. Never re-send an ambiguous attempt.
    state = "accepted" if accepted else ("retry" if email and expected_provider == "resend" and attempts < MAX_ATTEMPTS else "unconfirmed")
    with connect() as db:
        db.execute("UPDATE reminder_delivery SET state=?,changed=? WHERE fingerprint=? AND state='attempting' AND attempts=?",
                   (state, now(), fingerprint, attempts))
    return True


def dispatch_batch(users, mode, stop):
    for item in users:
        if stop.is_set():
            break
        try:
            dispatch_one(item["user_id"], mode, now())
        except Exception:
            # Never include account IDs, addresses, or reminder details in worker logs.
            log.warning("WellNexa could not process one account’s reminders.")


def work(stop):
    cursor = ""
    last_cleanup = 0
    while not stop.is_set():
        try:
            mode = provider()
            if mode:
                with connect() as db:
                    clock = now()
                    if clock - last_cleanup >= 3600:
                        db.execute("DELETE FROM reminder_delivery WHERE changed<?", (clock - 30 * 86400,))
                        last_cleanup = clock
                    # Recover an interrupted non-idempotent job without retrying it.
                    db.execute("""UPDATE reminder_delivery SET state='unconfirmed',changed=?
                                  WHERE state='attempting' AND (channel<>'resend' OR attempts>=?)
                                    AND changed<?""", (now(), MAX_ATTEMPTS, now() - LEASE))
                    users = list(db.execute("""SELECT p.user_id FROM reminder_preferences p JOIN users u ON u.id=p.user_id
                                               WHERE p.user_id>? AND u.role='patient' AND u.email_verified=1
                                               ORDER BY p.user_id LIMIT 20""", (cursor,)))
                cursor = users[-1]["user_id"] if len(users) == 20 else ""
                dispatch_batch(users, mode, stop)
        except Exception:
            log.warning("WellNexa reminder worker could not complete a cycle.")
        stop.wait(20)
