"""Reusable deterministic + lightweight NLP service for WellNexa AI."""
import re
from datetime import date, datetime, timedelta

MEDICAL_ALIASES = {
    "hb": "Hemoglobin",
    "hgb": "Hemoglobin",
    "hemoglobin": "Hemoglobin",
    "haemoglobin": "Hemoglobin",
    "fbs": "Fasting glucose",
    "fasting blood sugar": "Fasting glucose",
    "fasting glucose": "Fasting glucose",
    "glucose": "Glucose",
    "blood sugar": "Glucose",
    "sugar": "Glucose",
    "hba1c": "HbA1c",
    "a1c": "HbA1c",
    "bp": "Blood pressure",
    "blood pressure": "Blood pressure",
    "tsh": "TSH",
    "thyroid": "TSH",
    "chol": "Total cholesterol",
    "cholesterol": "Total cholesterol",
    "total cholesterol": "Total cholesterol",
    "hdl": "HDL",
    "ldl": "LDL",
    "triglycerides": "Triglycerides",
    "tg": "Triglycerides",
    "wbc": "White blood cell count",
    "white blood cell": "White blood cell count",
    "platelets": "Platelets",
    "plt": "Platelets",
    "creatinine": "Creatinine",
}

WORD_NUMS = {
    "a": 1.0, "an": 1.0, "one": 1.0, "ek": 1.0,
    "two": 2.0, "do": 2.0,
    "three": 3.0, "teen": 3.0,
    "four": 4.0, "char": 4.0,
    "five": 5.0, "paanch": 5.0,
    "half": 0.5, "aadha": 0.5,
}

FOOD_ALIASES = {
    "roti": ("Roti (whole wheat)", 40.0),
    "rotis": ("Roti (whole wheat)", 40.0),
    "chapati": ("Roti (whole wheat)", 40.0),
    "chapatis": ("Roti (whole wheat)", 40.0),
    "phulka": ("Roti (whole wheat)", 35.0),
    "dal": ("Cooked dal (lentils)", 150.0),
    "lentils": ("Cooked dal (lentils)", 150.0),
    "paneer": ("Paneer", 100.0),
    "oats": ("Oats (dry)", 50.0),
    "banana": ("Banana", 118.0),
    "kela": ("Banana", 118.0),
    "rice": ("Cooked brown rice", 150.0),
    "chawal": ("Cooked brown rice", 150.0),
    "brown rice": ("Cooked brown rice", 150.0),
    "egg": ("Whole egg", 50.0),
    "eggs": ("Whole egg", 50.0),
    "anda": ("Whole egg", 50.0),
    "yogurt": ("Plain yogurt", 150.0),
    "curd": ("Plain yogurt", 150.0),
    "dahi": ("Plain yogurt", 150.0),
    "almonds": ("Almonds", 28.0),
    "badam": ("Almonds", 28.0),
}
SURVEY_RECIPE_NAMES = {
    "palak paneer": "Palak paneer",
    "dal with ghee": "Dal (with ghee)",
    "daal with ghee": "Dal (with ghee)",
}
GRAMS = re.compile(r"(\d+(?:\.\d+)?)\s*(?:g|gm|gms|grams?)\b")


def normalize_medical_term(term: str) -> str:
    cleaned = re.sub(r"\s+", " ", term.strip().casefold())
    return MEDICAL_ALIASES.get(cleaned, term.strip())


def normalize_query(text: str) -> str:
    cleaned = re.sub(r"[^\w\s./-]", " ", text.strip().lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def parse_food_text(text: str, food_catalog: dict, match_exact=None) -> dict:
    clauses = re.split(r"[,;]|\band\b|\baur\b", text.lower())
    items, assumptions, unresolved = [], [], []
    for clause in clauses:
        clause = clause.strip()
        if not clause:
            continue
        normalized = normalize_query(clause)
        grams_match = GRAMS.search(clause)
        # A named prepared dish must not fall back to its generic ingredient.
        recipe = next((name for alias, name in SURVEY_RECIPE_NAMES.items()
                       if re.search(rf"\b{alias}\b", normalized)), None)
        if recipe:
            if grams_match and recipe in food_catalog and 0.1 <= float(grams_match[1]) <= 5000:
                grams = float(grams_match[1])
                food = food_catalog[recipe]
                nutrients = {k: round(food[k] * grams / 100, 1) for k in ("kcal", "protein", "carbs", "fat")}
                items.append({"food": recipe, "grams": grams, "nutrients": nutrients})
            else:
                unresolved.append(clause)
            continue
        exact_phrase = None
        if match_exact and grams_match and 0.1 <= (grams := float(grams_match[1])) <= 5000:
            # Whole printed catalog name plus explicit grams, never a partial dish match.
            name = (clause[:grams_match.start()] + " " + clause[grams_match.end():]).strip(" :")
            exact_phrase = re.sub(r"^(?:(?:i\s+)?(?:ate|had)\s+)?(?:of\s+)?", "", normalize_query(name))
            if item := match_exact(exact_phrase):
                reference = {key: item[key] for key in ("kcal", "protein", "carbs", "fat", "fiber", "sodium", "source_label", "source_kind", "source_url")}
                nutrients = {key: round(reference[key] * grams / 100, 1) for key in ("kcal", "protein", "carbs", "fat")}
                items.append({"food": item["name"], "catalog_key": item["catalog_key"], "grams": grams,
                              "nutrients": nutrients, "reference": reference})
                continue
        matched = False
        for alias in sorted(FOOD_ALIASES, key=len, reverse=True):
            canonical, default_g = FOOD_ALIASES[alias]
            if ((exact_phrase == alias if exact_phrase is not None else re.search(rf"\b{re.escape(alias)}\b", clause))
                    and canonical in food_catalog):
                if grams_match:
                    grams = float(grams_match[1])
                else:
                    m_num = re.search(
                        r"\b(\d+(?:\.\d+)?|one|two|three|four|five|half|an?|ek|do|teen|char|paanch|aadha)\b",
                        clause,
                    )
                    if m_num:
                        raw_num = m_num.group(1)
                        qty = WORD_NUMS[raw_num] if raw_num in WORD_NUMS else float(raw_num)
                    else:
                        qty = 1.0
                    grams = round(qty * default_g, 1)
                    assumptions.append(f"Assumed {default_g:.0f} g per serving of {canonical}.")
                food = food_catalog[canonical]
                nutrients = {k: round(food[k] * grams / 100, 1) for k in ("kcal", "protein", "carbs", "fat")}
                items.append({"food": canonical, "grams": grams, "nutrients": nutrients})
                matched = True
                break
        if not matched:
            unresolved.append(clause)
    return {
        "items": items,
        "assumptions": assumptions,
        "unresolved": unresolved,
        "requires_confirmation": True,
    }


def parse_relative_date_time(text: str, today: date) -> dict:
    lowered = text.lower()
    target_day = None
    is_past = False
    if "yesterday" in lowered or "kal" in lowered and "pichle" in lowered:
        target_day = today - timedelta(days=1)
        is_past = True
    elif "tomorrow" in lowered:
        target_day = today + timedelta(days=1)
    elif "today" in lowered:
        target_day = today
    else:
        m_iso = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", lowered)
        if m_iso:
            try:
                target_day = date.fromisoformat(m_iso.group(1))
                is_past = target_day < today
            except ValueError:
                target_day = None

    target_time = None
    m_time = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", lowered)
    if m_time:
        hour = int(m_time.group(1))
        minute = int(m_time.group(2) or 0)
        meridiem = m_time.group(3)
        if meridiem == "pm" and hour < 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            target_time = f"{hour:02d}:{minute:02d}"

    return {
        "date": target_day.isoformat() if target_day else None,
        "time": target_time,
        "is_past": is_past,
    }
