"""Food-specific portions. Never substitute volume for weight."""
import re
from decimal import Decimal, ROUND_HALF_UP

# Small, explicitly estimated portions for foods already in the bundled catalog.
# Unsupported foods keep weighed gram entry. These are not universal cup weights.
CATALOG_PORTIONS = {
    "Banana": {"piece": 118},
    "Whole egg": {"piece": 50},
    "Roti (whole wheat)": {"piece": 40},
    "Cooked dal (lentils)": {"serving": 150},
    "Cooked brown rice": {"serving": 150},
    "Plain yogurt": {"serving": 150},
    "Oats (dry)": {"serving": 50},
    "Almonds": {"serving": 28},
    "Paneer": {"serving": 100},
}

PORTION_NAMES = {
    "piece": "piece", "pieces": "piece", "slice": "slice", "slices": "slice",
    "cup": "cup", "cups": "cup", "biscuit": "biscuit", "biscuits": "biscuit",
    "tablespoon": "tablespoon", "tablespoons": "tablespoon", "tbsp": "tablespoon",
    "teaspoon": "teaspoon", "teaspoons": "teaspoon", "tsp": "teaspoon",
}

_NUMBER = r"(?:[0-9]{1,4}(?:[.,][0-9]{1,3})?)"
_MEASURE = rf"(?P<amount>{_NUMBER})\s*(?P<unit>g|ml)"
_PLAIN = re.compile(rf"^(?:serving(?: size)?\s*:?\s*)?{_MEASURE}$", re.I)
_GROUP = re.compile(rf"^(?:(?P<count>{_NUMBER})\s*)?(?P<kind>[a-z]+)\.?\s*\(\s*{_MEASURE}\s*\)$", re.I)


def label_portions(label):
    """Only use explicit package sizes, e.g. 2 slices (30 g) or 250 mL."""
    clean = label.strip()
    match = _PLAIN.fullmatch(clean) or _GROUP.fullmatch(clean)
    if not match:
        return None
    parts = match.groupdict()
    amount = Decimal(parts["amount"].replace(",", "."))
    if not Decimal("0.1") <= amount <= 5000:
        return None
    units = {"serving": float(amount)}
    kind = PORTION_NAMES.get((parts.get("kind") or "").lower())
    count = Decimal((parts.get("count") or "1").replace(",", "."))
    if kind and Decimal("0.1") <= count <= 100:
        per_item = (amount / count).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        if per_item >= Decimal("0.001"):
            units[kind] = float(per_item)
    return {"basis": parts["unit"].lower(), "units": units}


def scaled_amount(amount, factor):
    return float((Decimal(str(amount)) * Decimal(str(factor))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))
