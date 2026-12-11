"""Read-only packaged-food lookup. Sends only a validated GTIN to the catalog."""
import hmac
import json
import math
import re
from decimal import Decimal, ROUND_HALF_UP

import httpx
import jwt
from fastapi import HTTPException

from .portions import label_portions
from .store import SIGNING_KEY, now, uid

SOURCE = 'Open Food Facts'
_BASE = 'https://world.openfoodfacts.org/api/v2/product/'
_FIELDS = ('code,product_name,brands,quantity,product_quantity_unit,serving_size,'
           'serving_quantity_unit,ingredients_text,allergens,allergens_tags,nutriments')
_AUDIENCE = 'wellnexa-food-barcode'
_MAX_BYTES = 262_144
NUTRIENTS = {
    'kcal': ('energy-kcal_100g', 1000),
    'protein': ('proteins_100g', 100),
    'carbs': ('carbohydrates_100g', 100),
    'fat': ('fat_100g', 100),
    'fiber': ('fiber_100g', 100),
    'sugars': ('sugars_100g', 100),
    'saturated_fat': ('saturated-fat_100g', 100),
    'salt': ('salt_100g', 100),
    'sodium': ('sodium_100g', 100),
}
CORE = ('kcal', 'protein', 'carbs', 'fat')


def gtin(raw):
    if not isinstance(raw, str) or not re.fullmatch(r'[0-9]+', raw) or len(raw) not in (8, 12, 13, 14):
        raise HTTPException(422, 'Enter all 8, 12, 13, or 14 barcode digits.')
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(reversed(raw)))
    if total % 10 or not int(raw):
        raise HTTPException(422, 'These digits do not pass the barcode check. Check the printed code.')
    return raw


def _number(raw, ceiling):
    if isinstance(raw, str) and not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', raw):
        return None
    if type(raw) not in (str, int, float):
        return None
    try:
        value = float(raw)
    except (ValueError, OverflowError):
        return None
    return value if math.isfinite(value) and 0 <= value <= ceiling else None


def _text(value, limit=200):
    return ' '.join(value.split())[:limit] if isinstance(value, str) else ''


def _read_product(code):
    with httpx.stream(
        'GET', _BASE + code, params={'fields': _FIELDS},
        headers={'User-Agent': 'WellNexa/1.0 (https://wellnexa-health.vercel.app)', 'Accept': 'application/json'},
        timeout=httpx.Timeout(4.0, connect=2.0), follow_redirects=False,
    ) as response:
        if response.status_code == 404:
            return {}
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_bytes(chunk_size=16384):
            body.extend(chunk)
            if len(body) > _MAX_BYTES:
                raise ValueError('Response too large')
        return json.loads(body)


def _basis(product, serving, portions):
    # OFF normalizes both per-100-g and per-100-mL values to the same _100g keys.
    # A serving of 30 g and a 1 L package do not establish a valid conversion.
    def units(text):
        found = re.findall(r"[0-9]\s*(kg|g|cl|dl|ml|l)\b", text.casefold())
        return {"g" if unit in {"kg", "g"} else "ml" for unit in found}

    candidates = units(serving) | units(_text(product.get("quantity")))
    candidates |= {unit for key in ("product_quantity_unit", "serving_quantity_unit")
                   if (unit := _text(product.get(key)).lower()) in {"g", "ml"}}
    if portions:
        candidates.add(portions["basis"])
    return next(iter(candidates)) if len(candidates) == 1 else None


def lookup(raw):
    code = gtin(raw)
    try:
        result = _read_product(code)
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, 'The food catalog is temporarily unavailable. Try again or choose a catalog food.') from None
    if not isinstance(result, dict):
        raise HTTPException(503, 'The food catalog returned an unreadable result. Try again.')
    product = result.get('product')
    if not isinstance(product, dict) or result.get('status') != 1:
        raise HTTPException(404, 'No packaged food matched this barcode. Check the digits or choose a catalog food.')
    returned = product.get('code') or result.get('code')
    if not isinstance(returned, str) or not re.fullmatch(r'[0-9]{8,14}', returned) or returned.zfill(14) != code.zfill(14):
        raise HTTPException(404, 'No exact barcode match. Compare the printed digits or choose a catalog food.')
    name = _text(product.get('product_name'))
    if not name:
        raise HTTPException(404, 'The catalog has no product name for this barcode. Check the package.')
    values = product.get('nutriments')
    values = values if isinstance(values, dict) else {}
    tags = product.get('allergens_tags')
    tagged = ', '.join(_text(value, 60).removeprefix('en:') for value in tags[:20] if isinstance(value, str)) if isinstance(tags, list) else ''
    nutrients = {name: _number(values.get(field), cap) for name, (field, cap) in NUTRIENTS.items()}
    serving = _text(product.get('serving_size'))
    portions = label_portions(serving)
    basis = _basis(product, serving, portions)
    return {
        'barcode': code, 'food': name, 'brand': _text(product.get('brands')),
        'serving': serving, 'basis': basis, 'portions': portions if basis else None,
        'ingredients': _text(product.get('ingredients_text'), 2000),
        'allergens': _text(product.get('allergens'), 600) or tagged,
        'nutrients': nutrients, 'source': SOURCE,
        'source_url': 'https://world.openfoodfacts.org/product/' + code,
    }


def _key():
    return hmac.digest(SIGNING_KEY, b'wellnexa:food-barcode:v1', 'sha256')


def issue_preview(product, owner):
    if not product['basis'] or any(product['nutrients'][key] is None for key in CORE):
        return None
    entry = {key: product[key] for key in ('food', 'barcode', 'nutrients', 'portions', 'basis')}
    return jwt.encode({'sub': owner, 'aud': _AUDIENCE, 'exp': now() + 900, 'jti': uid(), 'entry': entry},
                      _key(), algorithm='HS256')


def verify_preview(token, owner):
    try:
        claims = jwt.decode(token, _key(), audience=_AUDIENCE, subject=owner, algorithms=['HS256'],
                            options={'require': ['sub', 'aud', 'exp', 'entry']})
    except jwt.InvalidTokenError:
        raise HTTPException(422, 'This barcode preview expired or is invalid. Look it up again.') from None
    return claims['entry']


def portion_nutrients(reference, amount):
    factor = Decimal(str(amount)) / 100
    # Sodium arrives in grams from the provider. Keep hundredths of a milligram,
    # rather than rounding grams so early that a small amount turns into zero.
    return {
        key: float((Decimal(str(value)) * factor).quantize(
            Decimal("0.00001" if key == "sodium" else "0.01"), rounding=ROUND_HALF_UP,
        )) if value is not None else None
        for key, value in reference.items()
    }
