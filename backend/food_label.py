"""Draft packaged-food values from explicit nutrition-label text, never from dish appearance."""
import hmac
import re
import threading
import unicodedata

import jwt
from fastapi import HTTPException
from pydantic import Field

from .food_barcode import _number, CORE
from .schemas import Input, FoodBarcodeEntry, Text
from .store import SIGNING_KEY, now, uid

SOURCE = "Reviewed package label"
IMAGE_LIMIT = 5 * 1024 * 1024
SCAN_SLOT = threading.BoundedSemaphore(1)
_AUDIENCE = "wellnexa-food-label"
_BASIS = re.compile(r"\bper\s+100\s*(g|ml)\b", re.I)
_VALUE = r"([0-9]{1,4}(?:[.,][0-9]{1,3})?)"
def _row(label, unit):
    # Explicit unit either beside the nutrient name or beside the one value.
    return re.compile(rf"^\s*(?:{label})\s*(?:\({unit}\)\s*[:|]?\s*{_VALUE}(?:\s*{unit})?|[:|]?\s*{_VALUE}\s*{unit})\s*$", re.I)


_ROWS = {
    "kcal": _row("energy|calories", "kcal"),
    "protein": _row("proteins?", "g"),
    "carbs": _row(r"(?:total\s+)?(?:carbohydrates?|carbs)", "g"),
    "fat": _row(r"(?:total\s+)?fat", "g"),
}


class LabelNutrients(Input):
    kcal: float = Field(ge=0, le=1000, allow_inf_nan=False)
    protein: float = Field(ge=0, le=100, allow_inf_nan=False)
    carbs: float = Field(ge=0, le=100, allow_inf_nan=False)
    fat: float = Field(ge=0, le=100, allow_inf_nan=False)


class LabelEntry(FoodBarcodeEntry):
    food: Text
    nutrients: LabelNutrients
    # User confirms per-100 basis; there is no catalog named-portion conversion for OCR.
    portion_unit: None = None


def parse_label(raw_text):
    text = unicodedata.normalize("NFKC", raw_text)
    bases = {unit.lower() for unit in _BASIS.findall(text)}
    if len(bases) != 1 or re.search(r"\bper\s+(?:serving|portion|pack|piece)\b", text, re.I):
        raise HTTPException(422, "Use a clear photo with one printed Per 100 g or Per 100 mL nutrition column.")
    basis = next(iter(bases))
    # Ignore decorative content. Refuse ambiguous/missing core values instead of shifting columns.
    values = {}
    lines = text.splitlines()
    for key in CORE:
        matches = [match[1] or match[2] for line in lines if (match := _ROWS[key].fullmatch(line))]
        if len(matches) != 1:
            raise HTTPException(422, "Couldn’t read one value each for energy (kcal), protein, carbohydrates and fat. Crop to one nutrition column or log using the catalog.")
        value = _number(matches[0].replace(",", "."), 1000 if key == "kcal" else 100)
        if value is None:
            raise HTTPException(422, "One label value could not be checked. Compare the original or use the catalog.")
        values[key] = value
    return {"basis": basis, "nutrients": values}


def _key():
    return hmac.digest(SIGNING_KEY, b"wellnexa:food-label:v1", "sha256")


def issue_preview(owner, basis):
    return jwt.encode({"sub": owner, "aud": _AUDIENCE, "exp": now() + 900, "jti": uid(), "basis": basis},
                      _key(), algorithm="HS256")


def verify_preview(token, owner):
    try:
        claims = jwt.decode(token, _key(), audience=_AUDIENCE, subject=owner, algorithms=["HS256"],
                            options={"require": ["sub", "aud", "exp", "jti", "basis"]})
        if claims["basis"] not in ("g", "ml"):
            raise jwt.InvalidTokenError("Unknown basis")
    except jwt.InvalidTokenError:
        raise HTTPException(422, "This label preview expired or is invalid. Scan the label again.") from None
    return claims["basis"]
