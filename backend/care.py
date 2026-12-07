from datetime import datetime
from hashlib import sha256

from fastapi import APIRouter, Depends, HTTPException

from . import demo_booking, schemas as S
from .auth import authorization, transaction
from .store import audit, entries, now, put, reveal, seal, uid

router = APIRouter(prefix="/api", tags=["Care"])
admin_router = APIRouter(prefix="/api", tags=["Local administrator"])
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
    if not row or not demo_booking.fixture_allowed(row["email"]):
        raise HTTPException(404, "Verified doctor unavailable.")
    return row


def timestamp(value: datetime):
    if value.utcoffset() is None:
        raise HTTPException(422, "Supply a date and time with a timezone.")
    return int(value.timestamp())


def appt(row):
    demo_mode = demo_booking.mode_for(row["doctor_email"])
    return {"id": row["id"], "doctor": row["doctor"], "patient": row["patient"], "when": row["slot"],
            "status": row["status"], "doctor_name": row["doctor_name"], "patient_name": row["patient_name"],
            **reveal(row["payload"], f'appointment:{row["id"]}:{row["patient"]}'),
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


@router.get("/doctors")
def doctors(db=Depends(transaction, scope="function"), user=Depends(patient)):
    result = []
    for row in db.execute("SELECT id,name,email FROM users WHERE role='doctor' AND verified=1 AND totp IS NOT NULL ORDER BY name"):
        if not demo_booking.fixture_allowed(row["email"]):
            continue
        mode = demo_booking.mode_for(row["email"])
        result.append({"id": row["id"], "name": row["name"], **({"demo_booking": mode} if mode else {})})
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
    clinician_record = verified_doctor(db, data.doctor) if data.doctor else None
    auto_demo = bool(clinician_record and demo_booking.mode_for(clinician_record["email"]) == "automatic")
    status = "approved" if auto_demo else "requested" if clinician_record else "scheduled"
    slot = timestamp(data.when)
    if not now() < slot <= now() + 366 * 86400:
        raise HTTPException(422, "Choose a time within the next year.")
    slot = slot // 60 * 60
    if slot <= now():
        raise HTTPException(422, "Choose a future appointment time.")
    # The write transaction serializes this interval check and insert.
    lower, upper = slot - VISIT_SECONDS, slot + VISIT_SECONDS
    if db.execute("""SELECT 1 FROM appointments
                     WHERE patient=? AND slot>? AND slot<?
                       AND status IN ('requested','approved','scheduled') LIMIT 1""",
                  (user["id"], lower, upper)).fetchone() or (data.doctor and db.execute(
                      """SELECT 1 FROM appointments WHERE doctor=? AND slot>? AND slot<?
                         AND status IN ('requested','approved') LIMIT 1""",
                      (data.doctor, lower, upper)).fetchone()):
        raise HTTPException(409, "That time overlaps another appointment.")
    ident = uid()
    inserted = db.execute("""INSERT INTO appointments VALUES(?,?,?,?,?,?)
                             ON CONFLICT DO NOTHING""",
                          (ident, user["id"], data.doctor, slot, status,
                           seal({"external": data.external, "reason": data.reason, "reminder_ready_at": now()}, f'appointment:{ident}:{user["id"]}')))
    if inserted.rowcount != 1:
        raise HTTPException(409, "That time is already booked.")
    audit(db, user["id"], "booked", "appointments")
    if auto_demo:
        audit(db, clinician_record["id"], "demo_auto_approved", "appointments", user["id"])
    return {"id": ident}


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
    clinician_record = verified_doctor(db, row["doctor"]) if row["doctor"] else None
    auto_demo = bool(clinician_record and demo_booking.mode_for(clinician_record["email"]) == "automatic")
    lower, upper = slot - VISIT_SECONDS, slot + VISIT_SECONDS
    if db.execute("""SELECT 1 FROM appointments WHERE id<>? AND patient=? AND slot>? AND slot<?
                     AND status IN ('requested','approved','scheduled') LIMIT 1""",
                  (ident, user["id"], lower, upper)).fetchone() or (row["doctor"] and db.execute(
                    """SELECT 1 FROM appointments WHERE id<>? AND doctor=? AND slot>? AND slot<?
                       AND status IN ('requested','approved') LIMIT 1""",
                    (ident, row["doctor"], lower, upper)).fetchone()):
        raise HTTPException(409, "That time overlaps another appointment.")
    status = "approved" if auto_demo else "requested" if clinician_record else "scheduled"
    context = f'appointment:{ident}:{row["patient"]}'
    details = {**reveal(row["payload"], context), "reminder_ready_at": now()}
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

@admin_router.get("/admin/account-activity")
def account_activity(db=Depends(transaction, scope="function"), user=Depends(staff)):
    since = now() - 7 * 86400
    counts = db.execute("""SELECT
        COUNT(CASE WHEN action='created' THEN 1 END) AS registrations,
        COUNT(CASE WHEN action='signed_in' THEN 1 END) AS sign_ins,
        COUNT(DISTINCT CASE WHEN action='signed_in' THEN actor END) AS signed_in_users
        FROM audit WHERE category='account' AND time>=?""", (since,)).fetchone()
    accounts = db.execute("SELECT count(*) FROM users").fetchone()[0]
    return {"current_accounts": accounts, "window_days": 7, **dict(counts)}


@admin_router.get("/admin/users")
def users(db=Depends(transaction, scope="function"), user=Depends(staff)):
    audit(db, user["id"], "viewed", "users")
    return [{**dict(row), "registration": reveal(row["registration"], f'registration:{row["id"]}') if row["registration"] else None}
            for row in db.execute("SELECT id,name,email,role,registration,verified FROM users ORDER BY role,name")]


@admin_router.post("/admin/users/{ident}/approve")
def approve(ident: str, db=Depends(transaction, scope="function"), user=Depends(staff)):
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
    if data.role == "admin" and not account["totp"]:
        raise HTTPException(409, "The account needs an enabled authenticator.")
    if data.role == "admin" and db.execute("SELECT 1 FROM entries WHERE owner=? UNION ALL SELECT 1 FROM appointments WHERE patient=? UNION ALL SELECT 1 FROM grants WHERE patient=?", (ident, ident, ident)).fetchone():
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
