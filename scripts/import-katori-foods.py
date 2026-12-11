"""Import the pinned CC BY 4.0 Katori recipe estimates, without portion guesses."""
import csv
import json
import math
from pathlib import Path
import re
import sys
from io import StringIO
from urllib.request import urlopen

SOURCE = "https://raw.githubusercontent.com/Vshivam01/indian-food-nutrition-dataset/d00c7693291c2e93d62e2002f8b05c0c07e990ea/katori-indian-food-dataset.csv"
OUTPUT = Path(__file__).resolve().parents[1] / "data" / "food_search" / "katori-2026-11-17.json"
PREPARATIONS = {"home": "home", "restaurant": "restaurant", "dhaba": "dhaba"}
MACROS = {"kcal": "kcal", "protein": "protein_g", "carbs": "carbs_g", "fat": "fat_g"}


def load(text):
    items = {}
    slugs = set()
    for row in csv.DictReader(StringIO(text)):
        slug, prep = row["slug"], row["preparation"]
        if not re.fullmatch(r"[a-z0-9-]{1,60}", slug) or prep not in PREPARATIONS:
            raise ValueError("Unexpected recipe identifier or preparation.")
        dish, url = row["dish"].strip(), row["url"]
        if not 1 <= len(dish) <= 100 or not re.fullmatch(r"https://getkatori\.com/calories/(?:paratha#)?" + re.escape(slug), url):
            raise ValueError("Unexpected recipe name or source URL.")
        mass = float(row["serving_g"])
        macros = {field: float(row[column + "_per_100g"]) for field, column in MACROS.items()}
        if not math.isfinite(mass) or not 0 < mass <= 5000 or not all(
            math.isfinite(v) and 0 <= v <= (900 if k == "kcal" else 100) for k, v in macros.items()
        ):
            raise ValueError(f"Invalid serving or nutrition for {slug}.")
        key = f"katori:{slug}:{prep}"
        if key in items:
            raise ValueError(f"Duplicate recipe key: {key}.")
        slugs.add(slug)
        items[key] = {"catalog_key": key, "name": f"{dish} ({PREPARATIONS[prep]} recipe)",
                      "category": "indian", "aliases": slug.replace("-", " ") + " " + row["family"],
                      **macros, "fiber": None, "sodium": None, "portions": {"serving": mass},
                      "reference_basis": "g", "source_kind": "recipe_estimate",
                      "source_label": "Katori Indian food nutrition dataset (CC BY 4.0)",
                      "source_url": url}
    if len(items) != 128 or len(slugs) != 63:
        raise ValueError("Pinned Katori snapshot changed unexpectedly.")
    return [items[key] for key in sorted(items)]


if __name__ == "__main__":
    if len(sys.argv) == 2:
        text = Path(sys.argv[1]).read_text(encoding="utf-8-sig")
    else:
        with urlopen(SOURCE, timeout=30) as response:
            text = response.read().decode("utf-8-sig")
    OUTPUT.write_text(json.dumps(load(text), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
