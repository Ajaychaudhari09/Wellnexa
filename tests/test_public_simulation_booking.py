"""Virtual bookings share scheduling behavior, not patient data or clinician accounts."""
from datetime import datetime, timedelta
from uuid import uuid4

import pyotp
from fastapi.testclient import TestClient

from backend import auth, care, main, nexa_records, store
from test_reminder_delivery import at

HEADERS = {"X-WellNexa-Request": "1"}


def test_public_virtual_booking_is_explicit_patient_owned_and_not_a_clinician(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "STATE", tmp_path)
    monkeypatch.setattr(store, "PRODUCTION", True)
    monkeypatch.setattr(main, "DEMO", False)
    monkeypatch.setattr(store, "HOSTED_DEMO", False)
    monkeypatch.delenv("WELLNEXA_PUBLIC_SIMULATION_BOOKINGS", raising=False)

    test_password = "Qa9!" + uuid4().hex
    with TestClient(main.app, headers=HEADERS) as patient, TestClient(main.app, headers=HEADERS) as other, TestClient(main.app, headers=HEADERS) as doctor:
        for client, label in ((patient, "first"), (other, "second")):
            response = client.post("/api/auth/register", json={
                "name": "Test patient " + label, "role": "patient",
                "email": label + "@example.invalid", "password": test_password,
            })
            assert response.status_code == 201
        patient_id = patient.get("/api/auth/me").json()["id"]
        fake_doctor = "sim-ishita-desai"
        assert patient.get("/api/doctors").json() == []
        assert patient.get(f"/api/doctors/{fake_doctor}/slots").status_code == 404

        clock = store.now()
        clinic_time = (clock // care.VISIT_SECONDS + 10) * care.VISIT_SECONDS
        with store.connect() as db:
            clinician = auth.create_user(db, name="Ordinary test clinician", role="doctor", verified=True,
                                         email="doctor-test@example.invalid", password=test_password)
            db.execute("UPDATE users SET totp=?,email_verified=1 WHERE id=?",
                       (store.seal(pyotp.random_base32(), f"totp:{clinician}"), clinician))
            store.put(db, clinician, care.AVAILABILITY, {"slots": [clinic_time]})
        monkeypatch.setenv("WELLNEXA_PUBLIC_SIMULATION_BOOKINGS", "1")
        directory = patient.get("/api/doctors").json()
        assert len(directory) == 6 and sum(row.get("demo_booking") == "simulation" for row in directory) == 5
        assert {"id": clinician, "name": "Ordinary test clinician", "next_available": clinic_time} in directory
        assert doctor.post("/api/demo/doctor").status_code == 404
        slot_path = f"/api/doctors/{fake_doctor}/slots"
        starts = patient.get(slot_path).json()["slots"]
        start_local = datetime.fromtimestamp(starts[0], care.DEMO_CLINIC_ZONE)
        after_hours = start_local.replace(hour=23, minute=0)
        assert patient.post("/api/appointments", json={
            "doctor": fake_doctor, "when": after_hours.isoformat(), "simulation_acknowledged": True,
        }).status_code == 409
        booking = {"doctor": fake_doctor, "when": at(starts[0])}
        assert patient.post("/api/appointments", json=booking).status_code == 422
        accepted = {**booking, "simulation_acknowledged": True}
        assert patient.post("/api/appointments", json={**accepted, "reason": "do not store this text"}).status_code == 422
        created = patient.post("/api/appointments", json=accepted)
        assert created.status_code == 201 and created.json()["status"] == "approved"
        ident = created.json()["id"]
        with store.connect() as db:
            visit = db.execute("SELECT doctor FROM appointments WHERE id=?", (ident,)).fetchone()
            assert visit["doctor"] is None
            assert not db.execute("SELECT 1 FROM users WHERE id=?", (fake_doctor,)).fetchone()
        assert not other.get("/api/appointments").json()
        assert starts[0] in other.get(slot_path).json()["slots"]
        # One reservation read powers the whole directory, without changing
        # which appointments block this patient or the other patient.
        queries = []
        with store.connect(write=False) as db:
            class CountReads:
                def execute(self, sql, parameters=()):
                    queries.append(str(sql))
                    return db.execute(sql, parameters)

            own_directory = care.doctors(CountReads(), {"id": patient_id})
        assert sum("FROM appointments" in query for query in queries) == 1
        own_simulations = {row["next_available"] for row in own_directory if row.get("demo_booking") == "simulation"}
        other_simulations = {row["next_available"] for row in other.get("/api/doctors").json() if row.get("demo_booking") == "simulation"}
        assert own_simulations == {starts[1]} and other_simulations == {starts[0]}
        assert other.get(f"{slot_path}?reschedule_id={ident}").status_code == 404
        assert other.patch(f"/api/appointments/{ident}", json={"status": "cancelled"}).status_code == 404
        assert patient.post("/api/grants", json={
            "doctor": fake_doctor, "categories": ["labs"], "days": 1,
        }).status_code == 422
        listed = patient.get("/api/appointments").json()[0]
        assert listed["doctor"] is None and listed["demo_booking"] == "simulation"
        assert listed["doctor_name"].startswith("Simulated ·")
        reminder = next(item for item in patient.get("/api/health/workspace").json()["reminders"]
                        if item["id"] == f"visit.{ident}")
        assert "Simulated ·" in reminder["title"] and reminder["occurrence_at"] == starts[0]
        exported = patient.get("/api/account/export/json").json()["tables"]["appointments"]["rows"]
        assert exported[0]["type"] == "Simulation only"
        with store.connect(write=False) as db:
            assert "simulated visit (no medical care)" in nexa_records.summarize(db, patient_id, "my appointment")[0][1]
        replacement_slot = patient.get(f"{slot_path}?reschedule_id={ident}").json()["slots"][0]
        updated = patient.patch(f"/api/appointments/{ident}/time", json={"when": at(replacement_slot)})
        assert updated.status_code == 200 and updated.json() == {
            "id": ident, "status": "approved", "when": replacement_slot,
        }
        assert patient.post("/api/appointments", json={
            "doctor": clinician, "when": at(clinic_time),
        }).json()["status"] == "requested"
        # A real clinician's reserved appointment blocks that clinician for
        # both patients, but only the booker's own timeline for simulations.
        assert next(row for row in other.get("/api/doctors").json() if row["id"] == clinician)["next_available"] is None
        assert other.get(f"/api/doctors/{clinician}/slots").json()["slots"] == []
        # Disabling does not recast saved simulations as real visits.
        monkeypatch.delenv("WELLNEXA_PUBLIC_SIMULATION_BOOKINGS")
        assert patient.get(slot_path).status_code == 404
        assert patient.get("/api/appointments").json()[0]["demo_booking"] == "simulation"
        assert patient.patch(f"/api/appointments/{ident}", json={"status": "cancelled"}).status_code == 200


def test_simulated_slots_follow_clinic_hours_across_evenings_and_sunday():
    zone = care.DEMO_CLINIC_ZONE
    saturday = datetime(2026, 12, 12, 16, 1, tzinfo=zone)
    slots = care.simulated_clinic_slots(int(saturday.timestamp()))
    local = [datetime.fromtimestamp(slot, zone) for slot in slots]
    assert local[0] == datetime(2026, 12, 14, 9, 0, tzinfo=zone)
    assert all(value.weekday() < 6 and 9 <= value.hour <= 16 and value.minute in (0, 30) for value in local)
    assert all(saturday + timedelta(minutes=30) <= value < saturday + timedelta(days=14) for value in local)
    earlier = datetime(2026, 12, 12, 16, 0, tzinfo=zone)
    assert datetime.fromtimestamp(care.simulated_clinic_slots(int(earlier.timestamp()))[0], zone) == earlier + timedelta(minutes=30)
