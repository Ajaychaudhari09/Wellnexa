"""Allowlisted pointers to patient screens; no browser or write access."""
import re

NAVIGATION = re.compile(
    r"^(?:(?:please )?(?:open|go to|take me to|navigate to|show me where to)\b|"
    r"where (?:can|do) i\b|how (?:do|can) i (?:open|find|view|upload|scan|add|log|book|set|manage|export|share|sync|confirm|use)\b)"
)

DESTINATIONS = (
    ("records", "Health records", r"\b(?:reports?|ocr|health records|lab(?:s| results?)?|vitals?|blood pressure)\b"),
    ("medicines", "Medicines", r"\b(?:prescriptions?|medicines?|medications?|doses?|refills?)\b"),
    ("nutrition", "Food & nutrition", r"\b(?:food|nutrition|meals?|barcode|calories|food log)\b"),
    ("fitness", "Fitness & lifestyle", r"\b(?:steps|water|sleep|activity|exercise|fitness|lifestyle|health connect)\b"),
    ("wellness", "Mental wellness", r"\b(?:mood|stress|journal|mental wellness|check-in)\b"),
    ("care", "Doctors & visits", r"\b(?:doctors?|visits?|appointments?|book(?:ing)?)\b"),
    ("reminders", "Reminders", r"\b(?:reminders?|notifications?|alerts?)\b"),
    ("preventive", "Health trends", r"\b(?:health trends|trend charts|preventive insights)\b"),
    ("settings", "Profile & settings", r"\b(?:settings|profile|privacy|consent|email preferences)\b"),
    ("overview", "Overview", r"\b(?:overview|dashboard|home screen)\b"),
    ("assistant", "Nexa assistant", r"\b(?:nexa|assistant|chat history|gemini)\b"),
)

HOW_TO = {
    "records": "Open Reports & results. Upload a report, check the editable fields against the original, and confirm the rows you want to save. Reviewed narrative notes stay attached to the report. Use Timeline to reopen a file; Profile & settings has sharing and export options.",
    "medicines": "Use Prescriptions & pharmacies to upload or enter a prescription. Confirm the written details before reviewing a separate reminder schedule. Today’s doses shows the schedule and lets you log what you took.",
    "nutrition": "Use Log food to search the catalog, review a recipe version and portion, or scan a barcode or printed nutrition label. Confirm before it affects daily totals. Meal plan & groceries can organize a list; it does not store shop prices.",
    "fitness": "Choose Log activity and enter the amount and date for exercise, steps, sleep, water, or weight. The activity selector shows the measurement unit. Android Health Connect has a separate sync panel. A blank day in a chart is not a recorded zero.",
    "wellness": "Use Mood & stress for a check-in, Journal for a private entry, or Exercises for a short practice. Starting a practice does not create a log. Nexa can summarize check-in numbers with permission, but does not read the journal.",
    "care": "Choose a doctor and an available time to request a visit. A request is not a confirmed appointment. Check the visit status here; use Record sharing to review what a clinician can see.",
    "reminders": "Review upcoming reminders here. The schedule and the reminder list are separate: confirm the linked medicine or appointment schedule first. Email delivery depends on your account’s email settings.",
    "preventive": "Health trends are based on records you saved. Compare dates, units, and how many days were logged. A trend or a value outside a printed range is not a diagnosis.",
    "settings": "Use Profile & settings for account preferences, sharing, private-record AI access, and exports. Pick only the modules you want included in an export.",
    "overview": "Overview brings together today’s activity and recorded measurements. Search WellNexa opens the right section. If an upload is still a draft, confirm the entries in that section first.",
    "assistant": "Ask a general wellness question, ask how a WellNexa feature works, or turn on Use saved records for one question. Confirmed data and reviewed-note links are available only in your account. Optional Gemini ranks reviewed public excerpts and stays off unless you opt in.",
}


def navigation_answer(normalized):
    if re.fullmatch(r"(?:how does wellnexa work|what can (?:wellnexa|nexa) do|show (?:me )?the wellnexa modules)[?!.]*", normalized):
        sections = "\n".join(f"• {label}: {HOW_TO[key]}" for key, label, _ in DESTINATIONS)
        return {"answer": sections, "workspace_target": "overview", "flag": None, "sources": [],
                "provider_mode": "workspace_help"}
    if not NAVIGATION.search(normalized):
        return None
    matches = [(key, label) for key, label, pattern in DESTINATIONS if re.search(pattern, normalized)]
    if not matches:
        return None
    # Reminders for a medicine or visit go to the Reminders screen only when
    # the user specifically asks to view reminders, not to enter a schedule.
    if len(matches) > 1:
        if re.search(r"\b(?:view|see|open|find) (?:my )?(?:visit |appointment |medicine )?reminders\b", normalized):
            matches = [item for item in matches if item[0] == "reminders"]
        else:
            return None
    key, label = matches[0]
    instructions = HOW_TO[key] if normalized.startswith(("how do i ", "how can i ", "where can i ", "where do i ")) else ""
    return {"answer": f"Open {label} to continue. " + (instructions + " " if instructions else "") + "I haven’t changed any records.",
            "workspace_target": key, "flag": None, "sources": [], "provider_mode": "workspace_navigation"}
