import os
from bisect import bisect_right
from collections import defaultdict
from datetime import datetime, time, timedelta
from hashlib import sha256
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field

from . import demo_booking, schemas as S
from .auth import authorization, transaction
from .store import (OPERATOR_POLICY, account_active, audit, entries, local_admin_request,
                    now, operator_policy, put, reveal, seal, set_operator_policy, uid)

router = APIRouter(prefix="/api", tags=["Care"])


def require_local_admin(request: Request):
    if not local_admin_request(request):
        raise HTTPException(404, "API route unavailable.")


admin_router = APIRouter(prefix="/api", tags=["Local administrator"], dependencies=[Depends(require_local_admin)])
patient = authorization("patient")
doctor = authorization("doctor", verified=True)
staff = authorization("admin")
clinician = authorization("doctor")
member = authorization("patient", "doctor")
VISIT_SECONDS = 30 * 60
CATEGORY = {"profile": ("profile",), "labs": ("lab",), "medicines": ("medicine",),
            "vitals": ("vital",), "fitness": ("fitness",), "nutrition": ("food",)}


def verified_doctor(db, ident):
    row = db.execute("SELECT id,name,email FROM users WHERE id=? AND role='doctor' AND verified=1 AND totp IS NOT NULL",
                     (ident,)).fetchone()
    if not row or not demo_booking.fixture_allowed(row["email"]) or not account_active(db, ident):
        raise HTTPException(404, "Verified doctor unavailable.")
    return row


def booking_doctor(db, ident):
    if ident in demo_booking.public_profiles():
        return {"id": ident, "simulation": True, "email": None}
    return dict(verified_doctor(db, ident))


def timestamp(value: datetime):
    if value.utcoffset() is None:
        raise HTTPException(422, "Supply a date and time with a timezone.")
    return int(value.timestamp())


def appt(row):
    details = reveal(row["payload"], f'appointment:{row["id"]}:{row["patient"]}')
    simulation = demo_booking.PUBLIC_PROFILES.get(details.get("simulation_profile")) if not row["doctor"] else None
    demo_mode = "simulation" if simulation else demo_booking.mode_for(row["doctor_email"])
    return {"id": row["id"], "doctor": row["doctor"], "patient": row["patient"], "when": row["slot"],
            "status": row["status"], "doctor_name": f"Simulated · {simulation[0]}" if simulation else row["doctor_name"],
            "patient_name": row["patient_name"], **details,
            **({"demo_booking": demo_mode} if demo_mode else {})}


def appointments(db, user):
    column = "patient" if user["role"] == "patient" else "doctor"
    return [appt(row) for row in db.execute(f"""SELECT a.*,d.name AS doctor_name,d.email AS doctor_email,p.name AS patient_name
                FROM appointments a LEFT JOIN users d ON a.doctor=d.id JOIN users p ON a.patient=p.id
                WHERE a.{column}=? ORDER BY slot""", (user["id"],))]


def visit(db, ident, owner, column):
    row = db.execute(f"SELECT * FROM appointments WHERE id=? AND {column}=?", (ident, owner)).fetchone()
    if not row:
        raise HTTPException(404, "Appointment unavailable.")
    return row


AVAILABILITY = "doctor_availability"
BOOKING_HORIZON = 30 * 86400


DEMO_CLINIC_ZONE = ZoneInfo("Asia/Kolkata")


def simulated_clinic_slots(clock):
    # Thirty-minute routine visits, Monday to Saturday, in clinic time.
    # A session must finish before closing and start at least 30 minutes ahead.
    today = datetime.fromtimestamp(clock, DEMO_CLINIC_ZONE).date()
    limit = clock + 14 * 86400
    slots = []
    for offset in range(15):
        day = today + timedelta(days=offset)
        if day.weekday() == 6:
            continue
        first = int(datetime.combine(day, time(9), DEMO_CLINIC_ZONE).timestamp())
        last = int(datetime.combine(day, time(17), DEMO_CLINIC_ZONE).timestamp())
        slots.extend(start for start in range(first, last, VISIT_SECONDS) if clock + VISIT_SECONDS <= start < limit)
    return slots


def published_slots(db, clinician_record, clock):
    if clinician_record["id"] in demo_booking.PUBLIC_PROFILES or demo_booking.mode_for(clinician_record["email"]):
        return simulated_clinic_slots(clock)
    rows = entries(db, clinician_record["id"], [AVAILABILITY])
    return [slot for slot in (rows[0]["slots"] if rows else []) if clock < slot <= clock + BOOKING_HORIZON]


def free_slots(db, clinician_record, clock, owner=None, ignore=None):
    slots = published_slots(db, clinician_record, clock)
    if not slots:
        return []
    booked = db.execute("""SELECT id,slot FROM appointments
        WHERE slot>? AND slot<? AND ((doctor=? AND status IN ('requested','approved'))
          OR (patient=? AND status IN ('requested','approved','scheduled')))""",
        (slots[0] - VISIT_SECONDS, slots[-1] + VISIT_SECONDS, clinician_record["id"], owner)).fetchall()
    occupied = sorted(row["slot"] for row in booked if row["id"] != ignore)

    return list(open_slots(slots, occupied))


def open_slots(slots, occupied):
    for slot in slots:
        i = bisect_right(occupied, slot - VISIT_SECONDS)
        if i == len(occupied) or occupied[i] >= slot + VISIT_SECONDS:
            yield slot


def require_published_slot(db, clinician_record, slot, clock):
    if not clinician_record:
        return  # explicitly logged outside visits do not book a clinic
    if slot not in published_slots(db, clinician_record, clock):
        raise HTTPException(409, "This doctor has not published that time. Choose an available slot.")


@router.get("/doctors/{ident}/slots")
def doctor_slots(ident: str, reschedule_id: str | None = None,
                 db=Depends(transaction, scope="function"), user=Depends(patient)):
    record = booking_doctor(db, ident)
    current = None
    clock = now()
    if reschedule_id:
        current = visit(db, reschedule_id, user["id"], "patient")
        details = reveal(current["payload"], f'appointment:{reschedule_id}:{user["id"]}')
        if (current["doctor"] or details.get("simulation_profile")) != ident:
            raise HTTPException(404, "Appointment unavailable.")
        if current["status"] not in ("requested", "approved") or current["slot"] <= clock:
            raise HTTPException(409, "This appointment cannot be rescheduled.")
    slots = free_slots(db, record, clock, user["id"], reschedule_id)
    if current is not None:
        slots = [slot for slot in slots if slot != current["slot"]]
    return {"slots": slots, "duration_minutes": 30}


@router.get("/doctor/availability")
def doctor_availability(db=Depends(transaction, scope="function"), user=Depends(doctor)):
    record = verified_doctor(db, user["id"])
    simulated = bool(demo_booking.mode_for(record["email"]))
    return {"simulated": simulated, "slots": [] if simulated else published_slots(db, record, now())}


def edit_availability(db, user, slot, adding):
    record = verified_doctor(db, user["id"])
    if demo_booking.mode_for(record["email"]):
        raise HTTPException(409, "The classroom schedule is generated automatically.")
    clock = now()
    if not clock < slot <= clock + BOOKING_HORIZON:
        raise HTTPException(422, "Publish a future time in the next 30 days.")
    rows = entries(db, user["id"], [AVAILABILITY])
    slots = published_slots(db, record, clock)
    if adding:
        if slot in slots:
            return {"slots": slots}
        if len(slots) >= 120 or any(abs(slot - other) < VISIT_SECONDS for other in slots):
            raise HTTPException(409, "Choose a non-overlapping start time (up to 120 future slots).")
        slots.append(slot)
    else:
        # Withdrawing a published slot never silently cancels a booking.
        slots = [other for other in slots if other != slot]
    slots.sort()
    put(db, user["id"], AVAILABILITY, {"slots": slots}, rows[0]["id"] if rows else None)
    audit(db, user["id"], "published" if adding else "withdrew", "appointment_availability")
    return {"slots": slots}


@router.post("/doctor/availability")
def add_availability(data: S.AvailabilitySlot, db=Depends(transaction, scope="function"), user=Depends(doctor)):
    return edit_availability(db, user, timestamp(data.when) // 60 * 60, True)


@router.delete("/doctor/availability/{slot}")
def remove_availability(slot: int, db=Depends(transaction, scope="function"), user=Depends(doctor)):
    return edit_availability(db, user, slot, False)


@router.get("/doctors")
def doctors(db=Depends(transaction, scope="function"), user=Depends(patient)):
    clinicians = [
        row for row in db.execute("SELECT id,name,email FROM users WHERE role='doctor' AND verified=1 AND totp IS NOT NULL ORDER BY name")
        if demo_booking.fixture_allowed(row["email"]) and account_active(db, row["id"])
    ]
    simulations = demo_booking.public_profiles()
    if not clinicians and not simulations:
        return []
    clock = now()
    patient_slots, doctor_slots = [], defaultdict(list)
    # Read each relevant reservation once. No appointment details or other patient IDs leave this query.
    for booking in db.execute("""SELECT doctor,slot,status,(patient=?) AS own_visit
        FROM appointments WHERE slot>? AND slot<? AND (
            (patient=? AND status IN ('requested','approved','scheduled')) OR
            (doctor IN (SELECT id FROM users WHERE role='doctor' AND verified=1 AND totp IS NOT NULL)
             AND status IN ('requested','approved'))
        ) ORDER BY slot""", (user["id"], clock - VISIT_SECONDS, clock + BOOKING_HORIZON + VISIT_SECONDS, user["id"])):
        if booking["own_visit"]:
            patient_slots.append(booking["slot"])
        if booking["status"] in ("requested", "approved") and booking["doctor"]:
            doctor_slots[booking["doctor"]].append(booking["slot"])
    result = []
    for row in clinicians:
        ident = row["id"]
        mode = demo_booking.mode_for(row["email"])
        occupied = sorted(patient_slots + doctor_slots[ident])
        entry = {"id": ident, "name": row["name"],
                 "next_available": next(open_slots(published_slots(db, row, clock), occupied), None)}
        if mode:
            entry["demo_booking"] = mode
            if row["email"] in demo_booking.SPECIALTIES:
                entry["specialty"] = demo_booking.SPECIALTIES[row["email"]]
        result.append(entry)
    if simulations:
        first_id = next(iter(simulations))
        times = published_slots(db, {"id": first_id, "email": None}, clock)
        next_available = next(open_slots(times, patient_slots), None)
        result.extend({"id": ident, "name": name, "specialty": specialty, "demo_booking": "simulation",
                       "next_available": next_available} for ident, (name, specialty) in simulations.items())
    return result


@router.get("/doctor/appointment-notices")
def appointment_notices(db=Depends(transaction, scope="function"), user=Depends(doctor)):
    # Derive the notification from the current queue. No patient names, reasons
    # or other clinic records are returned by this polling endpoint.
    pending = db.execute("""SELECT id, slot FROM appointments
                            WHERE doctor=? AND status='requested' AND slot>? ORDER BY id""",
                         (user["id"], now())).fetchall()
    # A decline and a new booking can leave the count unchanged. Invalidate
    # the UI queue when its membership or a pending slot changes.
    revision = sha256()
    for item in pending:
        revision.update(f'{item["id"]}:{item["slot"]} '.encode())
    return {"pending": len(pending), "queue_revision": revision.hexdigest()}


@router.get("/appointments")
def list_appointments(db=Depends(transaction, scope="function"), user=Depends(member)):
    if user["role"] == "doctor" and not user["verified"]:
        raise HTTPException(403, "Doctor verification is pending.")
    result = appointments(db, user)
    audit(db, user["id"], "viewed", "appointments")
    if user["role"] == "doctor":
        for patient_id in {row["patient"] for row in result}:
            audit(db, user["id"], "viewed_appointments", "appointments", patient_id)
    return result


@router.post("/appointments", status_code=201)
def book(data: S.Appointment, db=Depends(transaction, scope="function"), user=Depends(patient)):
    if bool(data.doctor) == bool(data.external):
        raise HTTPException(422, "Select a verified doctor or enter an outside clinician.")
    clinician_record = booking_doctor(db, data.doctor) if data.doctor else None
    simulation = bool(clinician_record and clinician_record.get("simulation"))
    if simulation and (not data.simulation_acknowledged or data.reason):
        raise HTTPException(422, "Acknowledge the simulation and leave the reason empty. No clinic is contacted.")
    actual_doctor = None if simulation else data.doctor
    auto_demo = bool(clinician_record and demo_booking.mode_for(clinician_record["email"]) == "automatic")
    status = "approved" if simulation or auto_demo else "requested" if clinician_record else "scheduled"
    slot = timestamp(data.when)
    if not now() < slot <= now() + 366 * 86400:
        raise HTTPException(422, "Choose a time within the next year.")
    slot = slot // 60 * 60
    if slot <= now():
        raise HTTPException(422, "Choose a future appointment time.")
    require_published_slot(db, clinician_record, slot, now())
    # The write transaction serializes this interval check and insert.
    lower, upper = slot - VISIT_SECONDS, slot + VISIT_SECONDS
    if db.execute("""SELECT 1 FROM appointments
                     WHERE patient=? AND slot>? AND slot<?
                       AND status IN ('requested','approved','scheduled') LIMIT 1""",
                  (user["id"], lower, upper)).fetchone() or (actual_doctor and db.execute(
                      """SELECT 1 FROM appointments WHERE doctor=? AND slot>? AND slot<?
                         AND status IN ('requested','approved') LIMIT 1""",
                      (actual_doctor, lower, upper)).fetchone()):
        raise HTTPException(409, "That time overlaps another appointment.")
    ident = uid()
    details = {"external": data.external, "reason": data.reason, "reminder_ready_at": now()}
    if simulation:
        details["simulation_profile"] = data.doctor
    inserted = db.execute("""INSERT INTO appointments VALUES(?,?,?,?,?,?)
                             ON CONFLICT DO NOTHING""",
                          (ident, user["id"], actual_doctor, slot, status,
                           seal(details, f'appointment:{ident}:{user["id"]}')))
    if inserted.rowcount != 1:
        raise HTTPException(409, "That time is already booked.")
    audit(db, user["id"], "simulated_booking" if simulation else "booked", "appointments")
    if auto_demo:
        audit(db, clinician_record["id"], "demo_auto_approved", "appointments", user["id"])
    return {"id": ident, "status": status, "when": slot}


@router.patch("/appointments/{ident}")
def decide(ident: str, data: S.Decision, db=Depends(transaction, scope="function"), user=Depends(member)):
    role = user["role"]
    if role == "doctor" and not user["verified"]:
        raise HTTPException(403, "Doctor verification is pending.")
    row = visit(db, ident, user["id"], role)
    state = row["status"]
    allowed = ({"requested": {"cancelled"}, "approved": {"cancelled"}, "scheduled": {"cancelled", "completed"}}
               if role == "patient" else {"requested": {"approved", "declined"}, "approved": {"completed", "cancelled"}})
    if data.status not in allowed.get(state, set()):
        raise HTTPException(409, "This appointment cannot move to that status.")
    if data.status == "completed" and row["slot"] > now():
        raise HTTPException(409, "Complete the visit after its scheduled time.")
    if data.status == "approved" and row["slot"] <= now():
        raise HTTPException(409, "This appointment time has passed.")
    if data.status == "approved":
        context = f'appointment:{ident}:{row["patient"]}'
        details = {**reveal(row["payload"], context), "reminder_ready_at": now()}
        db.execute("UPDATE appointments SET status=?,payload=? WHERE id=?", (data.status, seal(details, context), ident))
    else:
        db.execute("UPDATE appointments SET status=? WHERE id=?", (data.status, ident))
    audit(db, user["id"], data.status, "appointments", row["patient"])
    return {"status": data.status}


@router.patch("/appointments/{ident}/time")
def reschedule(ident: str, data: S.AppointmentReschedule, db=Depends(transaction, scope="function"), user=Depends(patient)):
    row = visit(db, ident, user["id"], "patient")
    if row["status"] not in ("requested", "approved", "scheduled") or row["slot"] <= now():
        raise HTTPException(409, "This appointment cannot be rescheduled.")
    slot = timestamp(data.when) // 60 * 60
    if not now() < slot <= now() + 366 * 86400:
        raise HTTPException(422, "Choose a future time within the next year.")
    if slot == row["slot"]:
        return {"id": ident, "status": row["status"], "when": slot}
    context = f'appointment:{ident}:{row["patient"]}'
    details = reveal(row["payload"], context)
    profile = row["doctor"] or details.get("simulation_profile")
    if not profile and not details.get("external"):
        raise HTTPException(409, "The doctor is unavailable. Cancel this visit and choose another doctor.")
    clinician_record = booking_doctor(db, profile) if profile else None
    simulation = bool(clinician_record and clinician_record.get("simulation"))
    auto_demo = bool(clinician_record and demo_booking.mode_for(clinician_record["email"]) == "automatic")
    require_published_slot(db, clinician_record, slot, now())
    lower, upper = slot - VISIT_SECONDS, slot + VISIT_SECONDS
    if db.execute("""SELECT 1 FROM appointments WHERE id<>? AND patient=? AND slot>? AND slot<?
                     AND status IN ('requested','approved','scheduled') LIMIT 1""",
                  (ident, user["id"], lower, upper)).fetchone() or (row["doctor"] and db.execute(
                    """SELECT 1 FROM appointments WHERE id<>? AND doctor=? AND slot>? AND slot<?
                       AND status IN ('requested','approved') LIMIT 1""",
                    (ident, row["doctor"], lower, upper)).fetchone()):
        raise HTTPException(409, "That time overlaps another appointment.")
    status = "approved" if simulation or auto_demo else "requested" if clinician_record else "scheduled"
    details["reminder_ready_at"] = now()
    db.execute("UPDATE appointments SET slot=?,status=?,payload=? WHERE id=?", (slot, status, seal(details, context), ident))
    for prior in entries(db, user["id"], ["reminder_state"]):
        if prior.get("source") == f"visit.{ident}":
            db.execute("DELETE FROM entries WHERE id=? AND owner=?", (prior["id"], user["id"]))
    audit(db, user["id"], "rescheduled", "appointments", user["id"])
    if auto_demo:
        audit(db, clinician_record["id"], "demo_auto_approved", "appointments", user["id"])
    return {"id": ident, "status": status, "when": slot}


@router.post("/appointments/{ident}/prescriptions", status_code=201)
def prescribe(ident: str, data: S.Prescription, db=Depends(transaction, scope="function"), user=Depends(doctor)):
    row = visit(db, ident, user["id"], "doctor")
    if row["status"] not in ("approved", "completed") or data.document:
        raise HTTPException(409, "Issue prescriptions from approved or completed appointments.")
    result = put(db, row["patient"], "prescription",
                 {**data.model_dump(mode="json"), "author": user["name"], "clinician": user["id"], "appointment": ident})
    audit(db, user["id"], "issued", "prescriptions", row["patient"])
    return {"id": result}


@router.get("/doctor/prescriptions")
def issued(db=Depends(transaction, scope="function"), user=Depends(doctor)):
    group = db.execute("""SELECT DISTINCT a.patient,u.name FROM appointments a JOIN users u ON u.id=a.patient
                          WHERE a.doctor=?""", (user["id"],)).fetchall()
    result = []
    for row in group:
        # Only the prescriptions authored by this clinician leave this service.
        own = [item for item in entries(db, row["patient"], ["prescription"]) if item.get("clinician") == user["id"]]
        if own:
            result.extend({**item, "patient_name": row["name"]} for item in own)
            audit(db, user["id"], "viewed_issued", "prescriptions", row["patient"])
    return sorted(result, key=lambda x: x["created"], reverse=True)


@router.get("/grants")
def grants(db=Depends(transaction, scope="function"), user=Depends(patient)):
    audit(db, user["id"], "viewed", "sharing")
    return [dict(row) for row in db.execute("""SELECT g.id,g.category,g.expires,g.revoked,u.name
                 FROM grants g JOIN users u ON g.doctor=u.id WHERE g.patient=? ORDER BY g.expires DESC, g.id DESC""", (user["id"],))]


def sharing_allowed(db, patient_id):
    pref = next(iter(entries(db, patient_id, ["consent_prefs"])), None)
    return True if pref is None else bool(pref.get("allow_doctor_sharing", True))


@router.post("/grants", status_code=201)
def grant(data: S.Consent, db=Depends(transaction, scope="function"), user=Depends(patient)):
    clinician_record = verified_doctor(db, data.doctor)
    if demo_booking.mode_for(clinician_record["email"]) == "automatic":
        raise HTTPException(422, "This demo doctor is for test bookings only; use Doctor demo to test record sharing.")
    ident = user["id"]
    if not sharing_allowed(db, ident):
        raise HTTPException(403, "Doctor sharing is disabled in your privacy settings.")
    for category in set(data.categories):
        db.execute("UPDATE grants SET revoked=1 WHERE patient=? AND doctor=? AND category=? AND revoked=0",
                   (ident, data.doctor, category))
        db.execute("INSERT INTO grants VALUES(?,?,?,?,?,0)", (uid(), ident, data.doctor, category, now() + data.days * 86400))
        audit(db, ident, "shared", category)
    return {"ok": True}


@router.delete("/grants/{ident}")
def revoke(ident: str, db=Depends(transaction, scope="function"), user=Depends(patient)):
    changed = db.execute("UPDATE grants SET revoked=1 WHERE id=? AND patient=? AND revoked=0", (ident, user["id"]))
    if changed.rowcount != 1:
        raise HTTPException(404, "Consent unavailable.")
    audit(db, user["id"], "revoked", "sharing")
    return {"ok": True}


@router.get("/access")
def access(db=Depends(transaction, scope="function"), user=Depends(patient)):
    rows = db.execute("""SELECT a.time,a.category,a.action,u.name FROM audit a LEFT JOIN users u ON u.id=a.actor
                         WHERE a.subject=? AND a.actor IS NOT NULL AND a.actor<>?
                         ORDER BY a.id DESC LIMIT 300""", (user["id"], user["id"])).fetchall()
    return [dict(row) for row in rows]


def active(db, ident, patient_id=None):
    rows = db.execute("""SELECT g.*,u.name FROM grants g JOIN users u ON g.patient=u.id
                         WHERE g.doctor=? AND g.revoked=0 AND g.expires>? AND (CAST(? AS TEXT) IS NULL OR g.patient=?)
                         ORDER BY u.name,g.category""", (ident, now(), patient_id, patient_id)).fetchall()
    return [row for row in rows if sharing_allowed(db, row["patient"])]


@router.get("/doctor/profile")
def professional_profile(db=Depends(transaction, scope="function"), user=Depends(clinician)):
    audit(db, user["id"], "viewed", "professional_profile")
    return {"registration": reveal(user["registration"], f'registration:{user["id"]}') if user["registration"] else None}


@router.get("/doctor/patients")
def shared_patients(db=Depends(transaction, scope="function"), user=Depends(doctor)):
    result = {}
    for row in active(db, user["id"]):
        item = result.setdefault(row["patient"], {"id": row["patient"], "name": row["name"], "categories": []})
        item["categories"].append(row["category"])
    for ident in result:
        audit(db, user["id"], "viewed_share_index", "sharing", ident)
    return list(result.values())


@router.get("/doctor/patients/{ident}")
def shared_records(ident: str, db=Depends(transaction, scope="function"), user=Depends(doctor)):
    rows = active(db, user["id"], ident)
    if not rows:
        raise HTTPException(404, "Patient sharing unavailable.")
    result = {}
    for row in rows:
        category = row["category"]
        result[category] = entries(db, ident, CATEGORY[category])
        audit(db, user["id"], "viewed_shared", category, ident)
    result["notes"] = [item for item in entries(db, ident, ["note"])
                       if item.get("clinician") == user["id"] and item["category"] in result]
    return result


@router.post("/doctor/patients/{ident}/notes", status_code=201)
def add_note(ident: str, data: S.ClinicalNote, db=Depends(transaction, scope="function"), user=Depends(doctor)):
    if not any(row["category"] == data.category for row in active(db, user["id"], ident)):
        raise HTTPException(404, "Shared record unavailable.")
    row = db.execute("SELECT kind FROM entries WHERE id=? AND owner=?", (data.record, ident)).fetchone()
    if not row or row["kind"] not in CATEGORY[data.category]:
        raise HTTPException(404, "Shared record unavailable.")
    note = put(db, ident, "note", {**data.model_dump(), "author": user["name"], "clinician": user["id"]})
    audit(db, user["id"], "added_note", data.category, ident)
    return {"id": note}

class AdminAccess(S.Input):
    active: bool = Field(strict=True)


class AdminLimits(S.Input):
    nexa_limit: int | None = Field(ge=1, le=20, strict=True)


class AdminDelete(S.Input):
    confirmation: str = Field(max_length=40)


def admin_target(db, actor, ident):
    if actor == ident:
        raise HTTPException(409, "You cannot use this operation on your own account.")
    row = db.execute("SELECT id,role,email,totp FROM users WHERE id=?", (ident,)).fetchone()
    if not row:
        raise HTTPException(404, "Account unavailable.")
    return row


def preserve_admin(db, ident):
    other = db.execute("SELECT id FROM users WHERE role='admin' AND id<>? AND totp IS NOT NULL", (ident,))
    if not any(account_active(db, row["id"]) for row in other):
        raise HTTPException(409, "Keep at least one other active administrator with MFA.")


def admin_revoke(db, ident):
    return db.execute("UPDATE sessions SET revoked=1 WHERE user_id=? AND revoked=0", (ident,)).rowcount


@admin_router.patch("/admin/users/{ident}/access")
def change_access(ident: str, data: AdminAccess, db=Depends(transaction, scope="function"), user=Depends(staff)):
    target = admin_target(db, user["id"], ident)
    if target["role"] == "admin" and not data.active:
        preserve_admin(db, ident)
    set_operator_policy(db, ident, deactivated=not data.active)
    if not data.active:
        admin_revoke(db, ident)
        for table in ("resets", "password_reset_otps", "email_verifications"):
            db.execute(f"DELETE FROM {table} WHERE user_id=?", (ident,))
    audit(db, user["id"], "account_reenabled" if data.active else "account_deactivated", "account", ident)
    return {"ok": True}


@admin_router.post("/admin/users/{ident}/revoke-sessions")
def revoke_sessions(ident: str, db=Depends(transaction, scope="function"), user=Depends(staff)):
    admin_target(db, user["id"], ident)
    revoked = admin_revoke(db, ident)
    audit(db, user["id"], "revoked_sessions", "account", ident)
    return {"ok": True, "revoked": revoked}


@admin_router.patch("/admin/users/{ident}/limits")
def change_limits(ident: str, data: AdminLimits, db=Depends(transaction, scope="function"), user=Depends(staff)):
    target = admin_target(db, user["id"], ident)
    if target["role"] != "patient":
        raise HTTPException(409, "Set Nexa limits on patient accounts only.")
    set_operator_policy(db, ident, nexa_limit=data.nexa_limit)
    audit(db, user["id"], "updated_nexa_limit", "account", ident)
    return {"ok": True}


def protected_local_account(email):
    seeded = {demo_booking.MANUAL_DOCTOR, "patient@wellnexa.example", "admin@wellnexa.example",
              os.getenv("WELLNEXA_ADMIN_EMAIL", "").strip().lower()}
    return email in seeded or email in demo_booking.AUTO_DOCTORS or email in demo_booking.EXTRA_MANUAL


@admin_router.delete("/admin/users/{ident}")
def delete_local_account(ident: str, data: AdminDelete, db=Depends(transaction, scope="function"), user=Depends(staff)):
    account = admin_target(db, user["id"], ident)
    if data.confirmation != "DELETE ACCOUNT" or account_active(db, ident):
        raise HTTPException(409, "Deactivate the account first, then type DELETE ACCOUNT to confirm.")
    if account["role"] == "admin":
        preserve_admin(db, ident)
    if (account["email"] in {demo_booking.MANUAL_DOCTOR, "patient@wellnexa.example", "admin@wellnexa.example"}
            or account["email"] in demo_booking.AUTO_DOCTORS or account["email"] in demo_booking.EXTRA_MANUAL):
        raise HTTPException(409, "Built-in demo accounts cannot be permanently deleted.")
    if db.execute("""SELECT 1 FROM documents d JOIN entries e ON e.id=d.id
                     WHERE e.owner=? AND d.storage_path IS NOT NULL""", (ident,)).fetchone():
        raise HTTPException(409, "Accounts with external files cannot be deleted using local tools.")
    if account["role"] == "doctor" and db.execute(
            "SELECT 1 FROM appointments WHERE doctor=? UNION ALL SELECT 1 FROM grants WHERE doctor=?", (ident, ident)
    ).fetchone():
        raise HTTPException(409, "Keep this clinician deactivated so existing care history is preserved.")
    audit(db, user["id"], "deleted_local_account", "account", ident)
    db.execute("DELETE FROM users WHERE id=?", (ident,))
    return {"ok": True}


@admin_router.get("/admin/operations")
def operations(db=Depends(transaction, scope="function"), user=Depends(staff)):
    audit(db, user["id"], "viewed", "operations")
    documents = dict(db.execute("""SELECT COUNT(*) AS total,
        COUNT(CASE WHEN state='queued' THEN 1 END) AS queued,
        COUNT(CASE WHEN state='running' THEN 1 END) AS running,
        COUNT(CASE WHEN state='done' THEN 1 END) AS finished FROM documents""").fetchone())
    activity = dict(db.execute("""SELECT
        COUNT(CASE WHEN category='document' AND action='uploaded' THEN 1 END) AS uploads,
        COUNT(CASE WHEN category='document' AND action='confirmed_document' THEN 1 END) AS confirmations,
        COUNT(CASE WHEN category='document' AND action='retried' THEN 1 END) AS retries,
        COUNT(CASE WHEN category='account' AND action='sign_in_failed' THEN 1 END) AS failed_sign_ins,
        COUNT(CASE WHEN category='account' AND action='refresh_reuse' THEN 1 END) AS refresh_reuse,
        COUNT(CASE WHEN category='chat' AND action='created' THEN 1 END) AS nexa_questions
        FROM audit WHERE time>=?""", (now()-7*86400,)).fetchone())
    return {"documents": documents, "activity": activity, "window_days": 7}


@admin_router.get("/admin/account-activity")
def account_activity(db=Depends(transaction, scope="function"), user=Depends(staff)):
    since = now() - 7 * 86400
    counts = db.execute("""SELECT
        COUNT(CASE WHEN action='created' THEN 1 END) AS registrations,
        COUNT(CASE WHEN action='signed_in' THEN 1 END) AS sign_ins,
        COUNT(DISTINCT CASE WHEN action='signed_in' THEN actor END) AS signed_in_users
        FROM audit WHERE category='account' AND time>=?""", (since,)).fetchone()
    accounts = [row["id"] for row in db.execute("SELECT id FROM users")]
    active_count = sum(account_active(db, ident) for ident in accounts)
    return {"current_accounts": len(accounts), "active_accounts": active_count,
            "inactive_accounts": len(accounts)-active_count, "window_days": 7, **dict(counts)}


@admin_router.get("/admin/users")
def users(db=Depends(transaction, scope="function"), user=Depends(staff)):
    audit(db, user["id"], "viewed", "users")
    since = now() - 7 * 86400
    usage = {row["actor"]: {"sign_ins": row["sign_ins"], "nexa_questions": row["nexa_questions"],
                            "last_active": row["last_active"]}
             for row in db.execute("""SELECT actor, MAX(time) AS last_active,
               COUNT(CASE WHEN time>=? AND category='account' AND action='signed_in' THEN 1 END) AS sign_ins,
               COUNT(CASE WHEN time>=? AND category='chat' AND action='created' THEN 1 END) AS nexa_questions
               FROM audit WHERE actor IS NOT NULL AND ((category='account' AND action='signed_in')
               OR (category='chat' AND action='created')) GROUP BY actor""", (since, since))}
    result = []
    for row in db.execute("SELECT id,name,email,role,registration,verified FROM users ORDER BY role,name"):
        policy = operator_policy(db, row["id"])
        result.append({**dict(row), "active": not policy.get("deactivated", False),
                       "nexa_limit": policy.get("nexa_limit"), "protected": protected_local_account(row["email"]),
                       "usage": usage.get(row["id"], {"sign_ins": 0, "nexa_questions": 0, "last_active": None}),
                       "registration": reveal(row["registration"], f'registration:{row["id"]}') if row["registration"] else None})
    return result


@admin_router.post("/admin/users/{ident}/approve")
def approve(ident: str, db=Depends(transaction, scope="function"), user=Depends(staff)):
    if not account_active(db, ident):
        raise HTTPException(409, "Reactivate the account before reviewing it.")
    changed = db.execute("UPDATE users SET verified=1 WHERE id=? AND role='doctor' AND verified=0 AND totp IS NOT NULL", (ident,))
    if changed.rowcount != 1:
        raise HTTPException(409, "A pending doctor with an enabled authenticator is required.")
    audit(db, user["id"], "verified", "doctor", ident)
    return {"ok": True}


@admin_router.patch("/admin/users/{ident}/role")
def change_role(ident: str, data: S.Role, db=Depends(transaction, scope="function"), user=Depends(staff)):
    account = db.execute("SELECT role,totp FROM users WHERE id=?", (ident,)).fetchone()
    if not account or ident == user["id"] or account["role"] == "doctor":
        raise HTTPException(404, "Eligible account unavailable.")
    if account["role"] == "admin" and data.role != "admin":
        preserve_admin(db, ident)
    if data.role == "admin" and not account["totp"]:
        raise HTTPException(409, "The account needs an enabled authenticator.")
    if data.role == "admin" and db.execute("SELECT 1 FROM entries WHERE owner=? AND kind<>? UNION ALL SELECT 1 FROM appointments WHERE patient=? UNION ALL SELECT 1 FROM grants WHERE patient=?", (ident, OPERATOR_POLICY, ident, ident)).fetchone():
        raise HTTPException(409, "Use a separate staff account without patient records.")
    db.execute("UPDATE users SET role=? WHERE id=?", (data.role, ident))
    db.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (ident,))
    audit(db, user["id"], "changed_role", "account", ident)
    return {"ok": True}


@admin_router.get("/admin/audit")
def audit_log(db=Depends(transaction, scope="function"), user=Depends(staff)):
    audit(db, user["id"], "viewed", "audit")
    return [dict(row) for row in db.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 500")]


@admin_router.get("/admin/knowledge")
def knowledge(db=Depends(transaction, scope="function"), user=Depends(staff)):
    audit(db, user["id"], "viewed", "knowledge")
    return [dict(row) for row in db.execute("SELECT * FROM knowledge ORDER BY title")]


@admin_router.post("/admin/knowledge", status_code=201)
def add_knowledge(data: S.Knowledge, db=Depends(transaction, scope="function"), user=Depends(staff)):
    if data.url.scheme != "https":
        raise HTTPException(422, "Use an HTTPS source.")
    ident = uid()
    db.execute("INSERT INTO knowledge VALUES(?,?,?,?,?,?,?)",
               (ident, data.title, data.publisher, str(data.url), data.license, data.summary, user["name"]))
    audit(db, user["id"], "added", "knowledge")
    return {"id": ident}


@admin_router.delete("/admin/knowledge/{ident}")
def remove_knowledge(ident: str, db=Depends(transaction, scope="function"), user=Depends(staff)):
    if not db.execute("DELETE FROM knowledge WHERE id=?", (ident,)).rowcount:
        raise HTTPException(404, "Source unavailable.")
    audit(db, user["id"], "removed", "knowledge")
    return {"ok": True}
