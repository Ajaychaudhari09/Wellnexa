import os
import secrets
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pyotp

from . import demo_booking
from .auth import create_user, validate_password
from .health import FOODS, MACROS
from .store import HOSTED_DEMO, PRODUCTION, connect, initialize, now, put, seal, uid

SOURCES = [
    ("Physical activity", "World Health Organization", "https://www.who.int/news-room/fact-sheets/detail/physical-activity",
     "WHO public fact sheet. WellNexa summary.", "Physical activity includes walking, cycling, sport and active play. Some activity is better than none. Regular physical activity can support physical health, sleep and mental well-being."),
    ("Healthy diet", "World Health Organization", "https://www.who.int/news-room/fact-sheets/detail/healthy-diet",
     "WHO public fact sheet. WellNexa summary.", "A varied diet can include vegetables, fruits, legumes, whole grains, nuts and seeds. The exact foods in a healthy diet depend on individual needs, local foods and preferences."),
    ("About sleep", "Centers for Disease Control and Prevention", "https://www.cdc.gov/sleep/about/index.html",
     "CDC public guidance. WellNexa summary.", "Sleep supports physical and mental health. A regular sleep schedule and a quiet, comfortable room can support healthy sleep habits. Adults’ recommended sleep amounts vary by age."),
    ("Cholesterol testing", "MedlinePlus", "https://medlineplus.gov/lab-tests/cholesterol-levels/",
     "NLM public information. WellNexa summary.", "A cholesterol test can measure total cholesterol, LDL, HDL and triglycerides. A healthcare professional can explain how the results relate to your health history and other test results."),
    ("Blood pressure measurement", "Centers for Disease Control and Prevention", "https://www.cdc.gov/high-blood-pressure/measure/index.html",
     "CDC public guidance. WellNexa summary.", "Blood pressure readings use two numbers. Systolic pressure measures pressure when the heart beats. Diastolic pressure measures pressure when the heart rests between beats."),
    ("Blood glucose and HbA1c", "MedlinePlus", "https://medlineplus.gov/a1c.html",
     "NLM public information. WellNexa summary.", "An HbA1c blood test reflects average blood glucose levels over roughly the past three months. Fasting glucose measures blood sugar after not eating for at least eight hours."),
    ("Hemoglobin and anemia", "MedlinePlus", "https://medlineplus.gov/lab-tests/hemoglobin-test/",
     "NLM public information. WellNexa summary.", "Hemoglobin is a protein in red blood cells that carries oxygen from the lungs to tissues. Reference ranges vary by age, sex, and laboratory method."),
    ("Mental well-being and stress", "World Health Organization", "https://www.who.int/news-room/fact-sheets/detail/mental-health-strengthening-our-response",
     "WHO public fact sheet. WellNexa summary.", "Mental well-being supports coping with daily stress, sleep quality, and social connection. Breathing exercises, journaling, and seeking support when needed can help."),
    ("Hydration and water intake", "Centers for Disease Control and Prevention", "https://www.cdc.gov/healthy-weight-growth/water-healthier-drinks/index.html",
     "CDC public guidance. WellNexa summary.", "Drinking plain water supports body temperature regulation, digestion, and daily hydration. Fluid needs vary with climate, physical activity, and health status."),
    ("Medication adherence", "MedlinePlus", "https://medlineplus.gov/ency/patientinstructions/000908.htm",
     "NLM public information. WellNexa summary.", "Taking prescribed medicines on schedule helps maintain steady therapeutic levels. Use reminders and confirm any changes with a doctor or pharmacist."),
]


def bootstrap(demo=False):
    with connect() as db:
        existing_urls = {r[0] for r in db.execute("SELECT url FROM knowledge").fetchall()}
        for title, publisher, url, license_note, summary in SOURCES:
            if url not in existing_urls:
                db.execute("INSERT INTO knowledge VALUES(?,?,?,?,?,?,?)", (uid(), title, publisher, url, license_note, summary, "WellNexa starter summaries"))
        if not db.execute("SELECT 1 FROM limits WHERE key='seed:knowledge'").fetchone():
            for title, publisher, url, license_note, summary in SOURCES:
                db.execute("INSERT INTO knowledge VALUES(?,?,?,?,?,?,?)",
                           (uid(), title, publisher, url, license_note, summary, "WellNexa starter summaries"))
            db.execute("INSERT INTO limits VALUES('seed:knowledge',0,0)")
        email = os.getenv("WELLNEXA_ADMIN_EMAIL", "").strip().lower()
        password = os.getenv("WELLNEXA_ADMIN_PASSWORD")
        if not PRODUCTION and email and password and not db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            validate_password(password)
            create_user(db, name="WellNexa Administrator", email=email, password=password, role="admin", verified=True)
        if PRODUCTION or not demo:
            return

        def synthetic(role, name, email_address=None, registration=None):
            ident = create_user(
                db, name=name, email=email_address or f"{role}@wellnexa.example", password=secrets.token_urlsafe(24),
                role=role, verified=role == "doctor",
                registration=(registration or "SYNTHETIC-CLINIC-01") if role == "doctor" else None,
            )
            if role != "patient":
                db.execute("UPDATE users SET totp=? WHERE id=?", (seal(pyotp.random_base32(), f"totp:{ident}"), ident))
            return ident

        # Add booking fixtures to existing demo volumes without reseeding clinical records.
        local_booking = demo_booking.isolated_demo()
        if local_booking:
            for number, (address, name) in enumerate((demo_booking.AUTO_DOCTORS | demo_booking.EXTRA_MANUAL).items(), start=2):
                if not db.execute("SELECT 1 FROM users WHERE email=?", (address,)).fetchone():
                    synthetic("doctor", name, address, f"SYNTHETIC-CLINIC-{number:02d}")

        existing_patient = db.execute("SELECT id FROM users WHERE role='patient' AND email='patient@wellnexa.example'").fetchone()
        if existing_patient:
            if local_booking:
                db.execute("UPDATE users SET email_verified=1 WHERE id=? AND email_verified=0", (existing_patient["id"],))
            return
        patient = synthetic("patient", "Ananya Sharma")
        if local_booking:
            db.execute("UPDATE users SET email_verified=1 WHERE id=?", (patient,))
        doctor = synthetic("doctor", "Dr. Arjun Mehta")
        if not HOSTED_DEMO:
            synthetic("admin", "WellNexa Admin")
        tz = ZoneInfo("Asia/Kolkata")
        today = datetime.now(tz).date()
        put(db, patient, "profile", {"birth": "1997-05-14", "sex": "female", "height": 165, "weight": 62.5, "lifestyle": "",
                                     "health_goals": "Build a consistent care routine", "allergies": ["Peanut"], "activity": "moderate",
                                     "diet": "vegetarian", "calories": 1900, "timezone": "Asia/Kolkata",
                                     "goals": {"steps": 8000, "sleep": 8, "water": 2, "exercise": 30, "weight": 62}})
        for offset, values in enumerate(((5290, 7.2, 1.2, 24), (7800, 7.6, 1.8, 32), (6200, 6.7, 1.5, 18), (7200, 7.4, 1.8, 25),
                                        (5560, 6.5, 1.2, 32), (8100, 7.8, 1.9, 40), (4600, 6.8, 1.3, 15))):
            day = (today - timedelta(days=offset)).isoformat()
            for metric, value in zip(("steps", "sleep", "water", "exercise"), values):
                put(db, patient, "fitness", {"day": day, "metric": metric, "value": value, "detail": "Walk" if metric == "exercise" else "", "measured_at": None})
            put(db, patient, "mood", {"day": day, "mood": (4, 3, 4, 3, 5, 4, 4)[offset], "stress": (2, 3, 2, 3, 1, 2, 3)[offset]})
        for offset, reading in ((2, 13.1), (33, 12.7), (68, 12.4)):
            put(db, patient, "lab", {"name": "Hemoglobin", "day": (today - timedelta(days=offset)).isoformat(),
                                     "value": reading, "unit": "g/dL", "low": 12, "high": 15.5, "document": None})
        for label, grams, meal in (("Oats (dry)", 75, "Breakfast"), ("Banana", 120, "Breakfast"), ("Cooked lentils", 190, "Lunch"), ("Cooked brown rice", 180, "Lunch")):
            put(db, patient, "food", {"day": today.isoformat(), "food": label, "grams": grams, "meal": meal,
                                      "nutrients": {k: round(FOODS[label][k] * grams / 100, 2) for k in MACROS}})
        for name, dose, frequency, times in (("Sample morning supplement", "See label", "Daily", ["08:00:00"]),
                                             ("Sample evening medicine", "See prescription", "Daily", ["20:00:00"])):
            ident = put(db, patient, "medicine", {"name": name, "dose": dose, "frequency": frequency, "times": times,
                                                   "start": (today - timedelta(days=7)).isoformat(), "end": (today + timedelta(days=25)).isoformat(),
                                                   "quantity": 24, "threshold": 5, "prescription": None})
            if times[0].startswith("08"):
                for offset in (0, 1, 2, 4):
                    put(db, patient, "dose", {"medicine": ident, "day": (today - timedelta(days=offset)).isoformat(),
                                              "time": times[0], "status": "taken", "changed": now(), "stock_debited": False})
        for offset, status in ((3, "approved"), (8, "requested")):
            ident = uid()
            stamp = int(datetime.combine(today + timedelta(days=offset), time(10, 30), tz).timestamp())
            db.execute("INSERT INTO appointments VALUES(?,?,?,?,?,?)",
                       (ident, patient, doctor, stamp, status, seal({"external": None, "reason": "Routine follow-up"},
                                                                    f"appointment:{ident}:{patient}")))
        db.execute("INSERT INTO grants VALUES(?,?,?,?,?,0)", (uid(), patient, doctor, "labs", now() + 14 * 86400))


if __name__ == "__main__":
    initialize()
    bootstrap(os.getenv("WELLNEXA_DEMO") == "1")
