"""Offline, paged food catalog. Source estimates are loaded on demand."""
import csv
import gzip
import json
import re
from functools import cache

from .store import ROOT

CATEGORIES = {
    "indian": "Indian dishes", "fruit": "Fruit", "vegetables": "Vegetables",
    "grains": "Grains and breads", "plant-protein": "Beans, nuts and plant proteins",
    "meat-seafood": "Meat and seafood", "dairy-eggs": "Dairy and eggs",
    "meals": "Prepared meals", "snacks-desserts": "Snacks and desserts",
    "drinks": "Drinks", "sauces": "Sauces and seasonings",
}
MACROS = ("kcal", "protein", "carbs", "fat")
KEY = re.compile(r"(?:fdc:[0-9]{7}|katori:[a-z0-9-]{1,60}:(?:home|restaurant|dhaba)|anuvaad:khaman-dhokla)")


def _text(value):
    return " ".join(re.findall(r"[^\W_]+", value.casefold()))


@cache
def _index():
    result = {}
    for path in sorted((ROOT / "data/food_search").glob("*.csv.gz")):
        with gzip.open(path, "rt", encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                ident = row["fdc_id"]
                key = "fdc:" + ident
                result[key] = ({
                    "catalog_key": key, "name": row["name"], "category": row["category"],
                    "usda_category": row["usda_category"],
                    **{field: float(row[field]) for field in MACROS},
                    "fiber": float(row["fiber_g"]) if row["fiber_g"] else None,
                    "sodium": float(row["sodium_mg"]) / 1000 if row["sodium_mg"] else None,
                    "portions": json.loads(row["portions"]),
                    "reference_basis": "g", "source_kind": "survey_recipe",
                    "source_label": "USDA FNDDS 2021–2023 survey estimate",
                    "source_url": f"https://fdc.nal.usda.gov/food-details/{ident}/nutrients",
                }, _text(row["name"]), _text(row["name"] + " " + row["aliases"]))
    for filename in ("katori-2026-11-17.json", "indian-recipe-references.json"):
        path = ROOT / "data/food_search" / filename
        for item in json.loads(path.read_text(encoding="utf-8")):
            aliases = item.pop("aliases")
            result[item["catalog_key"]] = (item, _text(item["name"]), _text(item["name"] + " " + aliases))
    return result


def get(key):
    if KEY.fullmatch(key):
        row = _index().get(key)
        return row[0] if row else None
    return None


def match_exact(name):
    term = _text(name)
    matches = [item for item, label, _ in _index().values() if label == term]
    if not matches:
        matches = [item for item, _, _ in _index().values() if "," in item["name"]
                   and _text(item["name"].split(",", 1)[0]) == term]
    return matches[0] if len(matches) == 1 else None


def search(query, category, limit, offset):
    query = query.strip().casefold()
    if KEY.fullmatch(query):
        item = get(query)
        matches = [item] if item and (not category or item["category"] == category) else []
    else:
        term = _text(query)
        tokens = term.split()
        ranked = []
        if tokens or not query:
            for item, name, haystack in _index().values():
                if category and item["category"] != category:
                    continue
                partial = bool(tokens) and not all(token in haystack for token in tokens)
                if partial:
                    continue
                rank = 0 if name == term else 1 if name.startswith(term) else 2
                ranked.append((rank, name, item["catalog_key"], item))
        ranked.sort(key=lambda row: row[:3])
        matches = ranked
    end = offset + limit
    return {"items": matches[offset:end] if KEY.fullmatch(query) else [row[3] for row in matches[offset:end]],
            "categories": [{"id": key, "label": label} for key, label in CATEGORIES.items()],
            "next_offset": end if len(matches) > end else None}
