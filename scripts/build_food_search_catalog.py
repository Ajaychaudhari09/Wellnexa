"""Generate the bounded WellNexa lookup CSV from the official October 2024 FNDDS JSON ZIP."""
import csv
import hashlib
import gzip
import io
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_SHA256 = "dfb06ae7ddc397ccd570b91c14b75438ab2ba39f64f22d321f61d4a52a77f3eb"
GROUPS = {
    "fruit": "Apples|Bananas|Blueberries and other berries|Citrus fruits|Dried fruits|Grapes|Mango and papaya|Melons|Other fruits and fruit salads|Peaches and nectarines|Pears|Pineapple|Strawberries",
    "vegetables": "Broccoli|Cabbage|Carrots|Coleslaw, non-lettuce salads|Corn|Fried vegetables|Lettuce and lettuce salads|Onions|Other dark green vegetables|Other red and orange vegetables|Other starchy vegetables|Other vegetables and combinations|Spinach|String beans|Tomatoes|Vegetable dishes|White potatoes, baked or boiled|Mashed potatoes and white potato mixtures",
    "grains": "Bagels and English muffins|Biscuits, muffins, quick breads|Grits and other cooked cereals|Oatmeal|Pancakes, waffles, French toast|Pasta, noodles, cooked grains|Rice|Rolls and buns|Tortillas|Yeast breads",
    "plant-protein": "Beans, peas, legumes|Bean, pea, legume dishes|Nuts and seeds|Soy and meat-alternative products",
    "meat-seafood": "Bacon|Beef, excludes ground|Chicken, whole pieces|Chicken patties, nuggets and tenders|Cold cuts and cured meats|Fish|Frankfurters|Ground beef|Lamb, goat, game|Liver and organ meats|Pork|Sausages|Shellfish|Turkey, duck, other poultry",
    "dairy-eggs": "Cheese|Cottage/ricotta cheese|Cream and cream substitutes|Cream cheese, sour cream, whipped cream|Eggs and omelets|Flavored milk, lowfat|Flavored milk, nonfat|Flavored milk, reduced fat|Flavored milk, whole|Milk, lowfat|Milk, nonfat|Milk, reduced fat|Milk, whole|Plant-based milk|Plant-based yogurt|Yogurt, Greek|Yogurt, regular",
    "meals": "Burgers|Burritos and tacos|Cheese sandwiches|Chicken fillet sandwiches|Deli and cured meat sandwiches|Egg rolls, dumplings, sushi|Egg/breakfast sandwiches|Frankfurter sandwiches|Fried rice and lo/chow mein|Macaroni and cheese|Meat and BBQ sandwiches|Meat mixed dishes|Nachos|Other Mexican mixed dishes|Pasta mixed dishes, excludes macaroni and cheese|Peanut butter and jelly sandwiches|Pizza|Poultry mixed dishes|Ramen and Asian broth-based soups|Rice mixed dishes|Seafood mixed dishes|Seafood sandwiches|Soups, broth-based|Soups, cream-based|Stir-fry and soy-based sauce mixtures|Turnovers and other grain-based items|Vegetable sandwiches/burgers",
    "snacks-desserts": "Cakes and pies|Candy containing chocolate|Candy not containing chocolate|Cereal bars|Cookies and brownies|Crackers, excludes saltines|Doughnuts, sweet rolls, pastries|French fries and other fried white potatoes|Gelatins, ices, sorbets|Ice cream and frozen dairy desserts|Popcorn|Potato chips|Pretzels/snack mix|Pudding|Saltine crackers|Tortilla, corn, other chips",
    "drinks": "Apple juice|Bottled water|Citrus juice|Coffee|Diet soft drinks|Flavored or carbonated water|Fruit drinks|Milk shakes and other dairy drinks|Other diet drinks|Other fruit juice|Smoothies and grain drinks|Soft drinks|Tap water|Tea|Vegetable juice",
    "sauces": "Butter and animal fats|Dips, gravies, other sauces|Jams, syrups, toppings|Margarine|Mayonnaise|Mustard and other condiments|Olives, pickles, pickled vegetables|Pasta sauces, tomato-based|Salad dressings and vegetable oils|Soy-based condiments|Sugars and honey|Tomato-based condiments",
}
# Named dishes from the USDA records, not country assignments inferred from keywords.
INDIAN = {
    2705686: "firni phirni", 2705700: "barfi burfi", 2705740: "paneer",
    2706490: "meat biriyani", 2706538: "chicken biriyani", 2707427: "dal daal dhal ghee",
    2707430: "sambar sambhar", 2707613: "naan nan", 2707713: "roti chapati chapatti phulka rotli",
    2707714: "puri poori", 2707715: "paratha parantha", 2708346: "idli idly",
    2708347: "plain dosa", 2708730: "samosa", 2708985: "vegetable biriyani veg biryani butter",
    2709128: "upma rava suji sooji", 2709129: "filled dosa", 2709130: "vada wada vadai",
    2709309: "chutney", 2709631: "palak paneer", 2709632: "channa saag chana saag",
    2710066: "pakora pakoda pakodi bhajia",
}
NUTRIENTS = {1008: "KCAL", 1003: "G", 1005: "G", 1004: "G", 1079: "G", 1093: "MG"}
PORTION = re.compile(r"1 (cup|slice|piece|tablespoon|teaspoon)(?:, cooked)?$", re.I)


def build(archive):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Expected the official FNDDS 2021–2023 October 2024 ZIP")
    categories = {name: group for group, names in GROUPS.items() for name in names.split("|")}
    with (ROOT / "data/food.csv").open() as f:
        curated = {int(row["fdc_id"]): row for row in csv.DictReader(f) if row.get("fdc_id")}
    with ZipFile(archive) as z:
        records = json.load(z.open("surveyDownload.json"))["SurveyFoods"]
    rows = []
    for food in sorted(records, key=lambda food: food["fdcId"]):
        ident = food["fdcId"]
        source_category = food["wweiaFoodCategory"]["wweiaFoodCategoryDescription"]
        category = "indian" if ident in INDIAN else categories.get(source_category)
        if not category:
            continue
        nutrients = {n["nutrient"]["id"]: n["amount"] for n in food["foodNutrients"]
                     if NUTRIENTS.get(n["nutrient"]["id"]) == n["nutrient"]["unitName"].upper()}
        if not all(key in nutrients and nutrients[key] >= 0 for key in (1008, 1003, 1005, 1004)):
            continue
        name = food["description"]
        portions = {}
        for raw in food.get("foodPortions", []):
            if match := PORTION.fullmatch(raw["portionDescription"]):
                portions.setdefault(match[1].lower(), set()).add(raw["gramWeight"])
        weights = {unit: grams for unit, values in sorted(portions.items())
                   if len(values) == 1 and 0.1 <= (grams := next(iter(values))) <= 5000}
        if local := curated.get(ident):
            name = local["name"]
            weights = {local["portion_unit"]: float(local["portion_g"])} if local["portion_unit"] else {}
        rows.append((ident, name, category, source_category, INDIAN.get(ident, ""),
                     *[nutrients.get(key, "") for key in NUTRIENTS],
                     json.dumps(weights, separators=(",", ":"))))
    shards = defaultdict(list)
    for row in rows:
        shards[row[2]].append(row)
    output = ROOT / "data/food_search"
    output.mkdir(exist_ok=True)
    for category, records in shards.items():
        for offset in range(0, len(records), 500):
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer, lineterminator="\n")
            writer.writerow(("fdc_id", "name", "category", "usda_category", "aliases",
                             "kcal", "protein", "carbs", "fat", "fiber_g", "sodium_mg", "portions"))
            writer.writerows(records[offset:offset + 500])
            (output / f"{category}-{offset // 500 + 1}.csv.gz").write_bytes(
                gzip.compress(buffer.getvalue().encode(), mtime=0))
    print(f"Wrote {len(rows)} rows across {len(shards)} categories")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
