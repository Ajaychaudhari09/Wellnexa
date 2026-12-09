"""Allowlisted pointers to patient screens; no browser or write access."""
import re

NAVIGATION = re.compile(
    r"^(?:(?:please )?(?:open|go to|take me to|navigate to|show me where to)\b|"
    r"where (?:can|do) i\b|how (?:do|can) i (?:open|find|view|upload|scan|add|log|book|set|manage)\b)"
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
)


def navigation_answer(normalized):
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
    return {"answer": f"Open {label} to continue. I haven’t changed any records.",
            "workspace_target": key, "flag": None, "sources": [], "provider_mode": "workspace_navigation"}
