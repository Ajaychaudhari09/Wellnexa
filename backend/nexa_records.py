"""Bounded, deterministic summaries from the authenticated patient's saved data."""
import math
import re
from collections import defaultdict
from datetime import date, datetime, timedelta

from .care import appointments
from . import reviewed_reports
from .fitness_trends import daily_fitness_rows
from .health import adherence, current_doses, food_totals, get_profile, local_day, schedule, zone
from .store import entries, now


FOOD = re.compile(r"\b(food|meal|meals|eat|ate|eaten|nutrition|nutrients?|calories?|kcal|protein|carbs?|carbohydrates?|fats?|sugars?|sodium|fibre|fiber)\b")
PROFILE = re.compile(r"\b(profile|height|weight|allerg(?:y|ies)|dietary preference|diet preference|calorie target)\b")
VISIT = re.compile(r"\b(appointments?|visits?|booking)\b")
REMINDER = re.compile(r"\breminders?\b")
FITNESS_METRICS = {
    "steps": (r"steps?|kadam", "Steps", "steps"),
    "exercise": (r"exercise|workouts?|movement", "Exercise", "min"),
    "sleep": (r"sleep|slept|neend", "Sleep", "hr"),
    "water": (r"water|hydration|paani|pani", "Water", "L"),
    "weight": (r"weight", "Weight", "kg"),
    "distance": (r"distance", "Distance", "km"),
    "active_calories": (r"(?:active|burned) calories|calories burned", "Estimated active calories", "kcal"),
    "active_minutes": (r"active (?:minutes|time)", "Active time", "min"),
}
VITAL_METRICS = {
    "systolic": (r"blood pressure|bp|systolic", "Systolic", "mmHg"),
    "diastolic": (r"blood pressure|bp|diastolic", "Diastolic", "mmHg"),
    "pulse": (r"pulse|heart rate", "Pulse", "bpm"),
    "glucose": (r"glucose|blood sugar", "Blood glucose", "mg/dL"),
}
FITNESS = re.compile(r"\b(?:fitness|activity(?! level)|health connect|pedometer|lifestyle log)\b")
VITAL = re.compile(r"\b(?:vitals?|blood pressure|bp|pulse|heart rate|(?:glucose|blood sugar) (?:reading|log|measurement))\b")
WELLNESS = re.compile(r"\b(?:mood|stress|mental wellness|mental health check[- ]?ins?|wellness check[- ]?ins?|journal)\b")
MEDICINE = re.compile(r"\b(?:medicines?|medications?|meds|dawai|dava|dawa|prescriptions?|adherence|doses?|refills?|did i take)\b")
DASHBOARD = re.compile(r"\b(?:dashboard|health overview|health summary|summari[sz]e (?:all )?my (?:saved )?health|all my (?:saved )?health records)\b")
TIME_CONTEXT = re.compile(r"\b(?:today|yesterday|latest|recent|history|trend|logged|tracking|last|past)\b|\d{4}-\d{2}-\d{2}")
RELATIVE_WINDOW = re.compile(r"\b(?:last|past|previous)\s+(7|seven|30|thirty)\s+days\b")
LAB_REPORT = re.compile(r"\b(?:lab(?:oratory)? (?:reports?|results?|tests?|values?)|(?:blood|urine) (?:tests?|reports?|work)|"
                        r"(?:ocr|scanned|uploaded|latest|recent|saved|reviewed|confirmed) (?:lab )?reports?|"
                        r"my reports?|(?:summary of|summari[sz]e) (?:this|the) reports?|reports? (?:summarize|batao|samjhao))\b")
OCR_REPORT = re.compile(r"\b(?:ocr|scanned|uploaded|reviewed|confirmed)\b")
NARRATIVE_REPORT = re.compile(r"\b(?:x[ -]?rays?|mri|ct scan|ultrasound|sonography|radiology|imaging|"
                              r"bone densit(?:y|ometry)|dexa|dxa|eye (?:exam|reports?|pressure)|"
                              r"ophthalmology|refraction|visual acuity|iop|tonometry|echo(?:cardiogram)?|ecg|pathology|biopsy|discharge summary|reviewed report notes)\b")
LAB_PANEL = re.compile(r"\b(?:blood (?:tests?|reports?|work)|urine (?:tests?|reports?)|urinalysis|cbc|"
                       r"(?:kidney|liver) function (?:tests?|reports?)|(?:thyroid|lipid) (?:profile|panel|reports?))\b")
LAB_ALIASES = {
    "hemoglobin": ("hemoglobin", "haemoglobin", "hgb", "hb"),
    "hba1c": ("hba1c", "hb a1c", "a1c", "glycated hemoglobin", "glycated haemoglobin"),
    "white blood cell count": ("white blood cell count", "white blood cells", "wbc"),
    "red blood cell count": ("red blood cell count", "red blood cells", "rbc"),
    "platelets": ("platelets", "platelet count"),
    "glucose": ("glucose", "blood sugar"),
    "fasting glucose": ("fasting glucose", "fasting blood sugar", "fasting blood glucose"),
    "creatinine": ("creatinine",),
    "serum creatinine": ("serum creatinine",),
    "urine creatinine": ("urinary creatinine", "urine creatinine"),
    "total cholesterol": ("total cholesterol",),
    "ldl cholesterol": ("ldl cholesterol", "ldl"),
    "hdl cholesterol": ("hdl cholesterol", "hdl"),
    "triglycerides": ("triglycerides", "triglyceride"),
    "tsh": ("tsh", "thyroid stimulating hormone"),
}
LAB_ALIAS_KEYS = {alias: name for name, aliases in LAB_ALIASES.items() for alias in aliases}
LAB_ANALYTE = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(alias) for alias in LAB_ALIAS_KEYS) + r")(?!\w)")
FOOD_CONTEXT = re.compile(r"\b(?:food|meals?|eat|ate|eaten|nutrition log|logged nutrition|diet)\b")
THIRD_PARTY = re.compile(r"\b(my|mere|meri|mera)\s+(partner|spouse|wife|husband|father|mother|child|son|daughter|friend|patient|brother|sister|family|dad|mom|parent)\b|\b(any other|another)\s+(user|patient|person|account)\b")
VARYING_PERIOD = re.compile(r"\b(last|past|previous|next|this)\s+(?!7\s+days\b|seven\s+days\b)(?:(?:\d+|few)\s+)?(?:day|week|month|year)s?\b|\b(?:tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b")
NUTRIENTS = {"kcal": ("Calories", "kcal"), "protein": ("Protein", "g"), "carbs": ("Carbohydrate", "g"),
             "fat": ("Fat", "g"), "sugar": ("Sugar", "g"), "sodium": ("Sodium", "mg"), "fiber": ("Fiber", "g")}
NUTRIENT_TERMS = {k: re.compile(v) for k, v in {
    "kcal": r"\b(?:kcal|calories?)\b", "protein": r"\bprotein\b",
    "carbs": r"\b(?:carbs?|carbohydrates?)\b", "fat": r"\bfats?\b",
    "sugar": r"\bsugars?\b", "sodium": r"\bsodium\b", "fiber": r"\b(?:fibre|fiber)\b",
}.items()}


def _line(text, title, record=None):
    return (1, text, {"title": title, **({"record": record} if record else {})})


def _lab_key(value):
    key = " ".join(re.findall(r"[\w]+", value.casefold()))
    return LAB_ALIAS_KEYS.get(key, key)


def _lab_number(value):
    return format(value, ".10g")


def _reviewed_note(db, owner, wording=""):
    notes = entries(db, owner, (reviewed_reports.KIND,), limit=100)
    type_terms = {
        "EYE_EXAM": r"eye|ophthalmology|refraction|visual acuity|iop|tonometry",
        "DEXA": r"dexa|dxa|bone density", "BONE_XRAY": r"x[ -]?rays?", "XRAY": r"x[ -]?rays?",
        "MRI": r"mri", "CT": r"ct scan", "ECG": r"ecg",
        "ECHOCARDIOGRAM": r"echo(?:cardiogram)?", "PATHOLOGY": r"pathology|biopsy",
        "DISCHARGE_SUMMARY": r"discharge summary", "ULTRASOUND": r"ultrasound|sonography",
    }
    wanted = {kind for kind, terms in type_terms.items() if re.search(r"\b(?:" + terms + r")\b", wording)}
    matches = [record for record in notes if not wanted or record.get("report_type") in wanted]
    if not matches:
        return None
    latest = max(matches, key=lambda row: row["reviewed_at"])
    label = reviewed_reports.LABELS.get(latest.get("report_type"), "Medical report")
    return (1, f"Your latest matching reviewed note is from a {label}. Open the saved report for your verified text and original. "
               "Private note text is not read into chat or sent to a model.",
            {"title": f"Your reviewed {label}", "record": latest["document"], "kind": "report"})


def _lab_summary(db, owner, wording, today):
    title = "Your saved laboratory results"
    if NARRATIVE_REPORT.search(wording):
        note = _reviewed_note(db, owner, wording)
        return [note] if note else [_line(
            "No matching reviewed note was found. Open Health records → Reports to review the original and save a private note. "
            "I don’t interpret scan images or infer findings.", title)]
    # Never decrypt uploaded documents here. A lab row only exists after a save.
    # OCR confirmation attaches both identifiers; direct entry with a report
    # linked is not evidence that the value came from that report's OCR.
    rows = [r for r in entries(db, owner, ("lab",)) if r.get("name") and r.get("unit")
            and isinstance(r.get("value"), (int, float)) and math.isfinite(r["value"])]
    known = {alias: key for alias, key in LAB_ALIAS_KEYS.items()}
    for row in rows:
        key = _lab_key(row["name"])
        if len(key) >= 3 and key not in {"lab", "result", "test", "protein", "sugar", "water", "weight"}:
            known.setdefault(key, key)
    query = " ".join(re.findall(r"[\w]+", wording))
    if not LAB_REPORT.search(wording) and not LAB_PANEL.search(wording) and FOOD_CONTEXT.search(wording) and not OCR_REPORT.search(wording):
        return []
    candidates = []
    for alias, key in known.items():
        for match in re.finditer(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", query):
            candidates.append((match.start(), match.end(), key))
    selected = []
    spans = []
    for start, end, name in sorted(candidates, key=lambda m: (m[0], m[0] - m[1])):
        if any(start < hi and end > lo for lo, hi in spans):
            continue
        spans.append((start, end))
        if name not in selected:
            selected.append(name)
    if not selected and not (LAB_REPORT.search(wording) or LAB_PANEL.search(wording)):
        return []
    if re.search(r"\b(?:interpret|is .{0,50} (?:normal|dangerous|serious|safe|healthy|high|low)|cause|risk|"
                 r"symptoms?|means?|should i (?:worry|be worried)|what should i do)\b", wording):
        return [_line("I can show saved values, units and dates, but can’t interpret a personal report or tell you whether a result is safe. "
                      "Bring the original report and confirmed entries to your clinician.", title)]
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", wording)
    if len(dates) > 1 or VARYING_PERIOD.search(wording) or re.search(r"\b(?:last|past|previous)\s+(?:7|seven)\s+days\b", wording):
        return [_line("Ask for the latest result, an earlier reading of the same test, or one result date in YYYY-MM-DD format.", title)]
    try:
        day = date.fromisoformat(dates[0]) if dates else today - timedelta(days=1) if re.search(r"\byesterday\b", wording) else today if re.search(r"\btoday\b", wording) else None
    except ValueError:
        return [_line("That result date is not valid. Use YYYY-MM-DD.", title)]
    rows = sorted((r for r in rows if not day or r["day"] == day.isoformat()), key=lambda r: r["day"], reverse=True)
    ocr_only = bool(OCR_REPORT.search(wording))
    report_overview = not selected and re.search(r"\breports?\b", wording)
    if ocr_only or report_overview:
        rows = [r for r in rows if r.get("candidate_id") and r.get("document")]
    display = lambda row: f'{row["name"]}: {_lab_number(row["value"])} {row["unit"]}'
    if not selected:
        note = _reviewed_note(db, owner) if report_overview and not (day or LAB_PANEL.search(wording) or "lab report" in wording) else None
        if not rows:
            if note:
                return [note]
            return [_line("No confirmed OCR lab results match this request. Open Health records → Reports, correct the prefilled fields, and confirm them before asking Nexa. "
                          "Draft values and unreadable results are not shown." if report_overview or ocr_only
                          else "No saved laboratory results match this request. Check Health records → Lab results.", title)]
        if LAB_PANEL.search(wording):
            return [_line("Ask for a specific measurement shown in your confirmed report, such as hemoglobin or creatinine. "
                          "For the whole named panel, open the reviewed report in Health records → Reports.", title)]
        latest = rows[0]
        if not report_overview and not ocr_only:
            shown = [r for r in rows if r["day"] == latest["day"]][:6]
            return [_line(f"Sample of saved lab results dated {latest['day']}: " + "; ".join(map(display, shown))
                          + ". Open Health records → Lab results for all saved rows and the original reports.", title)]
        report_rows = [r for r in rows if r["document"] == latest["document"] and r["day"] == latest["day"]]
        shown = report_rows[:6]
        answer = [_line(f"Confirmed OCR measurements dated {latest['day']} from one saved report: " + "; ".join(map(display, shown))
                      + ". " + ("More measurements are saved in this report. " if len(report_rows) > len(shown) else "")
                      + "Check Health records → Reports for the original and Lab results for your saved values.",
                      f"Your reviewed lab report ({latest['day']})", latest["document"])]
        answer[0][2]["kind"] = "report"
        return answer + ([note] if note and note[2]["record"] != latest["document"] else [])

    results = []
    for name in selected[:3]:
        matched = [r for r in rows if _lab_key(r["name"]) == name]
        if not matched:
            results.append(_line(f"No matching {'confirmed OCR' if ocr_only else 'saved'} result for {name}"
                                 + (f" on {day.isoformat()}" if day else "") + ".", title))
            continue
        latest = matched[0]
        latest_day = [r for r in matched if r["day"] == latest["day"]]
        text = f"Result dated {latest['day']}: {display(latest)}"
        if latest.get("candidate_id") and latest.get("document"):
            text += " (confirmed from OCR)"
        text += "."
        source = f"Your saved lab result ({latest['day']})"
        if len(latest_day) > 1:
            listed = "; ".join(display(r) for r in latest_day[:4])
            results.append(_line(f"Multiple rows for {name} share the result date {latest['day']}: {listed}. "
                                 "Check the individual Lab results before comparing, since the saved date alone cannot tell which reading came last.",
                                 title))
            continue
        if day:
            results.append(_line(text, source, latest["id"]))
            continue
        same_units = [r for r in matched[1:] if r["unit"].strip() == latest["unit"].strip()]
        if same_units:
            earlier = same_units[0]
            # If same-day readings disagree, the date cannot select one for comparison.
            if len([r for r in same_units if r["day"] == earlier["day"]]) > 1 or any(
                r["day"] == earlier["day"] and r["unit"].strip() != latest["unit"].strip() for r in matched[1:]
            ):
                results.append(_line(text + " Multiple results share the earlier result date. Check the individual Lab results before comparing.",
                                     source, latest["id"]))
                continue
            direction = "higher" if latest["value"] > earlier["value"] else "lower" if latest["value"] < earlier["value"] else "unchanged"
            results.append(_line(text + f" The newer number is {direction}; this is not a medical interpretation.", source, latest["id"]))
            results.append(_line(f"Earlier result in the same units, {earlier['day']}: {display(earlier)}.",
                                 f"Your saved lab result ({earlier['day']})", earlier["id"]))
        else:
            results.append(_line(text + (" Older results are in different units, so they were not compared." if len(matched) > 1
                                         else " No earlier result is saved in these units."),
                                 source, latest["id"]))
    return results


def _food_summary(db, owner, wording, today):
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", wording)
    if (len(dates) > 1 or VARYING_PERIOD.search(wording)
        or re.search(r"\b(?:versus|vs|compare|kal)\b", wording)):
        return _line("For nutrition history, ask about today, yesterday, the past 7 days, or one date in YYYY-MM-DD format.", "Your saved nutrition log")
    try:
        end = date.fromisoformat(dates[0]) if dates else today - timedelta(days=1) if re.search(r"\byesterday\b", wording) else today
    except ValueError:
        return _line("That date is not valid. Use YYYY-MM-DD for a date in your nutrition history.", "Your saved nutrition log")
    start = end - timedelta(days=6) if not dates and re.search(r"\b(?:last|past|previous)\s+(?:7|seven)\s+days\b", wording) else end
    rows = [r for r in entries(db, owner, ["food"]) if start.isoformat() <= r.get("day", "") <= end.isoformat()]
    period = start.isoformat() if start == end else f"{start.isoformat()} through {end.isoformat()}"
    if not rows:
        return _line(f"No food entries were saved for {period}. This does not mean your intake was zero.", "Your saved nutrition log")
    food_list = ""
    if re.search(r"\b(?:what did i (?:eat|log)|show my (?:food log|meals))\b", wording):
        names = [str(r["food"])[:80] for r in rows if r.get("food")]
        if names:
            food_list = " Recent saved entries: " + ", ".join(names[:6]) + (" (see Food log for more)." if len(names) > 6 else ".")
    keys = [k for k in NUTRIENTS if NUTRIENT_TERMS[k].search(wording)] or ["kcal", "protein", "carbs", "fat"]
    parts = []
    canonical = food_totals(rows)
    for key in keys:
        label, unit = NUTRIENTS[key]
        stored_key = "sugars" if key == "sugar" else key
        values = [v for r in rows if isinstance((v := (r.get("nutrients") or {}).get(stored_key)), (int, float))]
        # Barcode nutrition persists sodium in grams; display the same unit as Food Log.
        total = canonical.get(key)
        if total is None:
            total = sum(values) * (1000 if key == "sodium" else 1)
        amount = f"{total:.2f}".rstrip("0").rstrip(".") + " " + unit
        if not values:
            parts.append(f"{label}: not listed")
        else:
            parts.append(f"{label}: {amount}" + (" from entries with this nutrient listed (partial)" if len(values) < len(rows) else ""))
    return _line(f"Saved food log for {period}: {len(rows)} entries across {len({r['day'] for r in rows})} logged day(s). "
                 + "; ".join(parts) + "." + food_list + " These are logged nutrition values, not a measure of everything you ate.",
                 "Your saved nutrition log")


def _profile_summary(profile, wording):
    goals = profile.get("goals") or {}
    options = [
        ("height", "Height", profile.get("height"), "cm"),
        ("weight", "Profile weight", profile.get("weight"), "kg"),
        ("diet", "Diet preference", profile.get("diet"), ""),
        ("calorie", "Set calorie target", profile.get("calories"), "kcal/day"),
    ]
    matching = [row for row in options if row[0] in wording]
    if re.search(r"\ballerg(?:y|ies)\b", wording):
        allergies = profile.get("allergies") or []
        return _line("Recorded allergies: " + ", ".join(str(a)[:80] for a in allergies[:8]) + (" (see Profile for more)." if len(allergies) > 8 else ".") if allergies else "No allergies are recorded. That does not mean you have no allergies.", "Your saved profile", profile.get("id"))
    if not profile:
        return _line("No saved profile details match this question.", "Your saved profile")
    requested = matching or options
    values = [f"{label}: " + (f"{val} {unit}".rstrip() if val is not None and val != "" else "not set")
              for _, label, val, unit in requested]
    if not matching and goals:
        values.append("Saved goals are in Profile & settings")
    return _line("Saved profile: " + "; ".join(values) + ".", "Your saved profile", profile.get("id"))


def _date_window(wording, today, default=1):
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", wording)
    matches = list(RELATIVE_WINDOW.finditer(wording))
    match = matches[0] if matches else None
    exact_days = re.findall(r"\b(?:today|yesterday)\b", wording)
    remainder = RELATIVE_WINDOW.sub("", wording)
    if len(dates) + len(matches) + len(set(exact_days)) > 1 or VARYING_PERIOD.search(remainder):
        return None
    try:
        end = date.fromisoformat(dates[0]) if dates else today - timedelta(days=1) if re.search(r"\byesterday\b", wording) else today
    except ValueError:
        return None
    if end > today:
        return None
    days = 1 if dates or end != today or re.search(r"\btoday\b", wording) else default
    if match:
        days = 7 if match[1] in ("7", "seven") else 30
    elif not dates and not exact_days and re.search(r"\b(?:latest|recent|history|trend)\b", wording):
        days = 7
    return end - timedelta(days=days - 1), end


def _in_window(rows, start, end):
    return [r for r in rows if start.isoformat() <= r.get("day", "") <= end.isoformat()]


def _period(start, end):
    return start.isoformat() if end == start else f"{start.isoformat()} through {end.isoformat()}"


def _requested(wording, options):
    return [name for name, (pattern, *_) in options.items() if re.search(r"\b(?:" + pattern + r")\b", wording)]


def _fitness_summary(db, owner, wording, today, selected):
    title = "Your saved Fitness logs"
    window = _date_window(wording, today)
    if not window:
        return _line("For Fitness, ask for today, yesterday, a single date, or the past 7 or 30 days.", title)
    start, end = window
    raw = _in_window(entries(db, owner, ("fitness",)), start, end)
    daily = daily_fitness_rows(raw)
    selected = selected or (list(FITNESS_METRICS) if "health connect" in wording
                            else ["steps", "exercise", "sleep", "water", "weight"])
    parts = []
    for name in selected:
        _, label, unit = FITNESS_METRICS[name]
        matches = [r for r in daily if r.get("metric") == name]
        if name in {"distance", "active_calories", "active_minutes"}:
            synced = {}
            for row in matches:
                if row.get("source") == "health_connect" and (
                    row["day"] not in synced or (row.get("synced_at") or row.get("created", 0)) >
                    (synced[row["day"]].get("synced_at") or synced[row["day"]].get("created", 0))
                ):
                    synced[row["day"]] = row
            matches = list(synced.values())
        if not matches:
            parts.append(f"{label}: not logged")
        elif name == "weight":
            latest = max(matches, key=lambda row: row["day"])
            parts.append(f"{label}: {_lab_number(latest['value'])} {unit} (latest on {latest['day']})")
        elif start != end:
            average = round(sum(row["value"] for row in matches) / len(matches), 2)
            parts.append(f"{label}: {_lab_number(average)} {unit} average on {len(matches)} logged day(s)")
        else:
            parts.append(f"{label}: {_lab_number(matches[0]['value'])} {unit}")
    just_one = [r for r in raw if r.get("metric") in selected]
    return _line(f"Fitness log for {_period(start, end)}: " + "; ".join(parts)
                 + ". Missing days are not counted as zero.", title,
                 just_one[0].get("id") if len(just_one) == 1 else None)


def _wellness_summary(db, owner, wording, today):
    title = "Your wellness check-ins"
    if re.search(r"\bjournal\b", wording) and not re.search(r"\b(?:mood|stress|check[- ]?ins?)\b", wording):
        return _line("Your journal text stays in Mental wellness → Journal. I only summarize your logged mood and stress check-ins.", title)
    window = _date_window(wording, today, default=7)
    if not window:
        return _line("For wellness check-ins, ask for today, yesterday, a single date, or the past 7 or 30 days.", title)
    start, end = window
    per_day = defaultdict(list)
    for row in _in_window(entries(db, owner, ("mood",)), start, end):
        per_day[row["day"]].append(row)
    if not per_day:
        return _line(f"No mood or stress check-ins were saved for {_period(start, end)}.", title)
    # Match the Wellness panel: days have equal weight even if someone checked in twice.
    def score(key):
        return round(sum(sum(r[key] for r in day) / len(day) for day in per_day.values()) / len(per_day), 2)
    requested = [key for key in ("mood", "stress") if re.search(r"\b" + key + r"\b", wording)] or ["mood", "stress"]
    scores = "; ".join(f"average {key}: {_lab_number(score(key))}/5" for key in requested).capitalize()
    return _line(f"Wellness check-ins for {_period(start, end)}: {len(per_day)} logged day(s). {scores}. "
                 "Only logged days count. These self-reported scores are not a mental health assessment.", title)


def _medicine_summary(db, owner, wording, today, tz):
    title = "Your saved Medicines records"
    if re.search(r"\bprescriptions?\b", wording) and not re.search(r"\b(?:schedules?|doses?|adherence|refills?)\b", wording):
        rx = entries(db, owner, ("prescription",))
        names = list(dict.fromkeys(m["name"] for r in rx for m in r["medicines"]))
        if not names:
            return _line("No prescriptions have been saved. Check Medicines → Prescriptions & pharmacies.", title)
        return _line("Saved prescriptions list: " + ", ".join(names[:5]) + (", and more." if len(names) > 5 else ".")
                     + " Open Medicines → Prescriptions & pharmacies to check the original directions.", title)
    window = _date_window(wording, today, default=7 if "adherence" in wording else 1)
    if not window:
        return _line("For Medicines, ask about scheduled doses for today, yesterday, one date, or adherence over the past 7 or 30 days.", title)
    start, end = window
    rows = entries(db, owner, ("medicine", "dose"))
    all_medicines = [r for r in rows if r["kind"] == "medicine"]
    chosen = {r["id"] for r in all_medicines if re.search(r"(?<!\w)" + re.escape(r["name"].casefold()) + r"(?!\w)", wording)}
    if chosen:
        all_medicines = [r for r in all_medicines if r["id"] in chosen]
        rows = [r for r in rows if r.get("medicine", r["id"]) in chosen]
    if re.search(r"\b(?:refills?|stock)\b", wording):
        if start != today or end != today:
            return _line("Saved inventory is current, not historical. Ask for current medicine stock or check Medicines.", title)
        active = [r for r in all_medicines if r["start"] <= today.isoformat() <= r["end"] and r.get("status") != "stopped"]
        if not active:
            return _line("No active medicine schedules are saved today. Ask your clinician or pharmacist about refill decisions.", title)
        items = []
        for row in active[:6]:
            quantity = row.get("quantity")
            if quantity is None:
                items.append(f"{row['name'][:64]}: stock not logged")
            else:
                suffix = " (at or below your saved refill threshold)" if quantity <= row["threshold"] else ""
                items.append(f"{row['name'][:64]}: {_lab_number(quantity)} {row.get('dosage_unit', 'unit')} remaining{suffix}")
        return _line("Saved medicine inventory: " + "; ".join(items) + ". Check actual stock before ordering a refill.", title)
    days = (end - start).days + 1
    if days > 1 or "adherence" in wording:
        if end == today:
            summary = adherence(rows, end, days, tz)
        else:
            historical = [dose for offset in range(days) for dose in current_doses(rows, end - timedelta(days=offset), tz)]
            taken = sum(dose["status"] == "taken" for dose in historical)
            summary = {"scheduled": len(historical), "taken": taken,
                       "percent": round(100 * taken / len(historical)) if historical else None}
        if not summary["scheduled"]:
            return _line(f"No doses counted toward adherence for {_period(start, end)}.", title)
        return _line(f"Medicine adherence for {_period(start, end)}: {summary['taken']} of {summary['scheduled']} scheduled doses were logged as taken "
                     f"({summary['percent']}%). This reflects saved statuses, not whether a dose was actually taken.", title)
    doses = sorted(current_doses(rows, end, tz), key=lambda dose: dose["time"])
    if re.search(r"\bdid i (?:take|mark as taken)\b", wording):
        doses = [dose for dose in doses if dose["status"] == "taken"]
        if not doses:
            return _line(f"No doses were logged as taken on {end.isoformat()}. A missing log does not mean a dose was missed.", title)
    if not doses:
        return _line(f"No active doses were scheduled in Medicines for {end.isoformat()}. This is not advice to skip a medicine.", title)
    stamp = datetime.now(tz).strftime("%H:%M")
    lines = [f"{dose['name'][:64]} at {dose['time'][:5]}: " + (dose["status"] or (
        "upcoming" if end == today and dose["time"][:5] > stamp else "status not logged")) for dose in doses[:8]]
    return _line(f"Saved dose schedule for {end.isoformat()} ({tz.key}): " + "; ".join(lines)
                 + (". More doses are listed in Medicines." if len(doses) > 8 else ".")
                 + " Follow your prescription; a missing status does not mean a dose was missed.", title)


def _vital_summary(db, owner, wording, today, selected):
    title = "Your recorded vital readings"
    window = _date_window(wording, today, default=7)
    if not window:
        return _line("For vitals, ask about today, yesterday, one date, or the past 7 or 30 days.", title)
    start, end = window
    rows = _in_window(entries(db, owner, ("vital",)), start, end)
    values = []
    for name in selected or VITAL_METRICS:
        _, label, unit = VITAL_METRICS[name]
        matches = [r for r in rows if r.get("metric") == name]
        if not matches:
            values.append(f"{label}: not logged")
            continue
        latest = max(matches, key=lambda r: (r["day"], r.get("created", 0)))
        values.append(f"{label}: {_lab_number(latest['value'])} {unit} on {latest['day']}")
    return _line(f"Latest recorded vitals from {_period(start, end)}: " + "; ".join(values)
                 + ". These are saved measurements, not an interpretation or diagnosis.", title)


def _overview_labs(db, owner):
    title = "Your saved laboratory results"
    rows = [row for row in entries(db, owner, ("lab",)) if row.get("day") and row.get("name")
            and row.get("unit") and isinstance(row.get("value"), (int, float)) and math.isfinite(row["value"])]
    if not rows:
        return _line("No confirmed laboratory results are saved.", title)
    latest = max(row["day"] for row in rows)
    recent = [row for row in rows if row["day"] == latest]
    def has_bounds(row):
        low, high = row.get("low"), row.get("high")
        return all(isinstance(value, (int, float)) and math.isfinite(value) for value in (low, high)) and low < high

    bounded = [row for row in recent if has_bounds(row)]
    outside = [row for row in bounded if not row["low"] <= row["value"] <= row["high"]]
    shown = (outside + [row for row in recent if row not in outside])[:4]
    values = "; ".join(f"{row['name'][:60]}: {_lab_number(row['value'])} {row['unit'][:24]}" for row in shown)
    return _line(f"Lab results dated {latest}: {len(recent)} confirmed; {len(outside)} outside their printed range; "
                 f"{len(recent) - len(bounded)} without a comparable printed range. Selected results: {values}.", title)


def _overview_profile(profile):
    metrics = (("steps", "steps"), ("water", "L water"), ("sleep", "h sleep"),
               ("exercise", "min exercise"), ("weight", "kg weight goal"))
    goals = profile.get("goals") or {}
    values = [f"{_lab_number(goals[key])} {unit}" for key, unit in metrics
              if isinstance(goals.get(key), (int, float)) and math.isfinite(goals[key]) and goals[key] > 0]
    if profile.get("diet") in {"vegetarian", "vegan", "omnivore"}:
        values.append(f"{profile['diet']} food preference")
    return _line("Saved goals and preferences: " + "; ".join(values) + "." if values else
                 "No supported health goals or food preference are saved.", "Your saved goals and preferences")


def _overview_document_counts(db, owner):
    # A count from the index, not a read of prescriptions, OCR, or private notes.
    counts = {row[0]: row[1] for row in db.execute(
        "SELECT kind, count(*) FROM entries WHERE owner=? AND kind IN (?,?) GROUP BY kind",
        (owner, "prescription", reviewed_reports.KIND)).fetchall()}
    return _line(f"Saved documents: {counts.get('prescription', 0)} prescription(s) and "
                 f"{counts.get(reviewed_reports.KIND, 0)} reviewed report note(s). "
                 "Open the relevant section to see the details.", "Your saved document counts")


def summarize(db, owner, wording):
    if THIRD_PARTY.search(wording):
        return [_line("I can only summarize records from your own signed-in WellNexa account.", "WellNexa record scope")]
    is_profile = bool(PROFILE.search(wording))
    is_food = bool(FOOD.search(wording)) and ("calorie target" not in wording or "logged" in wording)
    is_visit = bool(VISIT.search(wording))
    is_reminder = bool(REMINDER.search(wording))
    fitness = _requested(wording, FITNESS_METRICS)
    explicit_fitness = bool(FITNESS.search(wording))
    if "weight" in fitness and (not (explicit_fitness or TIME_CONTEXT.search(wording)) or re.search(r"\bprofile weight\b", wording)):
        fitness = [metric for metric in fitness if metric != "weight"]
    is_fitness = explicit_fitness or bool(fitness)
    is_wellness = bool(WELLNESS.search(wording))
    is_medicine = bool(MEDICINE.search(wording))
    is_vital = bool(VITAL.search(wording))
    is_lab = bool(LAB_REPORT.search(wording) or LAB_PANEL.search(wording)
                  or NARRATIVE_REPORT.search(wording) or (LAB_ANALYTE.search(wording) and not FOOD_CONTEXT.search(wording) and not is_vital))
    if "weight" in fitness and not re.search(r"\b(?:profile|height|allerg(?:y|ies)|diet|calorie target)\b", wording):
        is_profile = False
    if "active_calories" in fitness and not FOOD_CONTEXT.search(wording):
        is_food = False
    dashboard = bool(DASHBOARD.search(wording))
    if dashboard:
        is_profile = is_food = is_visit = is_reminder = is_lab = is_fitness = is_wellness = is_medicine = is_vital = False
    if not any((is_profile, is_food, is_visit, is_reminder, is_lab, is_fitness, is_wellness, is_medicine, is_vital, dashboard)):
        return []
    profile = get_profile(db, owner)
    today = local_day(profile)
    lab = _lab_summary(db, owner, wording, today) if is_lab else []
    if lab:
        if not re.search(r"\b(?:my|saved) profile\b", wording):
            is_profile = False
    if lab and not FOOD_CONTEXT.search(wording):
        # "Blood sugar" is an analyte, not a question about meal sugar.
        is_food = False
    tz = zone(profile)
    result = list(lab)
    if is_profile:
        result.append(_profile_summary(profile, wording))
    if is_food:
        result.append(_food_summary(db, owner, wording, today))
    if is_fitness:
        result.append(_fitness_summary(db, owner, wording, today, fitness))
    if is_wellness:
        result.append(_wellness_summary(db, owner, wording, today))
    if is_medicine:
        result.append(_medicine_summary(db, owner, wording, today, tz))
    if is_vital:
        result.append(_vital_summary(db, owner, wording, today, _requested(wording, VITAL_METRICS)))
    if dashboard:
        result.extend((_overview_labs(db, owner),
                       _vital_summary(db, owner, "past 7 days", today, VITAL_METRICS),
                       _overview_profile(profile),
                       _fitness_summary(db, owner, "today", today, ["steps", "water", "sleep", "exercise"]),
                       _food_summary(db, owner, "today", today),
                       _wellness_summary(db, owner, "past 7 days", today),
                       _medicine_summary(db, owner, "medicine adherence over the past 7 days", today, tz),
                       _overview_document_counts(db, owner)))
    if is_visit or is_reminder or dashboard:
        user = {"role": "patient", "id": owner}
        stamp = now()
        visits = appointments(db, user)
        format_time = lambda value: datetime.fromtimestamp(value, tz).strftime("%Y-%m-%d %H:%M")
        if is_visit or dashboard:
            visits_upcoming = [v for v in visits if v["when"] >= stamp and v["status"] in {"requested", "approved", "scheduled"}]
            if visits_upcoming:
                next_visit = visits_upcoming[0]
                visit_type = "simulated visit (no medical care)" if next_visit.get("demo_booking") == "simulation" else "visit"
                result.append(_line(f"Next upcoming {visit_type}: {format_time(next_visit['when'])} ({tz.key}), status: {next_visit['status']}.",
                                    "Your saved appointments"))
            else:
                result.append(_line("No upcoming requested or confirmed appointments are saved.", "Your saved appointments"))
        if is_reminder or dashboard:
            rows = entries(db, owner, ("reminder", "reminder_state", "medicine", "dose"))
            pending = schedule(db, user, rows, visits, profile, stamp=stamp)
            due = sum(bool(r["due"]) for r in pending)
            next_up = next((r for r in pending if not r["due"]), None)
            reply = f"In-app reminders: {due} due and {len(pending) - due} upcoming."
            if next_up:
                reply += f" Next: {next_up['category']} at {format_time(next_up['when'])} ({tz.key}), {next_up['priority']} priority."
            else:
                reply += " No future reminder is currently listed."
            result.append(_line(reply, "Your in-app reminders"))
    return result
