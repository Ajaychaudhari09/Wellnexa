import csv
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from math import isfinite
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile

from . import food_barcode, food_catalog, food_label, nlp, reviewed_reports, schemas as S, storage
from .auth import attempt, audit_identity, audit_transaction, authenticate, authorization, digest, transaction
from .care import appointments, patient, timestamp
from .fitness_sync import HISTORY_KIND, fingerprint, history_id, remember_key
from .fitness_trends import daily_fitness_rows, trend_summary
from .portions import CATALOG_PORTIONS, scaled_amount
from .store import ROOT, audit, connect, entries, now, put, uid, unpack

router = APIRouter(prefix="/api", tags=["Patient health"])
workspace_patient = authorization("patient", identity_dep=audit_identity)
HEALTH = ("profile", "lab", "medicine", "dose", "vital", "fitness", "food", "mood", "journal", "prescription", "condition", "note", "reminder", "document", "chat")
SUMMARY = tuple(k for k in HEALTH if k not in ("journal", "chat", "document"))
DELETABLE = {"lab", "vital", "fitness", "food", "mood", "journal", "prescription", "condition", "document", "medicine", "reminder"}
MACROS = ("kcal", "protein", "carbs", "fat")
FIT_LIMITS = {"steps": 100000, "exercise": 1440, "sleep": 24, "water": 30, "weight": 500}
FIT = set(FIT_LIMITS)
WITH_OPEN = ROOT / "data"
with (WITH_OPEN / "food.csv").open() as file:
    FOODS = {}
    for row in csv.DictReader(file):
        fdc_id, portion_unit, portion_g = (row.pop(key) for key in ("fdc_id", "portion_unit", "portion_g"))
        fiber_g, sodium_mg = (row.pop(key) for key in ("fiber_g", "sodium_mg"))
        food = {**row, **{key: float(row[key]) for key in MACROS}}
        if fdc_id:
            food.update(source_kind="survey_recipe", source_label="USDA FNDDS 2021–2023 recipe estimate",
                        source_url=f"https://fdc.nal.usda.gov/food-details/{fdc_id}/nutrients",
                        fiber=float(fiber_g) if fiber_g else None,
                        sodium=float(Decimal(sodium_mg) / 1000) if sodium_mg else None)
        food["portions"] = {portion_unit: float(portion_g)} if portion_unit else CATALOG_PORTIONS.get(row["name"], {})
        FOODS[row["name"]] = food
with (WITH_OPEN / "reference_ranges.csv").open() as file:
    REFERENCES = {(row["name"].casefold(), row["unit"].casefold()): row for row in csv.DictReader(file)
                  if row["reviewer"] and row["review_date"] and row["source"]}


def owned(db, owner, ident, kind=None):
    row = db.execute("SELECT * FROM entries WHERE owner=? AND id=? AND (CAST(? AS TEXT) IS NULL OR kind=?)",
                     (owner, ident, kind, kind)).fetchone()
    if not row:
        raise HTTPException(404, "Record unavailable.")
    return unpack(row)


def save(db, user, kind, data, ident=None):
    item = put(db, user["id"], kind, data, ident)
    audit(db, user["id"], "updated" if ident else "created", kind)
    return {"id": item}


def get_profile(db, ident):
    return next(iter(entries(db, ident, ["profile"])), {})


def zone(profile):
    return ZoneInfo(profile.get("timezone", "Asia/Kolkata"))


def local_day(profile):
    return datetime.now(zone(profile)).date()


def lab_status(item, profile):
    low, high = item.get("low"), item.get("high")
    source = "Patient-confirmed range printed on report" if low is not None else None
    if not source:
        row = REFERENCES.get((item["name"].casefold(), item["unit"].casefold()))
        # Reviewed ranges are only used when tagged as applicable to all adults.
        if row and row["population"] == "adult" and (years(profile.get("birth"), local_day(profile)) or 0) >= 18:
            low, high, source = float(row["low"]), float(row["high"]), row["source"]
    value = item["value"]
    status = "No reference range available" if low is None else "Below range" if value < low else "Above range" if value > high else "Within range"
    return {"range_low": low, "range_high": high, "range_source": source, "range_status": status}


def years(birth, today=None):
    if not birth:
        return None
    value, ref = date.fromisoformat(birth), today or date.today()
    return ref.year - value.year - ((ref.month, ref.day) < (value.month, value.day))


def indicators(profile):
    age = years(profile.get("birth"), local_day(profile))
    height, weight = profile.get("height"), profile.get("weight")
    bmi = round(weight / (height / 100) ** 2, 1) if age is not None and age >= 18 and weight and height else None
    band = None if bmi is None else "Underweight" if bmi < 18.5 else "Normal range" if bmi < 25 else "Overweight" if bmi < 30 else "Obesity range"
    estimate = None
    activity_factors = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "active": 1.725}
    activity_factor = activity_factors.get(profile.get("activity"))
    if bmi and profile.get("sex") in ("male", "female") and activity_factor is not None:
        base = 10 * weight + 6.25 * height - 5 * age + (5 if profile["sex"] == "male" else -161)
        estimate = round(base * activity_factor)
        if not 800 <= estimate <= 8000:
            estimate = None
    required_fields = ("birth", "sex", "height", "weight", "activity", "diet")
    missing = [f for f in required_fields if not profile.get(f) or (f == "sex" and profile.get(f) == "undisclosed")]
    completeness = round(100 * (len(required_fields) - len(missing)) / len(required_fields))
    bmr = round(10 * weight + 6.25 * height - 5 * age + (5 if profile.get("sex") == "male" else -161)) if (bmi and profile.get("sex") in ("male", "female")) else None
    return {"age": age, "bmi": bmi, "bmi_category": band, "estimated_bmr": bmr,
            "estimated_tdee": estimate, "estimated_calories": estimate,
            "calorie_target": profile.get("calories") or estimate,
            "completeness_percent": completeness, "missing_fields": missing}


def preventive(rows, profile, today):
    flags, grouped = [], defaultdict(list)
    for item in daily_fitness_rows(rows):
        if item["kind"] == "lab" and item["range_status"] in ("Above range", "Below range"):
            flags.append({"name": item["name"], "day": item["day"], "value": f'{item["value"]} {item["unit"]}',
                          "reason": f'{item["range_status"]} ({item["range_low"]}–{item["range_high"]}).'})
        if item["kind"] in ("vital", "fitness") and (today - timedelta(days=29)).isoformat() <= item["day"] <= today.isoformat():
            grouped[item["metric"]].append(item)
    averages = {}
    for name, items in grouped.items():
        ordered = sorted(items, key=lambda item: (item["day"], item.get("measured_at") or "", item["created"]))
        values = [item["value"] for item in ordered]
        averages[name] = round(sum(values) / len(values), 2)
        index = len(values) - 1
        if index >= 2:
            direction = values[index] - values[index - 1]
            first = index
            while first > 0 and (values[first] - values[first - 1]) * direction > 0:
                first -= 1
            baseline = values[first]
            # Synced fitness readings can be zero; relative change needs a positive baseline.
            if index - first >= 2 and baseline > 0 and abs(values[index] - baseline) / baseline > .1:
                flags.append({"name": name, "day": ordered[-1]["day"], "value": values[-1],
                              "reason": "At least three consecutive readings moved in the same direction by more than 10%."})
    if (years(profile.get("birth"), today) or 0) >= 18:
        for name, limit in (("systolic", 130), ("diastolic", 80)):
            if grouped[name]:
                item = max(grouped[name], key=lambda x: (x["day"], x.get("measured_at") or "", x["created"]))
                if item["value"] >= limit:
                    flags.append({"name": name, "day": item["day"], "value": f'{item["value"]} mmHg',
                                  "reason": f"At or above {limit} mmHg in the ACC/AHA adult classification."})
    return {"flags": flags, "averages": averages}


def allergies_match(name, allergies):
    return name.strip().casefold() in {item.strip().casefold() for item in allergies}


def slot_day(medicine, day):
    return medicine["start"] <= day.isoformat() <= medicine["end"]


def med_active_on(med, day, tz=None):
    if med.get("status") != "stopped":
        return True
    stopped_at = med.get("stopped_at")
    if stopped_at is None:
        return False
    stopped_day = datetime.fromtimestamp(stopped_at, tz or ZoneInfo("Asia/Kolkata")).date()
    return day < stopped_day


def dose_index(rows):
    medicines, logs = [], {}
    for item in rows:
        if item["kind"] == "medicine":
            medicines.append(item)
        elif item["kind"] == "dose":
            logs[(item["medicine"], item["day"], item["time"])] = item["status"]
    return medicines, logs


def current_doses(rows, day, tz=None, *, indexed=None):
    medicines, logs = dose_index(rows) if indexed is None else indexed
    date_key = day.isoformat()
    return [{"medicine": med["id"], "name": med["name"], "dose": med["dose"], "time": t,
             "status": logs.get((med["id"], date_key, t))}
            for med in medicines if med["start"] <= date_key <= med["end"] and med_active_on(med, day, tz)
            for t in med["times"]]


def adherence(rows, day, days, tz, *, indexed=None):
    indexed = dose_index(rows) if indexed is None else indexed
    taken = expected = 0
    stamp = datetime.now(tz)
    for offset in range(days):
        current = day - timedelta(days=offset)
        for dose in current_doses(rows, current, tz, indexed=indexed):
            if current == day and dose["time"] > stamp.time().isoformat() and not dose["status"]:
                continue
            expected += 1
            taken += dose["status"] == "taken"
    return {"taken": taken, "scheduled": expected, "percent": round(100 * taken / expected) if expected else None}


def food_totals(rows):
    """One decimal total from saved values; independent of order or binary float ties."""
    result = {}
    for key in MACROS:
        amounts = [(item.get("nutrients") or {}).get(key) for item in rows]
        if not all(type(amount) in (int, float) and isfinite(amount) for amount in amounts):
            result[key] = None
        else:
            total = sum((Decimal(str(amount)) for amount in amounts), Decimal(0))
            result[key] = float(total.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    return result


def recurring_reminders(item, states, stamp):
    """Project a saved schedule into independent, timezone-aware occurrences."""
    tz = ZoneInfo(item["timezone"])
    first = datetime.fromtimestamp(item["when"], tz)
    today = datetime.fromtimestamp(stamp, tz).date()
    start = first.date()
    stride = 7 if item["repeat"] == "weekly" else 1
    tomorrow = today + timedelta(days=1)
    next_day = max(start, tomorrow)
    next_day += timedelta(days=(-(next_day - start).days) % stride)
    for current in (today - timedelta(days=1), today, next_day, next_day + timedelta(days=stride)):
        if current < start or (current - start).days % stride:
            continue
        wall = datetime.combine(current, first.time())
        stamp_at = first if current == start else wall.replace(tzinfo=tz, fold=0)
        if stamp_at.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None) != wall:
            continue  # skip a missing local time at the DST spring transition
        at = int(stamp_at.timestamp())
        if at <= item.get("skip_through", -1):
            continue  # a new repeating schedule may start today after its first time passed
        ident = f'repeat.{item["id"]}.{current}'
        if current < today and at < stamp - 3600 and (states.get(ident, {}).get("snoozed_until") or 0) < stamp - 3600:
            continue
        yield {"id": ident, "title": item["title"], "category": item["category"],
               "when": at, "repeat": item["repeat"], "schedule_id": item["id"]}
        if current > today and not states.get(ident, {}).get("dismissed"):
            break


def schedule(db, user, rows, visits, profile, *, stamp=None, indexed=None):
    indexed = dose_index(rows) if indexed is None else indexed
    stamp = now() if stamp is None else stamp
    tz = zone(profile)
    day = datetime.fromtimestamp(stamp, tz).date()
    states = {item["source"]: item for item in rows if item["kind"] == "reminder_state"}
    reminders = [item for item in rows if item["kind"] == "reminder"]
    due = []
    for reminder in reminders:
        if reminder.get("repeat") in {"daily", "weekly"}:
            due.extend(recurring_reminders(reminder, states, stamp))
        else:
            due.append({key: reminder[key] for key in ("id", "title", "category", "when")})
    for item in visits:
        visit_with = item.get("doctor_name") or item.get("external")
        if visit_with and item["status"] in ("approved", "scheduled") and item["when"] >= stamp - 1800:
            due.append({"id": f'visit.{item["id"]}', "title": f"Appointment with {visit_with}",
                        "category": "appointment", "when": max(item["when"] - 3600, item.get("reminder_ready_at", 0)),
                        "appointment_at": item["when"], "reminder_ready_at": item.get("reminder_ready_at", 0)})
    for day_offset in (-1, 0, 1):
        current = day + timedelta(days=day_offset)
        for dose in current_doses(rows, current, tz, indexed=indexed):
            if dose["status"]:
                continue
            wall = datetime.combine(current, time.fromisoformat(dose["time"]))
            at = wall.replace(tzinfo=tz, fold=0)
            if at.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None) != wall:
                continue  # nonexistent local wall time; do not silently invent a dosing time
            due.append({"id": f'dose.{dose["medicine"]}.{current}.{dose["time"]}', "title": f'{dose["name"]} · {dose["dose"]}',
                        "category": "medicine", "when": int(at.timestamp())})
    for medicine in [item for item in rows if item["kind"] == "medicine" and item.get("status") != "stopped" and slot_day(item, day)]:
        if medicine.get("quantity") is not None and medicine["quantity"] <= medicine["threshold"]:
            due.append({"id": f'refill.{medicine["id"]}.{medicine.get("stock_cycle", "initial")}', "title": f'Refill {medicine["name"]}',
                        "category": "refill", "when": medicine["created"]})
    output = []
    for item in due:
        state = states.get(item["id"], {})
        if state.get("dismissed"):
            continue
        snoozed_until = state.get("snoozed_until")
        at = snoozed_until or item["when"]
        remaining = item.get("appointment_at", at) - stamp
        priority = "high" if at <= stamp or remaining <= 3600 else "medium" if remaining <= 86400 else "low"
        output.append({**item, "when": at, "occurrence_at": item.get("appointment_at", item["when"]), "priority": priority, "due": at <= stamp,
                       "snoozed": bool(snoozed_until and at > stamp),
                       "can_snooze": not snoozed_until and at <= stamp})
    return sorted(output, key=lambda item: item["when"])


@router.get("/health/workspace")
def workspace(db=Depends(audit_transaction, scope="function"), user=Depends(workspace_patient)):
    rows = entries(db, user["id"], (*SUMMARY, "reminder_state"))
    profile = next((item for item in rows if item["kind"] == "profile"), {})
    day = local_day(profile)
    visits = appointments(db, user)
    prescription_ids = {item["id"] for item in rows if item["kind"] == "prescription"}
    for row in rows:
        if row["kind"] == "lab":
            row.update(lab_status(row, profile))
        if row["kind"] == "medicine":
            if row.get("prescription") and row["prescription"] not in prescription_ids:
                row["prescription"] = None  # safely omit stale links from older releases
            row["allergy"] = allergies_match(row["name"], profile.get("allergies", []))
    tz = zone(profile)
    current_time = datetime.now(tz)
    indexed = dose_index(rows)
    doses = sorted(current_doses(rows, day, tz, indexed=indexed), key=lambda d: d["time"])
    for dose in doses:
        at = datetime.combine(day, time.fromisoformat(dose["time"]), tz)
        dose["recordable"] = at <= current_time
    food_by_day = defaultdict(list)
    for row in rows:
        if row["kind"] == "food":
            food_by_day[row["day"]].append(row)
    nutrition_by_day = {date: food_totals(foods) for date, foods in food_by_day.items()}
    nutrition = nutrition_by_day.get(day.isoformat(), food_totals([]))
    profile_indicators = indicators(profile)
    audit(db, user["id"], "viewed", "patient_workspace")
    return {"profile": profile, "today": day.isoformat(), "appointments": visits,
            "rows": [row for row in rows if row["kind"] not in ("reminder_state", "profile", "dose")],
            "doses": doses,
            "adherence": {days: adherence(rows, day, days, tz, indexed=indexed) for days in (7, 30)},
            "reminders": schedule(db, user, rows, visits, profile, indexed=indexed),
            "indicators": profile_indicators, "preventive": preventive(rows, profile, day),
            "nutrition": nutrition, "nutrition_by_day": nutrition_by_day,
            "energy_balance": {
                "food_calories_consumed": nutrition["kcal"],
                "estimated_bmr": profile_indicators["estimated_bmr"],
                "estimated_tdee": profile_indicators["estimated_tdee"],
                "active_calories_estimated": next((r["value"] for r in rows if r["kind"] == "fitness" and r.get("metric") == "active_calories" and r.get("day") == day.isoformat()), None),
                "note": "Estimates only; active calories are shown separately from TDEE to avoid double-counting.",
            }}


@router.put("/health/profile")
def profile(data: S.Profile, db=Depends(transaction, scope="function"), user=Depends(patient)):
    try:
        tz = ZoneInfo(data.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "Use an IANA time zone, such as Asia/Kolkata.") from None
    today = datetime.now(tz).date()
    if data.birth and (data.birth > today or data.birth.year < 1900):
        raise HTTPException(422, "Enter a valid date of birth.")
    existing_profile = get_profile(db, user["id"])
    if any((value > FIT_LIMITS[key] or (key == "steps" and not value.is_integer()))
           and value != existing_profile.get("goals", {}).get(key) for key, value in data.goals.items()):
        raise HTTPException(422, "Check the fitness goal and unit.")
    existing_id = existing_profile.get("id")
    current_version = existing_profile.get("version", 1) if existing_id else 0
    if data.version is not None and existing_id and data.version != current_version:
        raise HTTPException(409, "Profile was updated elsewhere; reload and try again.")
    out = data.model_dump(mode="json")
    out["version"] = current_version + 1 if existing_id else 1
    res = save(db, user, "profile", out, existing_id)
    if data.weight is not None and data.weight != existing_profile.get("weight"):
        save(db, user, "fitness", {"metric": "weight", "value": data.weight, "day": today.isoformat(), "detail": "Updated from profile"})
    return res


@router.post("/health/metrics", status_code=201)
def metric(data: S.Metric, db=Depends(transaction, scope="function"), user=Depends(patient)):
    limits = {**FIT_LIMITS, "systolic": 350, "diastolic": 250, "pulse": 300, "glucose": 2000}
    tz = zone(get_profile(db, user["id"]))
    if (data.value > limits.get(data.metric, 100000) or data.day > datetime.now(tz).date()
            or (data.metric == "steps" and not data.value.is_integer())):
        raise HTTPException(422, "Check the value, unit and date.")
    if data.measured_at and (data.measured_at.utcoffset() is None or data.measured_at.astimezone(tz).date() != data.day or data.measured_at.timestamp() > now()):
        raise HTTPException(422, "Choose a valid measurement time.")
    payload = data.model_dump(mode="json")
    if data.measured_at:
        payload["measured_at"] = data.measured_at.astimezone(tz).isoformat()
    res = save(db, user, "fitness" if data.metric in FIT else "vital", payload)
    if data.metric == "weight":
        prior_days = [item["day"] for item in entries(db, user["id"], ["fitness"]) if item.get("metric") == "weight" and item["id"] != res["id"]]
        latest_day = max(prior_days, default=None)
        if latest_day is None or data.day.isoformat() >= latest_day:
            prof = get_profile(db, user["id"])
            prof_id = prof.get("id")
            prof_payload = payload_data = {k: v for k, v in prof.items() if k not in ("id", "kind", "created")} if prof_id else {}
            prof_payload["weight"] = data.value
            prof_payload["version"] = prof.get("version", 1) + 1 if prof_id else 1
            save(db, user, "profile", prof_payload, prof_id)
    return res


@router.post("/health/labs", status_code=201)
def lab(data: S.Lab, db=Depends(transaction, scope="function"), user=Depends(patient)):
    if data.day > local_day(get_profile(db, user["id"])):
        raise HTTPException(422, "Enter a result date that has already occurred.")
    if data.document and owned(db, user["id"], data.document, "document")["type"] != "report":
        raise HTTPException(404, "Report unavailable.")
    return save(db, user, "lab", data.model_dump(mode="json"))


@router.post("/health/prescriptions", status_code=201)
def personal_prescription(data: S.Prescription, db=Depends(transaction, scope="function"), user=Depends(patient)):
    if data.document and owned(db, user["id"], data.document, "document")["type"] != "prescription":
        raise HTTPException(404, "Prescription file unavailable.")
    return save(db, user, "prescription", {**data.model_dump(mode="json"), "author": "Patient-entered"})


@router.post("/health/medicines", status_code=201)
def medicine(data: S.Medicine, db=Depends(transaction, scope="function"), user=Depends(patient)):
    if data.prescription:
        owned(db, user["id"], data.prescription, "prescription")
    item = data.model_dump(mode="json")
    item["times"] = sorted(t.isoformat() for t in data.times)
    if data.prescription and data.status == "active":
        # Reopening or retrying a linked draft must not produce two sets of dose reminders.
        # Keep the existing stock and adherence history unchanged.
        schedule_keys = ("prescription", "name", "dose", "frequency", "start", "end", "times")
        for saved in entries(db, user["id"], ("medicine",)):
            if saved.get("status") != "stopped" and all(saved.get(key) == item[key] for key in schedule_keys):
                return {"id": saved["id"]}
    return save(db, user, "medicine", item)


@router.patch("/health/medicines/{ident}")
def update_medicine(ident: str, data: S.MedicineUpdate, db=Depends(transaction, scope="function"), user=Depends(patient)):
    med = owned(db, user["id"], ident, "medicine")
    updates = data.model_dump(mode="json", exclude_unset=True, exclude_none=True)
    if not updates:
        raise HTTPException(422, "Enter at least one schedule change.")
    if data.times is not None:
        if len(set(data.times)) != len(data.times):
            raise HTTPException(422, "Each reminder needs a different time.")
        updates["times"] = sorted(t.isoformat() for t in data.times)
    new_end = date.fromisoformat(updates["end"]) if "end" in updates else date.fromisoformat(med["end"])
    start_date = date.fromisoformat(med["start"])
    if new_end < start_date or (new_end - start_date).days > 730:
        raise HTTPException(422, "Choose an end date within two years of the start date.")
    if "status" in updates:
        if updates["status"] == "stopped" and med.get("status") != "stopped":
            updates["stopped_at"] = now()
        elif updates["status"] == "active":
            updates["stopped_at"] = None
    med.update(updates)
    return save(db, user, "medicine", payload(med), ident)


@router.get("/health/medicines/{ident}/history")
def medicine_history(ident: str, limit: int = 50, offset: int = 0, db=Depends(transaction, scope="function"), user=Depends(patient)):
    owned(db, user["id"], ident, "medicine")
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    events = [item for item in entries(db, user["id"], ["dose_event"]) if item.get("medicine") == ident]
    events.sort(key=lambda x: (x.get("changed", 0), x.get("created", 0)), reverse=True)
    return events[offset:offset + limit]


@router.patch("/health/medicines/{ident}/stock")
def update_stock(ident: str, data: S.Stock, db=Depends(transaction, scope="function"), user=Depends(patient)):
    current = owned(db, user["id"], ident, "medicine")
    quantity_per_dose = data.dosage_quantity if data.dosage_quantity is not None else current.get("dosage_quantity", 1.0)
    unit = data.dosage_unit if data.dosage_unit is not None else current.get("dosage_unit", "unit")
    if quantity_per_dose is None or unit is None:
        raise HTTPException(422, "Enter the stock units used per dose before tracking quantity.")
    current.update(quantity=data.quantity, stock_cycle=uid(), dosage_quantity=quantity_per_dose, dosage_unit=unit)
    return save(db, user, "medicine", payload(current), ident)


def payload(item):
    return {key: value for key, value in item.items() if key not in ("id", "kind", "created")}


@router.post("/health/medicines/{ident}/dose")
def record_dose(ident: str, data: S.Dose, db=Depends(transaction, scope="function"), user=Depends(patient)):
    med = owned(db, user["id"], ident, "medicine")
    local_now = datetime.now(zone(get_profile(db, user["id"])))
    day = local_now.date()
    text_time = data.time.isoformat()
    if not slot_day(med, data.day) or data.day > day or text_time not in med["times"] or not med_active_on(med, data.day, zone(get_profile(db, user["id"]))):
        raise HTTPException(422, "Choose a scheduled dose.")
    if data.day == day and data.time > local_now.time():
        raise HTTPException(422, "Record the dose at or after its scheduled time.")
    prev = next((item for item in entries(db, user["id"], ["dose"])
                 if (item["medicine"], item["day"], item["time"]) == (ident, data.day.isoformat(), text_time)), None)
    previous = prev and prev["status"]
    since = (now() if previous != data.status else prev.get("changed", now()))
    cycle = med.get("stock_cycle")
    stock_debited = False
    stock_debited_amount = None
    if previous == data.status:
        stock_debited = prev.get("stock_debited", False)
        stock_debited_amount = prev.get("stock_debited_amount")
        cycle = prev.get("stock_cycle")
    elif med.get("quantity") is not None:
        before = float(med["quantity"])
        if data.status == "taken":
            updated = round(max(0.0, before - med.get("dosage_quantity", 1.0)), 4)
            stock_debited_amount = round(max(0.0, before - updated), 4)
            stock_debited = stock_debited_amount > 0
        elif previous == "taken" and prev.get("stock_cycle") == cycle:
            # Older entries kept only a boolean, so the actual amount is not recoverable.
            updated = round(before + (prev.get("stock_debited_amount") or 0), 4)
        else:
            updated = before
        if updated != before:
            med["quantity"] = int(updated) if updated.is_integer() else updated
            save(db, user, "medicine", payload(med), ident)
    result = save(db, user, "dose", {"medicine": ident, "day": data.day.isoformat(), "time": text_time,
                                      "status": data.status, "changed": since, "stock_debited": stock_debited,
                                      "stock_debited_amount": stock_debited_amount, "stock_cycle": cycle},
                  prev and prev["id"])
    if previous != data.status:
        put(db, user["id"], "dose_event", {"medicine": ident, "day": data.day.isoformat(), "time": text_time,
                                           "previous": previous, "status": data.status, "changed": since})
    return result


@router.get("/health/foods")
def foods(user=Depends(patient)):
    return list(FOODS.values())


@router.get("/health/foods/search")
def search_foods(q: str = Query("", max_length=100), category: str = Query("", max_length=30),
                 limit: int = Query(24, ge=1, le=60), offset: int = Query(0, ge=0, le=5000),
                 user=Depends(patient)):
    if category and category not in food_catalog.CATEGORIES:
        raise HTTPException(422, "Choose a listed food category.")
    return food_catalog.search(q, category, limit, offset)


@router.post("/health/foods/barcode")
def preview_barcode(data: S.FoodBarcodeLookup, request: Request):
    # Release both DB scopes before contacting the upstream service.
    with connect(write=False) as db:
        user = patient(user=authenticate(request, db))
    barcode = food_barcode.gtin(data.barcode)
    with connect() as db:
        if not attempt(db, digest("food-barcode:" + user["id"]), 15, 60):
            raise HTTPException(429, "Too many barcode lookups. Wait a minute and try again.")
    product = food_barcode.lookup(barcode)
    return {**product, "preview_token": food_barcode.issue_preview(product, user["id"])}


@router.post("/health/foods/barcode/log", status_code=201)
def log_barcode(data: S.FoodBarcodeEntry, db=Depends(transaction, scope="function"), user=Depends(patient)):
    if data.day > local_day(get_profile(db, user["id"])):
        raise HTTPException(422, "Choose today or an earlier date.")
    entry = food_barcode.verify_preview(data.preview_token, user["id"])
    basis = entry.get("basis")
    if basis not in ("g", "ml") or data.unit != basis:
        raise HTTPException(422, "Use the package’s catalog unit or scan its nutrition label.")
    amount = data.amount
    if data.portion_unit:
        measure = entry.get("portions") or {}
        factor = measure.get("units", {}).get(data.portion_unit)
        if not factor or data.unit != measure.get("basis") or data.amount > 100:
            raise HTTPException(422, "This portion unit does not match the package label.")
        amount = scaled_amount(data.amount, factor)
    if not 0.1 <= amount <= 5000:
        raise HTTPException(422, "Choose a portion between 0.1 and 5000 g or mL.")
    payload = {
        "food": entry["food"], "barcode": entry["barcode"], "source": food_barcode.SOURCE,
        "amount": amount, "unit": basis, "reference_basis": basis, "meal": data.meal, "day": data.day.isoformat(),
        "nutrients": food_barcode.portion_nutrients(entry["nutrients"], amount),
    }
    if data.portion_unit:
        payload.update(entered_amount=data.amount, entered_unit=data.portion_unit)
    ident = digest("food-barcode-entry:" + data.preview_token)[:32]
    return _save_scanned_food(db, user, ident, payload)


@router.post("/health/foods/label")
def preview_food_label(request: Request, file: UploadFile = File()):
    # Reuse the sandboxed, size-limited OCR subprocess, without storing the photo.
    from .files import detect_media, worker
    with connect(write=False) as db:
        user = patient(user=authenticate(request, db))
    if file.size is not None and file.size > food_label.IMAGE_LIMIT:
        raise HTTPException(413, "Choose a nutrition-label photo of 5 MB or less.")
    raw = file.file.read(food_label.IMAGE_LIMIT + 1)
    if len(raw) > food_label.IMAGE_LIMIT:
        raise HTTPException(413, "Choose a nutrition-label photo of 5 MB or less.")
    media = detect_media(raw)
    if media not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(415, "Choose a JPEG, PNG or WebP photo of the printed nutrition label.")
    with connect() as db:
        if not attempt(db, digest("food-label:" + user["id"]), 6, 3600):
            raise HTTPException(429, "Too many nutrition-label scans. Try another hour or use the food catalog.")
    if not food_label.SCAN_SLOT.acquire(blocking=False):
        raise HTTPException(503, "A nutrition label is already being read. Try again shortly.")
    try:
        # The shared worker bounds image size and runtime. We read text only.
        result = worker(raw, media, "food_label", "extract")
    finally:
        food_label.SCAN_SLOT.release()
    pages = result.get("pages") or []
    if not pages or float(pages[0].get("confidence") or 0) < 60:
        raise HTTPException(422, "The label wasn’t clear enough. Crop one well-lit nutrition column and try again.")
    draft = food_label.parse_label(pages[0]["text"], unit_review_text=pages[0].get("unit_review_text"))
    return {**draft, "preview_token": food_label.issue_preview(user["id"], draft["basis"])}


@router.post("/health/foods/label/log", status_code=201)
def log_food_label(data: food_label.LabelEntry, db=Depends(transaction, scope="function"), user=Depends(patient)):
    if data.day > local_day(get_profile(db, user["id"])):
        raise HTTPException(422, "Choose today or an earlier date.")
    if food_label.verify_preview(data.preview_token, user["id"]) != data.unit or data.amount < 0.1:
        raise HTTPException(422, "Use the printed unit and enter a portion between 0.1 and 5000.")
    reference = dict.fromkeys(food_barcode.NUTRIENTS)
    reference.update(data.nutrients.model_dump())
    payload = {"food": data.food, "source": food_label.SOURCE, "amount": data.amount, "unit": data.unit, "reference_basis": data.unit,
               "meal": data.meal, "day": data.day.isoformat(),
               "nutrients": food_barcode.portion_nutrients(reference, data.amount)}
    ident = digest("food-label-entry:" + data.preview_token)[:32]
    return _save_scanned_food(db, user, ident, payload)


def _save_scanned_food(db, user, ident, payload):
    existing = db.execute("SELECT * FROM entries WHERE id=? AND owner=? AND kind='food'",
                          (ident, user["id"])).fetchone()
    if existing:
        prev = unpack(existing)
        if any(prev.get(key) != payload.get(key) for key in ("food", "nutrients", "amount", "unit", "meal", "day", "entered_amount", "entered_unit")):
            raise HTTPException(409, "This scan was already logged. Start a new scan to log a different entry.")
        return {"id": ident}
    put(db, user["id"], "food", payload, ident)
    audit(db, user["id"], "created", "food")
    return {"id": ident}


def food_entry(data: S.Food, today):
    food = FOODS.get(data.food) or food_catalog.get(data.food)
    if not food:
        raise HTTPException(422, "Choose a food from the catalog.")
    if data.day > today:
        raise HTTPException(422, "Choose today or an earlier date.")
    grams = data.grams
    entry = data.model_dump(mode="json", exclude={"portion"})
    if "catalog_key" in food:
        entry.update(food=food["name"], catalog_key=food["catalog_key"])
    if data.portion:
        factor = food["portions"].get(data.portion.unit)
        if factor is None:
            raise HTTPException(422, "This food does not have that portion unit. Choose grams or an available portion.")
        grams = scaled_amount(data.portion.amount, factor)
        if not 0.1 <= grams <= 5000:
            raise HTTPException(422, "Choose a portion between 0.1 and 5000 g.")
        entry.update(grams=grams, entered_amount=data.portion.amount, entered_unit=data.portion.unit)
    provenance = {key: food[key] for key in ("source_kind", "source_label", "source_url") if key in food}
    nutrients = {key: round(food[key] * grams / 100, 2) for key in MACROS}
    if food.get("source_kind") in {"survey_recipe", "recipe_estimate"}:
        micros = {key: food[key] for key in ("fiber", "sodium") if food.get(key) is not None}
        nutrients.update(food_barcode.portion_nutrients(micros, grams))
    return {**entry, **provenance, "nutrients": nutrients}


@router.post("/health/foods", status_code=201)
def log_food(data: S.Food, db=Depends(transaction, scope="function"), user=Depends(patient)):
    return save(db, user, "food", food_entry(data, local_day(get_profile(db, user["id"]))))


@router.post("/health/foods/batch", status_code=201)
def log_food_batch(data: S.FoodBatch, db=Depends(transaction, scope="function"), user=Depends(patient)):
    today = local_day(get_profile(db, user["id"]))
    payloads = [food_entry(item, today) for item in data.items]
    return {"items": [save(db, user, "food", item) for item in payloads]}


@router.post("/health/foods/parse")
def parse_food(data: S.FoodParse, user=Depends(patient)):
    return nlp.parse_food_text(data.text, FOODS, food_catalog.match_exact)


@router.get("/health/meal-plan")
def plan(db=Depends(transaction, scope="function"), user=Depends(patient)):
    profile = get_profile(db, user["id"])
    audit(db, user["id"], "generated", "nutrition")
    target = indicators(profile)["calorie_target"]
    if not target:
        raise HTTPException(409, "Set a calorie target or complete your adult profile first.")
    diet = profile.get("diet", "omnivore")
    allergens = {a.lower().strip().rstrip("s") for a in profile.get("allergies", [])}
    eligible = [f for f in FOODS.values() if f.get("source_kind") != "survey_recipe"
                and (diet == "omnivore" or f["diet"] == "vegan" or diet == f["diet"])
                and not allergens.intersection(a.rstrip("s") for a in f["allergens"].split("|"))
                and not any(a in f["name"].lower() for a in allergens if len(a) > 2)]
    if len(eligible) < 4:
        raise HTTPException(409, "There are too few eligible foods in the catalog to create a plan.")
    groups = [[], [], [], []]
    for i, food in enumerate(eligible):
        groups[i % 4].append(food)
    output = []
    for meal, fraction, group in zip(("Breakfast", "Lunch", "Dinner", "Snack"), (.25, .30, .30, .15), groups):
        for food in group:
            grams = round(target * fraction * 100 / (len(group) * food["kcal"]))
            output.append({"meal": meal, "food": food["name"], "grams": grams,
                           "kcal": round(grams * food["kcal"] / 100), "reason": f"Fits your {diet} preference and contributes to the meal's energy target."})
    return {"target": target, "total": sum(item["kcal"] for item in output), "items": output,
            "source": "https://fdc.nal.usda.gov/"}


@router.post("/health/mood", status_code=201)
def mood(data: S.Mood, db=Depends(transaction, scope="function"), user=Depends(patient)):
    if data.day > local_day(get_profile(db, user["id"])):
        raise HTTPException(422, "Choose today or an earlier date.")
    return save(db, user, "mood", data.model_dump(mode="json"))


@router.get("/health/journal")
def journal(db=Depends(transaction, scope="function"), user=Depends(patient)):
    audit(db, user["id"], "viewed", "journal")
    return entries(db, user["id"], ["journal"])


@router.post("/health/journal", status_code=201)
def write_journal(data: S.Journal, db=Depends(transaction, scope="function"), user=Depends(patient)):
    from .education import crisis
    if data.day > local_day(get_profile(db, user["id"])):
        raise HTTPException(422, "Choose today or an earlier date.")
    result = save(db, user, "journal", data.model_dump(mode="json"))
    if crisis(data.body):
        audit(db, user["id"], "red_flag", "journal")
        result["crisis"] = True
    return result


@router.get("/health/conditions")
def list_conditions(db=Depends(transaction, scope="function"), user=Depends(patient)):
    return entries(db, user["id"], ["condition"])


@router.post("/health/conditions", status_code=201)
def add_condition(data: S.Condition, db=Depends(transaction, scope="function"), user=Depends(patient)):
    if data.diagnosed_date and data.diagnosed_date > local_day(get_profile(db, user["id"])):
        raise HTTPException(422, "Enter a diagnosis date that has already occurred.")
    return save(db, user, "condition", data.model_dump(mode="json"))


@router.patch("/health/conditions/{ident}")
def update_condition(ident: str, data: S.ConditionUpdate, db=Depends(transaction, scope="function"), user=Depends(patient)):
    cond = owned(db, user["id"], ident, "condition")
    if data.diagnosed_date and data.diagnosed_date > local_day(get_profile(db, user["id"])):
        raise HTTPException(422, "Enter a diagnosis date that has already occurred.")
    cond.update(data.model_dump(mode="json", exclude_unset=True))
    return save(db, user, "condition", payload(cond), ident)


@router.get("/health/grocery-list")
def get_grocery_list(db=Depends(transaction, scope="function"), user=Depends(patient)):
    existing = next(iter(entries(db, user["id"], ["grocery_list"])), None)
    return {"items": existing.get("items", []) if existing else []}


@router.put("/health/grocery-list")
def save_grocery_list(data: S.GroceryList, db=Depends(transaction, scope="function"), user=Depends(patient)):
    existing = next(iter(entries(db, user["id"], ["grocery_list"])), None)
    out = data.model_dump(mode="json")
    res = save(db, user, "grocery_list", out, existing and existing["id"])
    return {**res, "items": out["items"]}


@router.post("/health/reminders", status_code=201)
def add_reminder(data: S.Reminder, db=Depends(transaction, scope="function"), user=Depends(patient)):
    when = timestamp(data.when)
    clock = now()
    fields = {"title": data.title, "when": when, "category": data.category}
    if data.repeat == "once":
        if when <= clock:
            raise HTTPException(422, "Choose a future reminder time.")
    else:
        try:
            local_zone = ZoneInfo(data.timezone or zone(get_profile(db, user["id"])).key)
        except (ZoneInfoNotFoundError, ValueError):
            raise HTTPException(422, "Use a valid schedule time zone.") from None
        if datetime.fromtimestamp(when, local_zone).date() < datetime.fromtimestamp(clock, local_zone).date():
            raise HTTPException(422, "Choose today or a future start date for a repeating reminder.")
        fields.update(repeat=data.repeat, timezone=local_zone.key)
        if when <= clock:
            fields["skip_through"] = clock
    return save(db, user, "reminder", fields)


@router.post("/health/reminders/{ident}")
def reminder_action(ident: str, data: S.ReminderAction, db=Depends(transaction, scope="function"), user=Depends(patient)):
    rows = entries(db, user["id"], ["reminder", "reminder_state", "medicine", "dose"])
    current = next((item for item in schedule(db, user, rows, appointments(db, user), get_profile(db, user["id"])) if item["id"] == ident), None)
    if not current:
        raise HTTPException(404, "Reminder unavailable.")
    if data.action == "snooze" and not current["can_snooze"]:
        raise HTTPException(409, "A due reminder can be snoozed once.")
    prior = next((item for item in rows if item["kind"] == "reminder_state" and item["source"] == ident), None)
    return save(db, user, "reminder_state", {"source": ident, "dismissed": data.action == "dismiss",
                                              "snoozed_until": now() + 900 if data.action == "snooze" else None},
                prior and prior["id"])


@router.delete("/health/record/{ident}")
def delete_record(ident: str, db=Depends(transaction, scope="function"), user=Depends(patient)):
    item = owned(db, user["id"], ident)
    kind = item["kind"]
    if kind not in DELETABLE or (kind == "prescription" and item.get("clinician")):
        raise HTTPException(409, "This record cannot be removed here.")
    linked = []
    if kind == "document":
        original = db.execute("SELECT storage_path FROM documents WHERE id=?", (ident,)).fetchone()
        if original and original["storage_path"]:
            storage.delete_object(original["storage_path"])
        linked = [row["id"] for row in entries(db, user["id"], ["lab", "prescription"]) if row.get("document") == ident]
        linked.append(reviewed_reports.index_id(user["id"], ident))
    if kind == "medicine":
        linked = [row["id"] for row in entries(db, user["id"], ["dose", "dose_event"]) if row.get("medicine") == ident]
        linked.extend(row["id"] for row in entries(db, user["id"], ["reminder_state"])
                      if row.get("source", "").startswith((f"dose.{ident}.", f"refill.{ident}.")))
    if kind == "reminder":
        linked.extend(row["id"] for row in entries(db, user["id"], ["reminder_state"])
                      if (row.get("source") == ident or row.get("source", "").startswith(f"repeat.{ident}.")))
    targets = {ident, *linked}
    if kind in ("document", "prescription"):
        for medicine_row in entries(db, user["id"], ["medicine"]):
            if medicine_row.get("prescription") in targets:
                put(db, user["id"], "medicine", {**payload(medicine_row), "prescription": None}, medicine_row["id"])
    linked.extend(row["id"] for row in entries(db, user["id"], ["note"]) if row.get("record") in targets)
    db.executemany("DELETE FROM entries WHERE id=? AND owner=?", [(value, user["id"]) for value in [ident, *linked]])
    if kind == "fitness" and item.get("metric") == "weight":
        profile = get_profile(db, user["id"])
        if profile.get("id") and profile.get("weight") == item["value"]:
            remaining = [row for row in entries(db, user["id"], ["fitness"]) if row.get("metric") == "weight"]
            latest = max(remaining, key=lambda row: (row["day"], row["created"]), default=None)
            if not latest or (latest["day"] <= item["day"] and latest["value"] != item["value"]):
                fields = payload(profile)
                fields.update(weight=latest["value"] if latest else None, version=profile.get("version", 1) + 1)
                save(db, user, "profile", fields, profile["id"])
    audit(db, user["id"], "deleted", kind)
    return {"ok": True}


@router.post("/health/devices", status_code=201)
def register_device(data: S.DeviceRegister, db=Depends(transaction, scope="function"), user=Depends(patient)):
    existing = next((d for d in entries(db, user["id"], ["device"]) if d.get("device_id") == data.device_id), None)
    if existing and existing.get("revoked"):
        raise HTTPException(409, "This device was revoked. Pair it as a new device to sync again.")
    payload_data = {**data.model_dump(mode="json"), "revoked": False, "last_sync": existing.get("last_sync") if existing else None}
    res = save(db, user, "device", payload_data, existing and existing["id"])
    return {**res, **payload_data}


@router.get("/health/devices")
def list_devices(db=Depends(transaction, scope="function"), user=Depends(patient)):
    return [d for d in entries(db, user["id"], ["device"]) if not d.get("revoked")]


@router.delete("/health/devices/{device_id}")
def revoke_device(device_id: str, db=Depends(transaction, scope="function"), user=Depends(patient)):
    existing = next((d for d in entries(db, user["id"], ["device"]) if d.get("device_id") == device_id and not d.get("revoked")), None)
    if not existing:
        raise HTTPException(404, "Device unavailable.")
    existing["revoked"] = True
    save(db, user, "device", payload(existing), existing["id"])
    audit(db, user["id"], "revoked_device", "fitness")
    return {"ok": True}


@router.post("/health/sync/fitness")
def sync_fitness(data: S.FitnessSyncBatch, db=Depends(transaction, scope="function"), user=Depends(patient)):
    owner = user["id"]
    devices = {d["device_id"]: d for d in entries(db, owner, ["device"]) if not d.get("revoked")}
    aggregates, legacy_keys, histories = {}, defaultdict(set), {}
    for item in entries(db, owner, ["fitness"]):
        scope = item["day"], item["metric"], item.get("source")
        current = aggregates.get(scope)
        if not current or (item.get("synced_at") or item["created"]) > (current.get("synced_at") or current["created"]):
            aggregates[scope] = item
        if item.get("device_id") and item.get("idempotency_key"):
            legacy_keys[scope].add(fingerprint(item["device_id"], item["idempotency_key"]))
    today = local_day(get_profile(db, owner))
    accepted, deduplicated = 0, 0
    synced_at = now()
    for rec in data.records:
        if rec.device_id not in devices:
            raise HTTPException(403, "Device is not authorized for this account.")
        if rec.day > today:
            raise HTTPException(422, "Cannot sync future fitness dates.")
        scope = rec.day.isoformat(), rec.metric, rec.source
        ident = history_id(owner, scope)
        if scope not in histories:
            stored = db.execute("SELECT * FROM entries WHERE id=?", (ident,)).fetchone()
            if stored and (stored["owner"] != owner or stored["kind"] != HISTORY_KIND):
                raise HTTPException(409, "Fitness sync history could not be updated.")
            stored_keys = unpack(stored).get("keys", []) if stored else []
            # Carry the old current-key marker forward across the first update.
            histories[scope] = list(dict.fromkeys([*sorted(legacy_keys[scope]), *stored_keys]))
        keys = histories[scope]
        token = fingerprint(rec.device_id, rec.idempotency_key)
        if token in keys:
            deduplicated += 1
            continue
        # Keep all keys seen in this request in memory, even when disk retention trims.
        keys.append(token)
        match = aggregates.get(scope)
        entry_payload = {
            "metric": rec.metric,
            "value": rec.value,
            "unit": rec.unit,
            "day": scope[0],
            "detail": f"Synced via {rec.source}",
            "source": rec.source,
            "device_id": rec.device_id,
            "timezone": rec.timezone,
            "synced_at": synced_at,
        }
        saved = save(db, user, "fitness", entry_payload, match and match["id"])
        aggregates[scope] = {**entry_payload, **saved}
        put(db, owner, HISTORY_KIND, {"keys": remember_key(keys[:-1], token)}, ident)
        accepted += 1
    for dev_id in {r.device_id for r in data.records}:
        dev = devices[dev_id]
        dev["last_sync"] = synced_at
        save(db, user, "device", payload(dev), dev["id"])
    return {"accepted": accepted, "deduplicated": deduplicated, "synced_at": synced_at}


@router.get("/health/sync/status")
def sync_status(db=Depends(transaction, scope="function"), user=Depends(patient)):
    devices = [d for d in entries(db, user["id"], ["device"]) if not d.get("revoked")]
    synced = [f for f in entries(db, user["id"], ["fitness"]) if f.get("source")]
    last_sync = max((d.get("last_sync") or 0 for d in devices), default=None)
    return {"device_count": len(devices), "last_sync": last_sync, "synced_records": len(synced), "devices": devices}


@router.get("/health/analytics/trends")
def analytics_trends(db=Depends(transaction, scope="function"), user=Depends(patient)):
    rows = entries(db, user["id"], ["vital", "fitness"])
    return trend_summary(rows, local_day(get_profile(db, user["id"])))


@router.get("/health/wellness/summary")
def wellness_summary(db=Depends(transaction, scope="function"), user=Depends(patient)):
    moods = entries(db, user["id"], ["mood"])
    today = local_day(get_profile(db, user["id"]))
    cutoff, end = (today - timedelta(days=6)).isoformat(), today.isoformat()
    days = defaultdict(list)
    for item in moods:
        if cutoff <= item.get("day", "") <= end:
            days[item["day"]].append(item)
    count = len(days)
    if not count:
        return {"days_logged": 0, "avg_mood": None, "avg_stress": None,
                "pattern": "Log check-ins on at least 3 different days to see a weekly pattern."}
    def average(key):
        return round(sum(sum(item[key] for item in rows) / len(rows) for rows in days.values()) / count, 2)
    avg_mood, avg_stress = average("mood"), average("stress")
    if count < 3:
        pattern = "Log check-ins on at least 3 different days to see a weekly pattern."
    elif avg_mood >= 3.8 and avg_stress <= 2.5:
        pattern = "Your logged days averaged steady mood and lower stress."
    elif avg_stress >= 3.5:
        pattern = "Your logged days had higher average stress."
    else:
        pattern = "The average reflects your recent logged days."
    return {"days_logged": count, "avg_mood": avg_mood, "avg_stress": avg_stress, "pattern": pattern}
