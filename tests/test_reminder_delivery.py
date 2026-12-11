from datetime import datetime, timezone
import email
from email import policy
from queue import Queue
import socketserver
import threading
from uuid import uuid4

from fastapi.testclient import TestClient

from backend import reminders
from backend.main import app
from backend.store import connect, now

HEAD = {"X-WellNexa-Request": "1"}


def at(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat()


def _patient(client):
    result = client.post("/api/auth/register", json={
        "name": "Synthetic Reminder QA", "email": f"test-{uuid4().hex}@example.invalid",
        "password": "Synthetic-passphrase-8394!", "role": "patient",
    })
    assert result.status_code == 201, result.text
    return result.json()["id"]


class MailpitCapture(socketserver.StreamRequestHandler):
    """A real local SMTP conversation, without sending to the public internet."""
    def handle(self):
        self.wfile.write(b"220 test inbox\r\n")
        while line := self.rfile.readline():
            command = line.split(maxsplit=1)[0].upper()
            if command == b"QUIT":
                self.wfile.write(b"221 closing\r\n")
                return
            if command == b"DATA":
                self.wfile.write(b"354 end with dot\r\n")
                lines = []
                while (line := self.rfile.readline()) != b".\r\n":
                    if not line:
                        return
                    lines.append(line)
                self.server.messages.put(email.message_from_bytes(b"".join(lines), policy=policy.default))
            self.wfile.write(b"250 OK\r\n")


def test_reminder_opt_in_privacy_priorities_and_single_local_mail(monkeypatch):
    monkeypatch.setenv("WELLNEXA_REMINDER_EMAIL_ENABLED", "1")
    monkeypatch.setenv("EMAIL_PROVIDER", "mailpit")
    monkeypatch.setenv("MAILPIT_HOST", "127.0.0.1")
    monkeypatch.setenv("FRONTEND_URL", "http://127.0.0.1:3000")
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), MailpitCapture) as server:
        server.messages = Queue()
        monkeypatch.setenv("MAILPIT_PORT", str(server.server_address[1]))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with TestClient(app, headers=HEAD) as client:
                user = _patient(client)
                assert client.get("/api/health/reminder-preferences").json() == {
                    "email_enabled": False, "email_available": True, "email_verified": False,
                }
                assert client.put("/api/health/reminder-preferences", json={"email_enabled": True}).status_code == 409
                with connect() as db:
                    db.execute("UPDATE users SET email_verified=1 WHERE id=?", (user,))
                assert client.put("/api/health/reminder-preferences", json={"email_enabled": True}).status_code == 200
                stamp = now()
                for category, delay in (("food", 100), ("exercise", 7200), ("medicine", 100000)):
                    created = client.post("/api/health/reminders", json={
                        "title": "Private content " + category, "category": category, "when": at(stamp + delay),
                    })
                    assert created.status_code == 201, created.text
                rows = client.get("/api/health/workspace").json()["reminders"]
                assert {item["category"]: item["priority"] for item in rows} == {
                    "food": "high", "exercise": "medium", "medicine": "low",
                }
                assert not reminders.dispatch_one(user, "mailpit", stamp + 99)
                assert reminders.dispatch_one(user, "mailpit", stamp + 100)
                message = server.messages.get(timeout=4)
                assert message["Subject"] == "WellNexa reminder"
                content = message.get_body(preferencelist=("plain",)).get_content()
                assert "Private content" not in content and "food" not in content
                assert not reminders.dispatch_one(user, "mailpit", stamp + 120)
                assert server.messages.empty()
                assert client.put("/api/health/reminder-preferences", json={"email_enabled": False}).status_code == 200
                assert not reminders.dispatch_one(user, "mailpit", stamp + 7200)
        finally:
            server.shutdown()


def test_appointment_rescheduling_and_cancellation_change_in_app_occurrence():
    with TestClient(app, headers=HEAD) as client:
        _patient(client)
        stamp = now()
        request = client.post("/api/appointments", json={
            "doctor": None, "external": "Synthetic Clinic", "when": at(stamp + 7200), "reason": "",
        })
        assert request.status_code == 201, request.text
        ident = request.json()["id"]
        before = next(row for row in client.get("/api/health/workspace").json()["reminders"]
                      if row["id"] == f"visit.{ident}")
        moved = client.patch(f"/api/appointments/{ident}/time", json={"when": at(stamp + 14400)})
        assert moved.status_code == 200, moved.text
        after = [row for row in client.get("/api/health/workspace").json()["reminders"] if row["id"] == f"visit.{ident}"]
        assert len(after) == 1
        assert after[0]["occurrence_at"] == before["occurrence_at"] + 7200
        assert client.patch(f"/api/appointments/{ident}", json={"status": "cancelled"}).status_code == 200
        assert not any(row["id"] == f"visit.{ident}" for row in client.get("/api/health/workspace").json()["reminders"])


def test_gmail_bridge_unknown_result_is_never_sent_twice_and_disabled_users_are_skipped(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    monkeypatch.setattr(reminders, "provider", lambda: "gmail_vercel")
    calls = []

    def ambiguous(address, *, idempotency_key):
        calls.append((address, idempotency_key))
        return False

    monkeypatch.setattr(reminders.email_service, "send_reminder", ambiguous)
    with TestClient(app, headers=HEAD) as client:
        user = _patient(client)
        with connect() as db:
            db.execute("UPDATE users SET email_verified=1 WHERE id=?", (user,))
        assert client.put("/api/health/reminder-preferences", json={"email_enabled": True}).status_code == 200
        stamp = now() + 100
        for delay in (0, 1000):
            created = client.post("/api/health/reminders", json={
                "title": "Private synthetic", "category": "food", "when": at(stamp + delay),
            })
            assert created.status_code == 201, created.text
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: reminders.dispatch_one(user, "gmail_vercel", stamp), range(2)))
        assert sorted(results) == [False, True]
        assert len(calls) == 1
        assert not reminders.dispatch_one(user, "gmail_vercel", stamp + 300)
        with connect() as db:
            row = db.execute("SELECT state,attempts FROM reminder_delivery WHERE user_id=?", (user,)).fetchone()
            assert (row["state"], row["attempts"]) == ("unconfirmed", 1)
            db.execute("DELETE FROM reminder_preferences WHERE user_id=?", (user,))
        assert not reminders.dispatch_one(user, "gmail_vercel", stamp + 1000)
        assert len(calls) == 1


def test_reminder_worker_requires_explicit_deployment_opt_in(monkeypatch):
    monkeypatch.setenv("EMAIL_PROVIDER", "gmail_vercel")
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.delenv("WELLNEXA_REMINDER_EMAIL_ENABLED", raising=False)
    assert reminders.provider() is None
    monkeypatch.setenv("WELLNEXA_REMINDER_EMAIL_ENABLED", "1")
    monkeypatch.setattr(reminders.email_service, "hosted_mail_configured", lambda: True)
    assert reminders.provider() == "gmail_vercel"


def test_appointment_email_window_is_independent_of_in_app_due_and_deduplicated(monkeypatch):
    monkeypatch.setattr(reminders, "provider", lambda: "gmail_vercel")
    keys = []
    def record(address, *, idempotency_key):
        keys.append(idempotency_key)
        return True
    monkeypatch.setattr(reminders.email_service, "send_reminder", record)
    with TestClient(app, headers=HEAD) as client:
        user = _patient(client)
        with connect() as db:
            db.execute("UPDATE users SET email_verified=1 WHERE id=?", (user,))
        assert client.put("/api/health/reminder-preferences", json={"email_enabled": True}).status_code == 200
        starts = now() + 25 * 3600
        created = client.post("/api/appointments", json={
            "doctor": None, "external": "Private Clinic", "when": at(starts), "reason": "",
        })
        assert created.status_code == 201, created.text
        scheduled = next(x for x in client.get("/api/health/workspace").json()["reminders"] if x["id"] == "visit." + created.json()["id"])
        starts = scheduled["occurrence_at"]
        assert scheduled["priority"] == "low" and scheduled["when"] == starts - 3600
        assert not reminders.dispatch_one(user, "gmail_vercel", starts - 86401)
        assert reminders.dispatch_one(user, "gmail_vercel", starts - 86400)
        assert not reminders.dispatch_one(user, "gmail_vercel", starts - 3599)
        assert not reminders.dispatch_one(user, "gmail_vercel", starts)
        assert len(keys) == 1
        ident = created.json()["id"]
        moved_to = now() + 1200
        assert client.patch(f"/api/appointments/{ident}/time", json={"when": at(moved_to)}).status_code == 200
        assert reminders.dispatch_one(user, "gmail_vercel", moved_to - 300)
        assert len(keys) == 2 and keys[0] != keys[1]
        assert client.patch(f"/api/appointments/{ident}/time", json={"when": at(moved_to + 1200)}).status_code == 200
        assert client.patch(f"/api/appointments/{ident}", json={"status": "cancelled"}).status_code == 200
        assert not reminders.dispatch_one(user, "gmail_vercel", moved_to + 1100)


def test_reminder_batch_continues_after_one_account_errors(monkeypatch, caplog):
    calls = []

    def dispatch(owner, provider, stamp):
        calls.append((owner, provider))
        if owner == "private-a":
            raise RuntimeError("private@example.invalid")

    monkeypatch.setattr(reminders, "dispatch_one", dispatch)
    stop = threading.Event()
    reminders.dispatch_batch([{"user_id": "private-a"}, {"user_id": "private-b"}], "mailpit", stop)
    assert calls == [("private-a", "mailpit"), ("private-b", "mailpit")]
    assert "could not process one account" in caplog.text
    assert "private-a" not in caplog.text
    assert "private@example.invalid" not in caplog.text
    stop.set()
    reminders.dispatch_batch([{"user_id": "private-c"}], "mailpit", stop)
    assert len(calls) == 2


def test_repeating_task_reminders_keep_individual_states_and_can_stop(monkeypatch):
    from backend import health

    start = int(datetime(2027, 1, 3, 8, tzinfo=timezone.utc).timestamp())
    clock = start - 900
    monkeypatch.setattr(health, "now", lambda: clock)
    with TestClient(app, headers=HEAD, client=("127.0.0.66", 50000)) as client:
        _patient(client)
        request = {"title": "Synthetic walk", "category": "exercise", "when": at(start),
                   "repeat": "daily", "timezone": "Asia/Kolkata"}
        assert client.post("/api/health/reminders", json={**request, "timezone": "../invalid"}).status_code == 422
        result = client.post("/api/health/reminders", json=request)
        assert result.status_code == 201, result.text
        ident = result.json()["id"]
        get_reminders = lambda: client.get("/api/health/workspace").json()["reminders"]
        actual = get_reminders()
        first = actual[0]
        assert first["id"] == f"repeat.{ident}.2027-01-03"
        assert first["priority"] == "high" and not first["due"]
        assert reminders.email_due_at(first, start - 1000, clock) is None
        clock = start
        first = get_reminders()[0]
        assert first["due"]
        assert reminders.email_due_at(first, start - 1000, clock) == start
        assert client.post(f"/api/health/reminders/{first['id']}", json={"action": "snooze"}).status_code == 200
        assert get_reminders()[0]["snoozed"]
        assert client.post(f"/api/health/reminders/{first['id']}", json={"action": "dismiss"}).status_code == 200
        clock = start + 86400
        next_occurrence = get_reminders()[0]
        assert next_occurrence["id"] == f"repeat.{ident}.2027-01-04"
        assert next_occurrence["due"]
        assert reminders.occurrence_fingerprint("patient", next_occurrence) != reminders.occurrence_fingerprint("patient", first)
        assert client.delete(f"/api/health/record/{ident}").status_code == 200
        assert not get_reminders()


def test_weekly_schedule_keeps_local_time_and_skips_missing_dst_hour():
    from zoneinfo import ZoneInfo
    from backend.health import recurring_reminders

    zone = ZoneInfo("America/New_York")
    def local(year, month, day, hour, minute):
        return int(datetime(year, month, day, hour, minute, tzinfo=zone).timestamp())
    item = {"id": "synthetic-weekly", "title": "Read", "category": "wellness", "repeat": "weekly",
            "timezone": zone.key, "when": local(2027, 3, 7, 2, 30)}
    run = list(recurring_reminders(item, {}, local(2027, 3, 13, 9, 0)))
    assert [row["when"] for row in run] == [local(2027, 3, 21, 2, 30)]


def test_elapsed_time_today_only_allowed_for_repeating_reminders(monkeypatch):
    from zoneinfo import ZoneInfo
    from backend import health

    zone = ZoneInfo("Asia/Kolkata")
    at_0729 = datetime(2027, 1, 3, 7, 29, tzinfo=zone)
    clock = int(at_0729.replace(hour=10, minute=0).timestamp())
    monkeypatch.setattr(health, "now", lambda: clock)
    with TestClient(app, headers=HEAD, client=("127.0.0.76", 50000)) as client:
        _patient(client)
        post = lambda **payload: client.post("/api/health/reminders", json={
            "title": "Synthetic routine", "category": "exercise", "when": at_0729.isoformat(),
            "timezone": zone.key, **payload})
        assert post(repeat="once").status_code == 422
        assert post(repeat="daily", when=at(int(at_0729.timestamp()) - 86400)).status_code == 422
        daily, weekly = post(repeat="daily"), post(repeat="weekly")
        assert daily.status_code == weekly.status_code == 201
        workspace = lambda: client.get("/api/health/workspace").json()["reminders"]
        upcoming = {row["repeat"]: row for row in workspace()}
        assert upcoming["daily"]["when"] == int(at_0729.timestamp()) + 86400
        assert upcoming["weekly"]["when"] == int(at_0729.timestamp()) + 7 * 86400
        assert not any(row["due"] for row in upcoming.values())

        clock = upcoming["daily"]["when"] + 60
        assert any(row["repeat"] == "daily" and row["due"] for row in workspace())
