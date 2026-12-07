"""Bounded, deterministic summaries from the authenticated patient's saved data."""
import re
from datetime import date, datetime, timedelta

from .care import appointments
from .health import get_profile, local_day, schedule, zone
from .store import entries, now


FOOD = re.compile(r"\b(food|meal|meals|eat|ate|eaten|nutrition|nutrients?|calories?|kcal|protein|carbs?|carbohydrates?|fats?|sugars?|sodium|fibre|fiber)\b")
PROFILE = re.compile(r"\b(profile|height|weight|allerg(?:y|ies)|dietary preference|diet preference|calorie target)\b")
VISIT = re.compile(r"\b(appointments?|visits?|booking)\b")
REMINDER = re.compile(r"\breminders?\b")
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
    for key in keys:
        label, unit = NUTRIENTS[key]
        stored_key = "sugars" if key == "sugar" else key
        values = [v for r in rows if isinstance((v := (r.get("nutrients") or {}).get(stored_key)), (int, float))]
        # Barcode nutrition persists sodium in grams; display the same unit as Food Log.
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
    if not any((is_profile, is_food, is_visit, is_reminder)):
        return []
    profile = get_profile(db, owner)
    today = local_day(profile)
    tz = zone(profile)
    result = []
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
