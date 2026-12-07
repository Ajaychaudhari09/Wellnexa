"""Bounded, deterministic summaries from the authenticated patient's saved data."""
import math
import re
from datetime import date, datetime, timedelta

from .care import appointments
from .health import food_totals, get_profile, local_day, schedule, zone
from .store import entries, now


FOOD = re.compile(r"\b(food|meal|meals|eat|ate|eaten|nutrition|nutrients?|calories?|kcal|protein|carbs?|carbohydrates?|fats?|sugars?|sodium|fibre|fiber)\b")
PROFILE = re.compile(r"\b(profile|height|weight|allerg(?:y|ies)|dietary preference|diet preference|calorie target)\b")
VISIT = re.compile(r"\b(appointments?|visits?|booking)\b")
REMINDER = re.compile(r"\breminders?\b")
LAB_REPORT = re.compile(r"\b(?:lab(?:oratory)? (?:reports?|results?|tests?|values?)|(?:blood|urine) (?:tests?|reports?|work)|"
                        r"(?:ocr|scanned|uploaded|latest|recent|saved|reviewed|confirmed) (?:lab )?reports?|"
                        r"my reports?|(?:summary of|summari[sz]e) (?:this|the) reports?|reports? (?:summarize|batao|samjhao))\b")
OCR_REPORT = re.compile(r"\b(?:ocr|scanned|uploaded|reviewed|confirmed)\b")
NARRATIVE_REPORT = re.compile(r"\b(?:x[ -]?rays?|mri|ct scan|ultrasound|sonography|radiology|imaging|"
                              r"bone densit(?:y|ometry)|dexa|dxa|eye (?:exam|reports?|pressure)|"
                              r"ophthalmology|refraction|visual acuity|iop|tonometry)\b")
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


def _lab_summary(db, owner, wording, today):
    title = "Your saved laboratory results"
    if NARRATIVE_REPORT.search(wording):
        return [_line("Open the reviewed document in Health records → Reports for eye or imaging findings and compare them with the original. "
                      "I do not read raw OCR text, summarize scan images, or interpret private narrative notes in chat.", title)]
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
        if not rows:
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
        return [_line(f"Confirmed OCR measurements dated {latest['day']} from one saved report: " + "; ".join(map(display, shown))
                      + ". " + ("More measurements are saved in this report. " if len(report_rows) > len(shown) else "")
                      + "Check Health records → Reports for the original and Lab results for your saved values.",
                      f"Your reviewed lab report ({latest['day']})", latest["document"])]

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


def summarize(db, owner, wording):
    if THIRD_PARTY.search(wording):
        return [_line("I can only summarize records from your own signed-in WellNexa account.", "WellNexa record scope")]
    is_profile = bool(PROFILE.search(wording))
    is_food = bool(FOOD.search(wording)) and ("calorie target" not in wording or "logged" in wording)
    is_visit = bool(VISIT.search(wording))
    is_reminder = bool(REMINDER.search(wording))
    is_lab = bool(LAB_REPORT.search(wording) or LAB_PANEL.search(wording)
                  or NARRATIVE_REPORT.search(wording) or (LAB_ANALYTE.search(wording) and not FOOD_CONTEXT.search(wording)))
    if not any((is_profile, is_food, is_visit, is_reminder, is_lab)):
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
    if not lab and not any((is_profile, is_food, is_visit, is_reminder)):
        return []
    tz = zone(profile)
    result = list(lab)
    if is_profile:
        result.append(_profile_summary(profile, wording))
    if is_food:
        result.append(_food_summary(db, owner, wording, today))
    if is_visit or is_reminder:
        user = {"role": "patient", "id": owner}
        stamp = now()
        visits = appointments(db, user)
        format_time = lambda value: datetime.fromtimestamp(value, tz).strftime("%Y-%m-%d %H:%M")
        if is_visit:
            visits_upcoming = [v for v in visits if v["when"] >= stamp and v["status"] in {"requested", "approved", "scheduled"}]
            if visits_upcoming:
                next_visit = visits_upcoming[0]
                result.append(_line(f"Next upcoming visit: {format_time(next_visit['when'])} ({tz.key}), status: {next_visit['status']}.",
                                    "Your saved appointments"))
            else:
                result.append(_line("No upcoming requested or confirmed appointments are saved.", "Your saved appointments"))
        if is_reminder:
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
