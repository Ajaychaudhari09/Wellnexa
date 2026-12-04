"""Loopback deployment's administrator API; never mounted by the hosted API."""
import csv
import io
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from . import ml
from .auth import STAFF_LOCK, staff_identity, transaction
from .schemas import Input
from .store import USE_POSTGRES, audit, now

router = APIRouter(prefix="/api/admin", tags=["Local administrator"])
Role = Literal["patient", "doctor", "admin"]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100_000)]
AUDIT_FIELDS = ("id", "time", "actor", "subject", "action", "category")


class DoctorApproval(Input):
    reason: Literal["synthetic_demo_review", "registry_and_identity_reviewed"] = "synthetic_demo_review"


class DoctorRevocation(Input):
    reason: Literal["review_required", "credential_mismatch", "institutional_confirmation_withdrawn"]


class AccountControl(Input):
    locked: bool | None = None
    reset_failed_logins: bool = False


def paginated(db, sql, values, limit, offset, serialize=dict):
    rows = db.execute(sql + " LIMIT ? OFFSET ?", (*values, limit + 1, offset)).fetchall()
    return {"items": [serialize(item) for item in rows[:limit]], "limit": limit,
            "offset": offset, "has_more": len(rows) > limit}


@router.get("/overview")
def overview(db=Depends(transaction, scope="function"), staff=Depends(staff_identity)):
    counts = dict.fromkeys(("patient", "doctor", "admin"), 0)
    for row in db.execute("SELECT role, count(*) AS total FROM users GROUP BY role"):
        if row["role"] in counts:
            counts[row["role"]] = row["total"]
    doctors = db.execute("""SELECT count(CASE WHEN verified=1 THEN 1 END) AS verified,
                            count(CASE WHEN verified=0 THEN 1 END) AS pending
                            FROM users WHERE role='doctor'""").fetchone()
    sessions = db.execute("SELECT count(*) FROM sessions WHERE revoked=0 AND expires>?", (now(),)).fetchone()[0]
    events = db.execute("SELECT count(*) FROM audit").fetchone()[0]
    sources = db.execute("SELECT count(DISTINCT url) FROM knowledge").fetchone()[0]
    audit(db, staff["id"], "viewed_overview", "staff")
    return {"users_by_role": counts, "active_sessions": sessions, "verified_doctors": doctors["verified"],
            "pending_doctors": doctors["pending"], "audit_events": events, "rag_source_count": sources,
            "ml_status": "available" if ml.INTENT_CLASSIFIER.metrics else "unavailable"}


def user_row(row):
    return {**dict(row), **{k: bool(row[k]) for k in ("verified", "mfa", "email_verified", "locked")}}


@router.get("/users/query")
def query_users(limit: Limit = 25, offset: Offset = 0, role: Role | None = None,
                q: Annotated[str | None, Query(max_length=120)] = None,
                verified: bool | None = None, locked: bool | None = None,
                db=Depends(transaction, scope="function"), staff=Depends(staff_identity)):
    filters, values = [], []
    timestamp = now()
    if role is not None:
        filters.append("u.role=?")
        values.append(role)
    if q and q.strip():
        # Literal substring search (no wildcard expansion from user input).
        escaped = q.strip().lower().replace("!", "!!").replace("%", "!%").replace("_", "!_")
        filters.append("(lower(u.email) LIKE ? ESCAPE '!' OR lower(u.name) LIKE ? ESCAPE '!')")
        values.extend([f"%{escaped}%"] * 2)
    if verified is not None:
        filters.append("u.email_verified=?")
        values.append(int(verified))
    if locked is not None:
        filters.append("u.locked>?" if locked else "u.locked<=?")
        values.append(timestamp)
    where = " WHERE " + " AND ".join(filters) if filters else ""
    sql = """SELECT u.id,u.name,u.email,u.role,u.verified,u.email_verified,
                    CASE WHEN u.totp IS NULL THEN 0 ELSE 1 END AS mfa,
                    CASE WHEN u.locked>? THEN 1 ELSE 0 END AS locked,
                    (SELECT MIN(a.time) FROM audit a WHERE a.subject=u.id
                     AND a.action='created' AND a.category='account') AS created_at
             FROM users u""" + where + " ORDER BY u.role,lower(u.name),u.id"
    result = paginated(db, sql, [timestamp, *values], limit, offset, user_row)
    audit(db, staff["id"], "searched_users", "staff")
    return result


def manageable(db, ident, staff):
    lock = " FOR UPDATE" if USE_POSTGRES else ""
    target = db.execute("SELECT id,role FROM users WHERE id=?" + lock, (ident,)).fetchone()
    if not target:
        raise HTTPException(404, "Account unavailable.")
    if ident == staff["id"] or target["role"] == "admin":
        raise HTTPException(403, "Staff accounts cannot be modified through this control.")
    return target


def revoke_account_sessions(db, ident):
    return db.execute("UPDATE sessions SET revoked=1 WHERE user_id=? AND revoked=0", (ident,)).rowcount


@router.patch("/users/{ident}")
def update_user(ident: str, data: AccountControl, db=Depends(transaction, scope="function"),
                staff=Depends(staff_identity)):
    if data.locked is None and not data.reset_failed_logins:
        raise HTTPException(422, "Choose an account control.")
    manageable(db, ident, staff)
    if data.locked is not None:
        db.execute("UPDATE users SET locked=?,failures=0 WHERE id=?", (STAFF_LOCK if data.locked else 0, ident))
        if data.locked:
            revoke_account_sessions(db, ident)
        audit(db, staff["id"], "locked_account" if data.locked else "unlocked_account", "staff", ident)
    if data.reset_failed_logins:
        db.execute("UPDATE users SET failures=0,locked=CASE WHEN locked=? THEN locked ELSE 0 END WHERE id=?",
                   (STAFF_LOCK, ident))
        audit(db, staff["id"], "reset_failed_logins", "staff", ident)
    return {"ok": True}


@router.get("/sessions")
def sessions(limit: Limit = 25, offset: Offset = 0, db=Depends(transaction, scope="function"),
             staff=Depends(staff_identity)):
    result = paginated(db, """SELECT s.id,s.user_id,u.email,u.role,s.expires,s.revoked FROM sessions s
                              JOIN users u ON u.id=s.user_id ORDER BY s.expires DESC,s.id""", [],
                       limit, offset, lambda row: {**dict(row), "revoked": bool(row["revoked"])})
    audit(db, staff["id"], "listed_sessions", "staff")
    return result


@router.post("/sessions/{ident}/revoke")
def revoke_session(ident: str, db=Depends(transaction, scope="function"), staff=Depends(staff_identity)):
    session = db.execute("SELECT user_id FROM sessions WHERE id=?", (ident,)).fetchone()
    if not session:
        raise HTTPException(404, "Session unavailable.")
    manageable(db, session["user_id"], staff)
    changed = db.execute("UPDATE sessions SET revoked=1 WHERE id=? AND revoked=0", (ident,)).rowcount
    audit(db, staff["id"], "revoked_session", "staff", session["user_id"])
    return {"revoked": changed}


@router.post("/users/{ident}/revoke-all-sessions")
def revoke_all_sessions(ident: str, db=Depends(transaction, scope="function"), staff=Depends(staff_identity)):
    manageable(db, ident, staff)
    changed = revoke_account_sessions(db, ident)
    audit(db, staff["id"], "revoked_all_sessions", "staff", ident)
    return {"revoked": changed}


@router.post("/users/{ident}/revoke-doctor-verification")
def revoke_doctor(ident: str, data: DoctorRevocation, db=Depends(transaction, scope="function"), staff=Depends(staff_identity)):
    target = manageable(db, ident, staff)
    if target["role"] != "doctor" or not db.execute(
        "UPDATE users SET verified=0 WHERE id=? AND verified=1", (ident,)
    ).rowcount:
        raise HTTPException(409, "A verified clinician is required.")
    db.execute("UPDATE grants SET revoked=1 WHERE doctor=? AND revoked=0", (ident,))
    revoke_account_sessions(db, ident)
    audit(db, staff["id"], "revoked_doctor_verification", "staff", ident)
    audit(db, staff["id"], data.reason, "doctor_review_reason", ident)
    return {"ok": True}


class AuditFilters:
    def __init__(self, action: Annotated[str | None, Query(max_length=60)] = None,
                 category: Annotated[str | None, Query(max_length=60)] = None,
                 subject: Annotated[str | None, Query(max_length=64)] = None,
                 from_ts: Annotated[int | None, Query(ge=0, le=2**63 - 1)] = None,
                 to_ts: Annotated[int | None, Query(ge=0, le=2**63 - 1)] = None):
        if from_ts is not None and to_ts is not None and from_ts > to_ts:
            raise HTTPException(422, "The start time must be before the end time.")
        fields = (("action=?", action), ("category=?", category), ("subject=?", subject),
                  ("time>=?", from_ts), ("time<=?", to_ts))
        clauses = [key for key, value in fields if value is not None]
        self.values = [value for _, value in fields if value is not None]
        self.sql = "SELECT " + ",".join(AUDIT_FIELDS) + " FROM audit"
        if clauses:
            self.sql += " WHERE " + " AND ".join(clauses)
        self.sql += " ORDER BY id DESC"


@router.get("/audit/query")
def query_audit(limit: Limit = 25, offset: Offset = 0, filters: AuditFilters = Depends(),
                db=Depends(transaction, scope="function"), staff=Depends(staff_identity)):
    result = paginated(db, filters.sql, filters.values, limit, offset)
    audit(db, staff["id"], "searched_audit", "staff")
    return result


def spreadsheet_cell(value):
    if isinstance(value, str) and value.lstrip(" \t\n\r\v\f\ufeff").startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@router.get("/audit/export")
def export_audit(format: Literal["csv", "json"] = "json", filters: AuditFilters = Depends(), offset: Offset = 0,
                 db=Depends(transaction, scope="function"), staff=Depends(staff_identity)):
    export_limit = 1000
    result = paginated(db, filters.sql, filters.values, export_limit, offset)
    audit(db, staff["id"], "exported_audit", "staff")
    media_type = "application/json"
    if format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(AUDIT_FIELDS)
        for row in result["items"]:
            writer.writerow(spreadsheet_cell(row[key]) for key in AUDIT_FIELDS)
        body, media_type = output.getvalue(), "text/csv"
    else:
        body = json.dumps(result)
    return Response(body, media_type=media_type, headers={"Cache-Control": "no-store",
                    "Content-Disposition": f'attachment; filename="wellnexa-audit.{format}"',
                    "X-WellNexa-More-Rows": str(result["has_more"]).lower()})
