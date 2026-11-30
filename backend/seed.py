import os
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pyotp

from .auth import create_user, validate_password
from .health import FOODS, MACROS
from .store import connect, initialize, now, put, seal, uid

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
]


def bootstrap(demo=False):
    with connect() as db:
        if not db.execute("SELECT 1 FROM limits WHERE key='seed:knowledge'").fetchone():
            for title, publisher, url, license_note, summary in SOURCES:
                db.execute("INSERT INTO knowledge VALUES(?,?,?,?,?,?,?)",
                           (uid(), title, publisher, url, license_note, summary, "WellNexa starter summaries"))
            db.execute("INSERT INTO limits VALUES('seed:knowledge',0,0)")
        email = os.getenv("WELLNEXA_ADMIN_EMAIL", "").strip().lower()
        password = os.getenv("WELLNEXA_ADMIN_PASSWORD")
        if email and password and not db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            validate_password(password)
            create_user(db, name="WellNexa Administrator", email=email, password=password, role="admin", verified=True)
        if not demo or db.execute("SELECT 1 FROM users WHERE email='patient@wellnexa.example'").fetchone():
            return
        import secrets

        def synthetic(role, name):
            ident = create_user(db, name=name, email=f"{role}@wellnexa.example", password=secrets.token_urlsafe(24),
                                role=role, verified=role == "doctor", registration="SYNTHETIC-CLINIC-01" if role == "doctor" else None)
            if role != "patient":
                db.execute("UPDATE users SET totp=? WHERE id=?", (seal(pyotp.random_base32(), f"totp:{ident}"), ident))
            return ident

        patient = synthetic("patient", "Ananya Sharma")
        doctor = synthetic("doctor", "Dr. Arjun Mehta")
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
