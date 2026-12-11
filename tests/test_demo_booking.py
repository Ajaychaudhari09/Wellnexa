"""Verify local-only fixture admission and booking through reminder delivery."""

from datetime import datetime
from queue import Queue
import socketserver
import threading

from fastapi.testclient import TestClient

from backend import care, demo_booking, health, main, reminders, store
from test_reminder_delivery import MailpitCapture, at

HEADERS = {"X-WellNexa-Request": "1"}


def test_local_booking_requires_exact_isolated_database_and_demo_flags(monkeypatch):
    monkeypatch.setattr(store, "PRODUCTION", False)
    monkeypatch.setenv("WELLNEXA_DEMO", "1")
    monkeypatch.setenv("WELLNEXA_LOCAL_LAUNCH", "1")
    fixture_email = next(iter(demo_booking.AUTO_DOCTORS))
    for url in (
        "",
        "not a valid URI",
        "postgresql://test@db.example.invalid:5432/wellnexa_demo?sslmode=disable",
        "postgresql://test@127.0.0.1:5432/wellnexa_normal?sslmode=disable",
        "postgresql://test@127.0.0.1:5432/wellnexa_demo?sslmode=disable&host=remote",
        "postgresql://test@127.0.0.1:5432/wellnexa_demo",
    ):
        monkeypatch.setattr(store, "DATABASE_URL", url)
        assert demo_booking.mode_for(fixture_email) is None
    monkeypatch.setattr(store, "DATABASE_URL", "postgresql://test@127.0.0.1:5432/wellnexa_demo?sslmode=disable")
    assert demo_booking.fixture_allowed(fixture_email)
    assert demo_booking.mode_for(fixture_email) == "automatic"
    assert demo_booking.mode_for(demo_booking.MANUAL_DOCTOR) == "manual"
    assert demo_booking.mode_for("regular@example.invalid") is None
    assert demo_booking.mode_for(None) is None
    monkeypatch.setenv("WELLNEXA_DEMO", "0")
    assert demo_booking.mode_for(fixture_email) is None
    monkeypatch.setenv("WELLNEXA_DEMO", "1")
    monkeypatch.setattr(store, "PRODUCTION", True)
    assert demo_booking.mode_for(fixture_email) is None
    assert not demo_booking.fixture_allowed(fixture_email)
    assert not demo_booking.fixture_allowed(demo_booking.MANUAL_DOCTOR)


def test_demo_booking_updates_priority_and_delivers_one_private_email(monkeypatch, tmp_path):
    # Dedicated synthetic SQLite integration fixture. Test the real launcher/URL gate separately.
    monkeypatch.setattr(store, "STATE", tmp_path)
    monkeypatch.setattr(main, "DEMO", True)
    monkeypatch.setattr(demo_booking, "isolated_demo", lambda: False)
    # First create a legacy demo volume, then check that the seed adds the new
    # fixtures without overwriting the existing synthetic patient or records.
    with TestClient(main.app, headers=HEADERS) as legacy:
        user = legacy.post("/api/demo/patient").json()
        assert len(legacy.get("/api/doctors").json()) == 1
    monkeypatch.setattr(demo_booking, "isolated_demo", lambda: True)
    monkeypatch.setenv("EMAIL_PROVIDER", "mailpit")
    monkeypatch.setenv("MAILPIT_HOST", "127.0.0.1")
    monkeypatch.setenv("WELLNEXA_REMINDER_EMAIL_ENABLED", "1")
    monkeypatch.setenv("FRONTEND_URL", "http://127.0.0.1:3000")

    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), MailpitCapture) as server:
        server.messages = Queue()
        monkeypatch.setenv("MAILPIT_PORT", str(server.server_address[1]))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TestClient(main.app, headers=HEADERS) as patient, TestClient(main.app, headers=HEADERS) as doctor:
                account = patient.post("/api/demo/patient").json()
                assert account["id"] == user["id"] and account["email_verified"] is True
                directory = patient.get("/api/doctors").json()
                auto = [row for row in directory if row["demo_booking"] == "automatic"]
                manual = next(row for row in directory if row["demo_booking"] == "manual")
                assert len(directory) == 10 and len(auto) == 5
                assert all("Demo Doctor" in row["name"] and "email" not in row for row in auto)
                # This assertion is about messages for our booking, not other seeded
                # events that might enter the email window as the clock advances.
                with store.connect() as db:
                    assert db.execute("SELECT count(*) FROM appointments WHERE patient=?", (account["id"],)).fetchone()[0] == 2
                    db.execute("DELETE FROM appointments WHERE patient=?", (account["id"],))
                    db.execute("DELETE FROM entries WHERE owner=? AND kind IN ('medicine','dose')", (account["id"],))
                assert patient.post("/api/grants", json={"doctor": auto[0]["id"], "categories": ["labs"],
                                                        "days": 3}).status_code == 422
                clock = store.now()
                slots = patient.get(f"/api/doctors/{auto[0]['id']}/slots").json()["slots"]
                due = next(slot for slot in slots if slot >= clock + 26 * 3600
                           and datetime.fromtimestamp(slot, care.DEMO_CLINIC_ZONE).hour <= 14)
                new = patient.post("/api/appointments", json={"doctor": auto[0]["id"], "when": at(due),
                                                               "reason": "Synthetic private booking reason"})
                assert new.status_code == 201, new.text
                ident = new.json()["id"]
                row = next(x for x in patient.get("/api/appointments").json() if x["id"] == ident)
                assert row["status"] == "approved" and row["demo_booking"] == "automatic"
                assert "doctor_email" not in row

                def current_reminder(stamp):
                    monkeypatch.setattr(health, "now", lambda: stamp)
                    return next((x for x in patient.get("/api/health/workspace").json()["reminders"]
                                 if x["id"] == "visit." + ident), None)

                assert current_reminder(due - 86401)["priority"] == "low"
                at_day = current_reminder(due - 86400)
                assert at_day["priority"] == "medium" and not at_day["due"]
                at_hour = current_reminder(due - 3600)
                assert at_hour["priority"] == "high" and at_hour["due"]
                assert not reminders.dispatch_one(account["id"], "mailpit", due - 86400)
                enabled = patient.put("/api/health/reminder-preferences", json={"email_enabled": True})
                assert enabled.status_code == 200, enabled.text
                assert not reminders.dispatch_one(account["id"], "mailpit", due - 86401)
                assert reminders.dispatch_one(account["id"], "mailpit", due - 86400)
                message = server.messages.get(timeout=4)
                assert message["To"] == account["email"]
                text = message.get_body(preferencelist=("plain",)).get_content()
                assert "reminder" in message["Subject"].lower()
                assert "Synthetic private booking reason" not in text
                assert auto[0]["name"] not in text
                assert not reminders.dispatch_one(account["id"], "mailpit", due - 3600)
                assert server.messages.empty()

                moved = next(slot for slot in slots if slot >= due + 86400)
                response = patient.patch(f"/api/appointments/{ident}/time", json={"when": at(moved)})
                assert response.json()["status"] == "approved"
                assert current_reminder(moved - 86401)["occurrence_at"] == moved
                assert patient.patch(f"/api/appointments/{ident}", json={"status": "cancelled"}).status_code == 200
                assert current_reminder(moved - 3600) is None
                assert not reminders.dispatch_one(account["id"], "mailpit", moved - 3600)
                assert server.messages.empty()

                notices = "/api/doctor/appointment-notices"
                assert patient.get(notices).status_code == 403
                assert doctor.post("/api/demo/doctor").status_code == 200
                baseline_notice = doctor.get(notices).json()
                baseline = baseline_notice["pending"]
                manual_booking = patient.post("/api/appointments", json={"doctor": manual["id"], "when": at(due)})
                assert manual_booking.status_code == 201, manual_booking.text
                ident = manual_booking.json()["id"]
                assert doctor.get(notices).json()["pending"] == baseline + 1
                manual_revision = doctor.get(notices).json()["queue_revision"]
                assert manual_revision != baseline_notice["queue_revision"]
                assert current_reminder(due - 7200) is None
                assert doctor.patch(f"/api/appointments/{ident}", json={"status": "approved"}).status_code == 200
                assert doctor.get(notices).json() == baseline_notice
                assert current_reminder(due - 7200)["appointment_at"] == due
                assert current_reminder(due - 3600)["due"]
                assert reminders.dispatch_one(account["id"], "mailpit", due - 86400)
                approved_mail = server.messages.get(timeout=4)
                assert approved_mail["To"] == account["email"]
                assert manual["name"] not in approved_mail.get_body(preferencelist=("plain",)).get_content()
                assert not reminders.dispatch_one(account["id"], "mailpit", due - 3600)

                rejected = patient.post("/api/appointments", json={"doctor": manual["id"], "when": at(due + 7200)})
                assert rejected.status_code == 201, rejected.text
                ident = rejected.json()["id"]
                assert doctor.get(notices).json()["pending"] == baseline + 1
                assert doctor.get(notices).json()["queue_revision"] != manual_revision
                assert doctor.patch(f"/api/appointments/{ident}", json={"status": "declined"}).status_code == 200
                assert doctor.get(notices).json() == baseline_notice
                assert current_reminder(due + 3600) is None
        finally:
            server.shutdown()
            thread.join(timeout=2)


def test_new_named_doctor_has_an_independent_approval_queue(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "STATE", tmp_path)
    monkeypatch.setattr(main, "DEMO", True)
    monkeypatch.setattr(demo_booking, "isolated_demo", lambda: True)
    with TestClient(main.app, headers=HEADERS) as patient, TestClient(main.app, headers=HEADERS) as doctor, TestClient(main.app, headers=HEADERS) as other:
        choices = patient.get("/api/demo/clinicians").json()
        assert len(choices) == 5 and all(set(choice) == {"id", "name", "specialty"} for choice in choices)
        assert patient.post("/api/demo/patient", json={"profile": "ishita-desai"}).status_code == 404
        assert patient.post("/api/demo/doctor", json={"profile": "unlisted"}).status_code == 404
        assert patient.post("/api/demo/patient").status_code == 200
        directory = patient.get("/api/doctors").json()
        named = next(row for row in directory if row["name"] == "Dr. Ishita Desai")
        assert named["demo_booking"] == "manual" and named["specialty"] == "Eye care"
        assert doctor.post("/api/demo/doctor", json={"profile": "ishita-desai"}).json()["id"] == named["id"]
        assert other.post("/api/demo/doctor").json()["name"] == "Dr. Arjun Mehta"
        slot = patient.get(f"/api/doctors/{named['id']}/slots").json()["slots"][0]
        booking = patient.post("/api/appointments", json={"doctor": named["id"], "when": at(slot)})
        assert booking.status_code == 201, booking.text
        ident = booking.json()["id"]
        assert doctor.get("/api/doctor/appointment-notices").json()["pending"] == 1
        assert not any(item["id"] == ident for item in other.get("/api/appointments").json())
        assert other.patch(f"/api/appointments/{ident}", json={"status": "approved"}).status_code == 404
        assert not any(item["id"] == "visit." + ident for item in patient.get("/api/health/workspace").json()["reminders"])
        assert doctor.patch(f"/api/appointments/{ident}", json={"status": "approved"}).status_code == 200
        # The first published clinic slot can be several hours away. Verify the
        # high-priority boundary with a deterministic recall time instead.
        monkeypatch.setattr(health, "now", lambda: slot - 3600)
        reminder = next(item for item in patient.get("/api/health/workspace").json()["reminders"] if item["id"] == "visit." + ident)
        assert reminder["priority"] == "high" and "Ishita" in reminder["title"]
    monkeypatch.setattr(main, "DEMO", False)
    assert TestClient(main.app, headers=HEADERS).get("/api/demo/clinicians").status_code == 404
