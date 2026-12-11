import hashlib
import hmac
import os
import re
import secrets
from functools import lru_cache
from typing import Annotated
from unicodedata import category
from urllib.parse import urlsplit

import jwt
import pyotp
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import StringConstraints
from fastapi.responses import JSONResponse

from . import email_service, schemas as S
from .store import ENVIRONMENT, HOSTED_DEMO, PRODUCTION, SIGNING_KEY, USE_POSTGRES, account_active, audit, connect, local_admin_request, now, reveal, seal, set_nexa_provider_choice, uid

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, type=Type.ID)
ISSUER = "wellnexa"
AUDIENCE = "wellnexa-portal"
ACCESS = 900
REFRESH = 604800
CLASSROOM_EMAIL = re.compile(r"(?P<alias>[a-z][a-z0-9-]{2,23})@example[.]invalid")


def admin_allowed_here(request):
    return not PRODUCTION and local_admin_request(request)


@lru_cache(maxsize=1)
def dummy_hash():
    return ph.hash(secrets.token_urlsafe(32))


def verify(password, hashed):
    try:
        return ph.verify(hashed, password)
    except VerificationError:
        return False


def validate_password(password):
    if password.casefold() in {"password123", "password1234", "1234567890", "qwerty12345", "letmein123", "welcome123",
                                "admin12345", "12345678910", "iloveyou123", "password2026"} or len(set(password)) < 5:
        raise HTTPException(422, "Choose a less common password.")


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def attempt(db, key, cap, window):
    timestamp = now()
    row = db.execute("""
        INSERT INTO limits(key,expires,count) VALUES(?,?,1)
        ON CONFLICT(key) DO UPDATE SET
            expires=CASE WHEN limits.expires<=? THEN excluded.expires ELSE limits.expires END,
            count=CASE WHEN limits.expires<=? THEN 1 ELSE limits.count+1 END
        WHERE limits.expires<=? OR limits.count<?
        RETURNING count
        """, (key, timestamp + window, timestamp, timestamp, timestamp, cap)).fetchone()
    return row is not None


def rate(request, channel, maximum, window):
    with connect() as db:
        allowed = attempt(db, digest(f"{channel}:{request.client.host}"), maximum, window)
    if not allowed:
        raise HTTPException(429, "Too many requests. Try again later.")


def create_user(db, *, name, email, password, role, registration=None, verified=False):
    ident = uid()
    row = db.execute("""INSERT INTO users(id,email,name,role,password,registration,verified)
                         VALUES (?,?,?,?,?,?,?) ON CONFLICT(email) DO NOTHING RETURNING id""",
                     (ident, email, name, role, ph.hash(password),
                      seal(registration, f"registration:{ident}") if registration else None,
                      int(bool(verified)))).fetchone()
    if not row:
        raise HTTPException(409, "Unable to register with these details.")
    return row["id"]


class VerifyEmailConfirm(S.Input):
    token: Annotated[str, StringConstraints(strip_whitespace=True, min_length=40, max_length=100,
                                            pattern=r"^[A-Za-z0-9_-]+$")]


def public(user):
    return {"id": user["id"], "name": user["name"], "email": user["email"], "role": user["role"],
            "verified": bool(user["verified"]),
            "email_verified": bool(user["email_verified"]) if "email_verified" in user.keys() else False,
            "mfa": bool(user["totp"]),
            "needs_mfa": user["role"] in ("doctor", "admin") and not user["totp"]}


def authenticate(request, db, *, hold_for_audit=False):
    auth_header = request.headers.get("authorization", "")
    token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else request.cookies.get("wn_access")
    try:
        claims = jwt.decode(token, SIGNING_KEY, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER,
                            options={"require": ["sub", "sid", "exp", "iat"]})
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Sign in to continue.") from None
    if claims.get("purpose"):
        raise HTTPException(401, "Sign in to continue.")
    row_lock = " FOR KEY SHARE OF u FOR SHARE OF s" if USE_POSTGRES and hold_for_audit else ""
    user = db.execute("""SELECT u.*,s.id AS session FROM users u JOIN sessions s ON s.user_id=u.id
                        WHERE u.id=? AND s.id=? AND s.revoked=0 AND s.expires>?""" + row_lock,
                      (claims["sub"], claims["sid"], now())).fetchone()
    if (not user or not account_active(db, user["id"], user_row=user)
            or (user["role"] == "admin" and not admin_allowed_here(request))):
        raise HTTPException(401, "Sign in to continue.")
    return user


def transaction(request: Request):
    with connect() as db:
        yield db


def identity(request: Request, db=Depends(transaction, scope="function")):
    return authenticate(request, db)


def audit_transaction(request: Request):
    # Only for endpoints that read records and append an audit event.
    # Domain mutations continue to use the serialized transaction dependency.
    with connect(audit_only=True) as db:
        yield db


def audit_identity(request: Request, db=Depends(audit_transaction, scope="function")):
    # Keep this account and session stable until the audit insert commits.
    # In particular, deletion must not anonymize the audit before this event.
    return authenticate(request, db, hold_for_audit=True)


def email_verification_required():
    return PRODUCTION or (os.getenv("WELLNEXA_DEMO") != "1"
                          and os.getenv("WELLNEXA_REQUIRE_VERIFIED_EMAIL") == "1")


def require_verified_email(user):
    if email_verification_required() and user["role"] in ("patient", "doctor") and not public(user)["email_verified"]:
        raise HTTPException(403, "Verify your email before using WellNexa health features.")


def authorization(*roles, verified=False, require_email=True, identity_dep=identity):
    def authorized(user=Depends(identity_dep)):
        if user["role"] not in roles or public(user)["needs_mfa"] or (verified and not user["verified"]):
            raise HTTPException(403, "This account cannot perform that action.")
        if require_email:
            require_verified_email(user)
        return user
    return authorized


def _cookie_settings():
    is_local = ENVIRONMENT == "local" and not PRODUCTION
    return {
        "httponly": True,
        "secure": not is_local,
        "samesite": "lax" if is_local else "none",
    }


def cookies(response, user_id, family, refresh, expires):
    timestamp = now()
    access = jwt.encode({"sub": user_id, "sid": family, "iss": ISSUER, "aud": AUDIENCE,
                         "iat": timestamp, "exp": min(timestamp + ACCESS, expires)}, SIGNING_KEY, algorithm="HS256")
    settings = _cookie_settings()
    response.set_cookie("wn_access", access, max_age=ACCESS, path="/api", **settings)
    response.set_cookie("wn_refresh", refresh, max_age=max(1, expires - timestamp), path="/api/auth", **settings)
    return access


def fresh(db, response, user_id):
    family, refresh, expires = uid(), secrets.token_urlsafe(32), now() + REFRESH
    db.execute("INSERT INTO sessions(id,user_id,expires) VALUES(?,?,?)", (family, user_id, expires))
    db.execute("INSERT INTO refresh(hash,family) VALUES(?,?)", (digest(refresh), family))
    return cookies(response, user_id, family, refresh, expires)


def consume_code(db, user, code, purpose="totp"):
    if purpose not in ("totp", "pending_totp"):
        raise ValueError("Invalid authenticator credential.")
    encrypted = user[purpose]
    if not encrypted or not code or len(code) != 6 or not code.isascii() or not code.isdigit():
        return None
    secret = reveal(encrypted, f"{purpose}:{user['id']}")
    totp = pyotp.TOTP(secret)
    current = now() // 30
    for step in (current, current - 1, current + 1):
        if step > user["totp_step"] and secrets.compare_digest(totp.generate_otp(step), code):
            claim = db.execute(
                f"UPDATE users SET totp_step=? WHERE id=? AND totp_step<? AND {purpose}=? RETURNING id",
                (step, user["id"], step, encrypted),
            ).fetchone()
            if claim:
                return secret
    return None


@router.post("/register", status_code=201)
def register(data: S.Register, request: Request, response: Response, background_tasks: BackgroundTasks):
    rate(request, "register", 15, 3600)
    values = data.model_dump(exclude={"nexa_consent", "council"})
    if HOSTED_DEMO:
        alias = CLASSROOM_EMAIL.fullmatch(data.email)
        if data.role != "patient" or data.registration is not None or data.council is not None or not alias:
            raise HTTPException(422, "Use a classroom patient alias, not a real clinician or email account.")
        values["name"] = "Demo patient " + alias["alias"]
    else:
        if not any(char.isalpha() for char in data.name):
            raise HTTPException(422, "Full name: enter a name with at least one letter.")
    validate_password(data.password)
    if data.role == "doctor":
        council, registration = data.council, data.registration or ""
        if council is None and " · " in registration:  # Older web clients send one combined field.
            council, registration = (part.strip() for part in registration.split(" · ", 1))
        if council is not None and (len(council) > 120 or sum(char.isalpha() for char in council) < 2
                or not all(char.isalnum() or category(char).startswith("M") or char in " .,&'’-()" for char in council)):
            raise HTTPException(422, "Issuing medical council: enter the council name shown on your certificate.")
        if not registration:
            raise HTTPException(422, "Professional registration number: enter the number shown on your certificate.")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ./()-]{0,74}", registration) or (
                council is not None and not any(char.isdigit() for char in registration)):
            raise HTTPException(422, "Professional registration number: copy it from your certificate, including any prefix, spaces, or separators.")
        values["registration"] = f"{council} · {registration}" if council else registration
    elif data.registration is not None or data.council is not None:
        raise HTTPException(422, "Choose Doctor to enter medical council and registration details.")
    with connect() as db:
        if db.execute("SELECT 1 FROM users WHERE email=?", (data.email,)).fetchone():
            raise HTTPException(409, "Unable to register with these details.")
        ident = create_user(db, **values)
        if data.nexa_consent and data.role == "patient" and not HOSTED_DEMO:
            set_nexa_provider_choice(db, ident, data.nexa_consent)
        audit(db, ident, "created", "account")
        access = fresh(db, response, ident)
        queued = False
        if email_verification_required():
            try:
                origin = frontend_origin()
            except HTTPException:
                # Keep the account usable for sign-in and retry when mail is repaired.
                pass
            else:
                queued = queue_email_verification(db, background_tasks, ident, data.email, data.role, origin)
        user = public(db.execute("SELECT * FROM users WHERE id=?", (ident,)).fetchone())
        return {**user, "access_token": access, "token_type": "bearer", "verification_email_requested": queued}


@router.post("/login")
def login(data: S.Login, request: Request, response: Response):
    rate(request, "login", 45, 900)
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE email=?", (data.email,)).fetchone()
        if user and ((user["role"] == "admin" and not admin_allowed_here(request))
                     or not account_active(db, user["id"], user_row=user)
                     or (HOSTED_DEMO and (user["role"] != "patient" or not CLASSROOM_EMAIL.fullmatch(data.email)))):
            user = None
        valid = verify(data.password, user["password"] if user else dummy_hash())
        if user and valid and user["locked"] <= now():
            if user["totp"] and not data.code:
                return JSONResponse({"detail": "Enter the six-digit authenticator code.", "mfa_required": True}, 401)
            if not user["totp"] or consume_code(db, user, data.code):
                db.execute("UPDATE users SET failures=0,locked=0 WHERE id=?", (user["id"],))
                access = fresh(db, response, user["id"])
                audit(db, user["id"], "signed_in", "account")
                return {**public(user), "access_token": access, "token_type": "bearer"}
        if user and user["locked"] <= now():
            failures = (user["failures"] if not user["locked"] else 0) + 1
            db.execute("UPDATE users SET failures=?,locked=? WHERE id=?",
                       (failures, now() + 900 if failures >= 5 else 0, user["id"]))
        audit(db, user["id"] if user else None, "sign_in_failed", "account")
    raise HTTPException(401, "Sign-in failed. Check your email and password, and your authenticator code if prompted. Try again later or use Forgot password.")


@router.post("/refresh")
def refresh(request: Request, response: Response):
    refresh_token = request.cookies.get("wn_refresh")
    if not refresh_token:
        raise HTTPException(401, "Sign in to continue.")
    old = digest(refresh_token)
    with connect() as db:
        # Lock the family before changing tokens, in the same order as revocation.
        session_lock = " FOR UPDATE OF s" if USE_POSTGRES else ""
        row = db.execute("""SELECT s.*,u.role FROM refresh r JOIN sessions s ON s.id=r.family
                            JOIN users u ON u.id=s.user_id WHERE r.hash=?""" + session_lock, (old,)).fetchone()
        if (row and (row["role"] != "admin" or admin_allowed_here(request)) and not row["revoked"]
                and row["expires"] > now() and account_active(db, row["user_id"])):
            claimed = db.execute("UPDATE refresh SET used=1 WHERE hash=? AND used=0 RETURNING hash",
                                 (old,)).fetchone()
            if not claimed:
                db.execute("UPDATE sessions SET revoked=1 WHERE id=?", (row["id"],))
                audit(db, row["user_id"], "refresh_reuse", "account")
            else:
                new = secrets.token_urlsafe(32)
                db.execute("INSERT INTO refresh(hash,family) VALUES(?,?)", (digest(new), row["id"]))
                access = cookies(response, row["user_id"], row["id"], new, row["expires"])
                return {"ok": True, "access_token": access, "token_type": "bearer"}
    raise HTTPException(401, "Sign in to continue.")


@router.post("/logout")
def logout(request: Request, response: Response):
    with connect() as db:
        try:
            user = authenticate(request, db)
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
            user = None
        if user is not None:
            row = {"id": user["session"], "user_id": user["id"]}
        else:
            row = db.execute("""SELECT s.id,s.user_id FROM refresh r JOIN sessions s ON s.id=r.family
                                WHERE r.hash=? AND r.used=0 AND s.revoked=0""",
                             (digest(request.cookies.get("wn_refresh", "")),)).fetchone()
        if row:
            db.execute("UPDATE sessions SET revoked=1 WHERE id=?", (row["id"],))
            audit(db, row["user_id"], "signed_out", "account")
    cookie_opts = _cookie_settings()
    response.delete_cookie("wn_access", path="/api", httponly=cookie_opts["httponly"], secure=cookie_opts["secure"], samesite=cookie_opts["samesite"])
    response.delete_cookie("wn_refresh", path="/api/auth", httponly=cookie_opts["httponly"], secure=cookie_opts["secure"], samesite=cookie_opts["samesite"])
    return {"ok": True}


@router.get("/me")
def me(request: Request, startup: bool = False):
    if not request.headers.get("authorization") and not request.cookies.get("wn_access"):
        # Anonymous startup is expected; ordinary authenticated API calls still return 401.
        if startup and not request.cookies.get("wn_refresh"):
            return {"signed_out": True}
        headers = {"X-WellNexa-Refresh": "none"} if not request.cookies.get("wn_refresh") else None
        raise HTTPException(401, "Sign in to continue.", headers=headers)
    with connect(write=False) as db:
        return public(authenticate(request, db))


@router.post("/totp/setup")
def setup(db=Depends(transaction, scope="function"), user=Depends(identity)):
    if user["totp"]:
        raise HTTPException(409, "An authenticator is already enabled.")
    secret = reveal(user["pending_totp"], f"pending_totp:{user['id']}") if user["pending_totp"] else pyotp.random_base32()
    db.execute("UPDATE users SET pending_totp=? WHERE id=?", (seal(secret, f"pending_totp:{user['id']}"), user["id"]))
    return {"secret": secret, "uri": pyotp.TOTP(secret).provisioning_uri(user["email"], issuer_name="WellNexa")}


@router.post("/totp/confirm")
def confirm(data: S.TOTP, db=Depends(transaction, scope="function"), user=Depends(identity)):
    # Return the failure response directly so the limiter commits.
    if not attempt(db, f"mfa:{user['id']}", 8, 900):
        return JSONResponse({"detail": "Too many attempts. Try again later."}, 429)
    if user["totp"] or not (secret := consume_code(db, user, data.code, "pending_totp")):
        return JSONResponse({"detail": "The authenticator code is invalid."}, 400)
    db.execute("UPDATE users SET totp=?,pending_totp=NULL WHERE id=?", (seal(secret, f"totp:{user['id']}"), user["id"]))
    db.execute("UPDATE sessions SET revoked=1 WHERE user_id=? AND id<>?", (user["id"], user["session"]))
    audit(db, user["id"], "enabled_totp", "account")
    return {**public(user), "needs_mfa": False, "mfa": True}


def frontend_origin():
    origin = (os.getenv("FRONTEND_URL") or ("" if PRODUCTION else "http://127.0.0.1:3000")).strip().rstrip("/")
    try:
        parsed = urlsplit(origin)
        if (parsed.scheme in (("https",) if PRODUCTION else ("http", "https"))
                and parsed.hostname and parsed.username is None and not parsed.query and not parsed.fragment
                and not parsed.path and "\\" not in origin and not any(c.isspace() for c in origin)
                and parsed.port != 0):
            return origin
    except ValueError:
        pass
    raise HTTPException(503, "Account email is temporarily unavailable.")


@router.post("/forgot")
def forgot(data: S.Forgot, request: Request, background_tasks: BackgroundTasks):
    rate(request, "forgot", 12, 3600)
    origin = frontend_origin()
    token = secrets.token_urlsafe(32)
    allowed = False
    with connect() as db:
        user = db.execute("SELECT id,role FROM users WHERE email=?", (data.email,)).fetchone()
        if user and account_active(db, user["id"], user_row=user) and (user["role"] != "admin" or admin_allowed_here(request)):
            allowed = attempt(db, f"reset:{user['id']}", 3, 3600)
            if allowed:
                db.execute("DELETE FROM resets WHERE user_id=?", (user["id"],))
                db.execute("INSERT INTO resets VALUES(?,?,?)", (digest(token), user["id"], now() + 1800))
                audit(db, user["id"], "reset_requested", "account")
    if allowed:
        background_tasks.add_task(email_service.send_account_mail, data.email, "reset_link", token, origin)
    return {"message": "If the account exists, a reset link has been requested."}


@router.post("/reset")
def reset(data: S.Reset, request: Request):
    rate(request, "reset", 20, 3600)
    validate_password(data.password)
    with connect() as db:
        row = db.execute("DELETE FROM resets WHERE hash=? AND expires>? RETURNING user_id",
                         (digest(data.token), now())).fetchone()
        if not row:
            raise HTTPException(400, "This password reset link is invalid or expired.")
        db.execute("UPDATE users SET password=?,failures=0,locked=0 WHERE id=?", (ph.hash(data.password), row["user_id"]))
        db.execute("DELETE FROM resets WHERE user_id=?", (row["user_id"],))
        db.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (row["user_id"],))
        audit(db, row["user_id"], "password_reset", "account")
    return {"ok": True}


def queue_email_verification(db, background_tasks, ident, email, role, origin):
    if email_verification_required() and not attempt(db, f"verify_email_spacing:{ident}", 1, 60):
        return False
    if not attempt(db, f"verify_email:{ident}", 3, 3600):
        return False
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM email_verifications WHERE user_id=?", (ident,))
    db.execute("INSERT INTO email_verifications VALUES(?,?,?)", (digest(token), ident, now() + 1800))
    audit(db, ident, "email_verification_requested", "account")
    background_tasks.add_task(email_service.send_account_mail, email, "verify_email", token, origin, role)
    return True


@router.post("/verify-email/request")
def request_email_verification(background_tasks: BackgroundTasks,
                               db=Depends(transaction, scope="function"), user=Depends(identity)):
    if user["email_verified"]:
        return {"ok": True, "already_verified": True}
    if not queue_email_verification(db, background_tasks, user["id"], user["email"], user["role"], frontend_origin()):
        return JSONResponse({"detail": "Please wait before requesting another email. Check your inbox or spam first."}, 429)
    return {"ok": True}


@router.post("/verify-email/confirm")
def confirm_email_verification(data: VerifyEmailConfirm, request: Request):
    rate(request, "verify_email_confirm", 20, 3600)
    with connect() as db:
        user = authenticate(request, db)
        row = db.execute("DELETE FROM email_verifications WHERE hash=? AND user_id=? AND expires>? RETURNING user_id",
                         (digest(data.token), user["id"], now())).fetchone()
        if not row:
            raise HTTPException(400, "This verification token is invalid or expired. Check it or request a new one.")
        db.execute("UPDATE users SET email_verified=1 WHERE id=?", (row["user_id"],))
        db.execute("DELETE FROM email_verifications WHERE user_id=?", (row["user_id"],))
        audit(db, row["user_id"], "email_verified", "account")
    return {"ok": True, "email_verified": True}


def otp_fingerprint(user_id, code):
    # The code has low entropy; a data-only disclosure must not allow offline guesses.
    message = f"WellNexa:password-reset-otp:v1:{user_id}:{code}".encode()
    return "otp:" + hmac.digest(SIGNING_KEY, message, "sha256").hex()


def reset_grant_fingerprint(token):
    return "grant:" + digest(token)


@router.post("/forgot-password")
def forgot_password_otp(data: S.Forgot, request: Request, background_tasks: BackgroundTasks):
    rate(request, "forgot_otp_ip", 20, 900)
    otp_to_send = None
    with connect() as db:
        if not attempt(db, f"otp_req:{digest(data.email)}", 3, 900):
            return {"message": "If an account exists, an OTP has been sent."}
        user = db.execute("SELECT id,email,role FROM users WHERE email=?", (data.email,)).fetchone()
        if user and account_active(db, user["id"], user_row=user) and (user["role"] != "admin" or admin_allowed_here(request)):
            otp = f"{secrets.randbelow(900000) + 100000}"
            otp_id = uid()
            timestamp = now()
            db.execute("UPDATE password_reset_otps SET used=1 WHERE user_id=? AND used=0", (user["id"],))
            db.execute(
                "INSERT INTO password_reset_otps(id,user_id,email,otp_hash,expires_at,attempts,used,created_at) VALUES(?,?,?,?,?,0,0,?)",
                (otp_id, user["id"], user["email"], otp_fingerprint(user["id"], otp), timestamp + 600, timestamp),
            )
            audit(db, user["id"], "otp_reset_requested", "account")
            otp_to_send = otp
    if otp_to_send:
        background_tasks.add_task(email_service.send_password_reset_otp, data.email, otp_to_send)
    return {"message": "If an account exists, an OTP has been sent."}


@router.post("/verify-otp")
def verify_otp(data: S.VerifyOtp, request: Request):
    rate(request, "verify_otp_ip", 30, 900)
    reset_token = None
    with connect() as db:
        row = db.execute(
            """SELECT * FROM password_reset_otps
               WHERE email=? AND used=0
               ORDER BY created_at DESC,id DESC LIMIT 1""",
            (data.email,),
        ).fetchone()
        if row and row["otp_hash"].startswith("otp:") and row["expires_at"] > now() and row["attempts"] < 5:
            expected = otp_fingerprint(row["user_id"], data.otp)
            timestamp = now()
            conditions = (row["id"], row["otp_hash"], timestamp)
            if secrets.compare_digest(row["otp_hash"], expected):
                candidate = jwt.encode(
                    {"sub": row["user_id"], "jti": row["id"], "nonce": secrets.token_urlsafe(16),
                     "purpose": "password_reset", "iss": ISSUER, "aud": AUDIENCE,
                     "iat": timestamp, "exp": min(timestamp + 300, row["expires_at"])},
                    SIGNING_KEY,
                    algorithm="HS256",
                )
                # Replace the code's verifier with the one-time grant fingerprint after claiming it.
                # No second OTP verification can mint another grant.
                claim = db.execute(
                    """UPDATE password_reset_otps SET otp_hash=?
                       WHERE id=? AND otp_hash=? AND used=0 AND expires_at>? AND attempts<5 RETURNING id""",
                    (reset_grant_fingerprint(candidate), *conditions),
                ).fetchone()
                if claim:
                    reset_token = candidate
            else:
                db.execute(
                    """UPDATE password_reset_otps SET attempts=attempts+1
                       WHERE id=? AND otp_hash=? AND used=0 AND expires_at>? AND attempts<5""",
                    conditions,
                )
    if not reset_token:
        raise HTTPException(400, "Invalid or expired verification code.")
    return {"reset_token": reset_token}


@router.post("/reset-password")
def reset_password_otp(data: S.ResetPasswordOtp, request: Request):
    rate(request, "reset_otp_ip", 20, 900)
    validate_password(data.new_password)
    try:
        claims = jwt.decode(
            data.reset_token,
            SIGNING_KEY,
            algorithms=["HS256"],
            audience=AUDIENCE,
            issuer=ISSUER,
            options={"require": ["sub", "jti", "purpose", "exp", "iat"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(400, "Reset token is invalid or expired.") from None
    if claims.get("purpose") != "password_reset":
        raise HTTPException(400, "Reset token is invalid or expired.")
    with connect() as db:
        row = db.execute(
            """UPDATE password_reset_otps SET used=1
               WHERE id=? AND user_id=? AND used=0 AND expires_at>? AND otp_hash=? RETURNING user_id""",
            (claims["jti"], claims["sub"], now(), reset_grant_fingerprint(data.reset_token)),
        ).fetchone()
        if not row:
            raise HTTPException(400, "Reset token is invalid or expired.")
        db.execute(
            "UPDATE users SET password=?,failures=0,locked=0 WHERE id=?",
            (ph.hash(data.new_password), row["user_id"]),
        )
        db.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (row["user_id"],))
        db.execute("UPDATE refresh SET used=1 WHERE family IN (SELECT id FROM sessions WHERE user_id=?)", (row["user_id"],))
        audit(db, row["user_id"], "password_reset_otp", "account")
    return {"ok": True}
