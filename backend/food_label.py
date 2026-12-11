"""Draft packaged-food values from explicit nutrition-label text, never from dish appearance."""
import hmac
import re
import threading
import unicodedata

import jwt
from fastapi import HTTPException
from pydantic import Field, model_validator

from .food_barcode import _number, CORE
from .schemas import Input, FoodBarcodeEntry, Text
from .store import SIGNING_KEY, now, uid

SOURCE = "Reviewed package label"
IMAGE_LIMIT = 5 * 1024 * 1024
SCAN_SLOT = threading.BoundedSemaphore(1)
_AUDIENCE = "wellnexa-food-label"
_BASIS = re.compile(r"\bper\s+100\s*(g|ml)\b", re.I)
_VALUE = r"([0-9]{1,4}(?:[.,][0-9]{1,3})?)"
_TRAILING_CELL = re.compile(rf"^(?P<first>.+?)\s+(?:\|\s*)?{_VALUE}(?:\s*(?:kcal|kj|g|mg|%))?\s*$", re.I)
_PRODUCT_NAME = re.compile(r"^\s*(?:product name|name of (?:the )?food|food name)\s*:\s*([^|:]{1,200})\s*$", re.I)
def _row(label, unit):
    # Explicit unit either beside the nutrient name or beside the one value.
    return re.compile(rf"^\s*(?:{label})\s*(?:\({unit}\)\s*[:|]?\s*{_VALUE}(?:\s*{unit})?|[:|]?\s*{_VALUE}\s*{unit})\s*$", re.I)


_ROWS = {
    "kcal": _row("energy|calories", "kcal"),
    "protein": _row("proteins?", "g"),
    "carbs": _row(r"(?:total\s+)?(?:carbohydrates?|carbs)", "g"),
    "fat": _row(r"(?:total\s+)?fat", "g"),
    "fiber": _row(r"(?:dietary\s+)?fib(?:er|re)", "g"),
    "sugars": _row(r"(?:(?:total|(?:of )?which)\s+)?sugars?", "g"),
    "saturated_fat": _row(r"(?:saturated fat|saturates)", "g"),
    "salt": _row("salt", "g"),
    "sodium": _row("sodium", "g"),
}
_SODIUM_MG = _row("sodium", "mg")


class LabelNutrients(Input):
    kcal: float | None = Field(None, ge=0, le=1000, allow_inf_nan=False)
    protein: float | None = Field(None, ge=0, le=100, allow_inf_nan=False)
    carbs: float | None = Field(None, ge=0, le=100, allow_inf_nan=False)
    fat: float | None = Field(None, ge=0, le=100, allow_inf_nan=False)
    fiber: float | None = Field(None, ge=0, le=100, allow_inf_nan=False)
    sugars: float | None = Field(None, ge=0, le=100, allow_inf_nan=False)
    saturated_fat: float | None = Field(None, ge=0, le=100, allow_inf_nan=False)
    salt: float | None = Field(None, ge=0, le=100, allow_inf_nan=False)
    sodium: float | None = Field(None, ge=0, le=100, allow_inf_nan=False)


    @model_validator(mode="after")
    def nonempty(self):
        if all(value is None for value in self.model_dump().values()):
            raise ValueError("Enter at least one nutrition value printed on the label.")
        return self


class LabelEntry(FoodBarcodeEntry):
    food: Text
    nutrients: LabelNutrients
    # User confirms per-100 basis; there is no catalog named-portion conversion for OCR.
    portion_unit: None = None


def parse_label(raw_text, *, unit_review_text=None):
    text = unicodedata.normalize("NFKC", raw_text)
    bases = {unit.lower() for unit in _BASIS.findall(text)}
    if len(bases) != 1 or re.search(r"\bper\s+(?:serving|portion|pack|piece)\b", text, re.I):
        raise HTTPException(422, "Use a clear photo with one printed Per 100 g or Per 100 mL nutrition column.")
    basis = next(iter(bases))
    # Keep partial but unambiguous label facts. Never borrow values from another
    # column, convert a guess, or treat an absent nutrient as zero.
    values = {}
    lines = text.splitlines()
    for key, pattern in _ROWS.items():
        matches = [(_number((m[1] or m[2]).replace(",", "."), 1000 if key == "kcal" else 100), 1.0)
                   for line in lines if (m := pattern.fullmatch(line))]
        if key == "sodium":
            matches += [(_number((m[1] or m[2]).replace(",", "."), 100000), 0.001)
                        for line in lines if (m := _SODIUM_MG.fullmatch(line))]
        if key in CORE and (len(matches) > 1 or any(
            pattern.fullmatch(cell["first"]) for line in lines
            if (cell := _TRAILING_CELL.fullmatch(line))
        )):
            raise HTTPException(422, "More than one value was found for a nutrient. Crop to one printed Per 100 g or Per 100 mL column.")
        if len(matches) == 1 and matches[0][0] is not None:
            values[key] = round(matches[0][0] * matches[0][1], 6)
    if unit_review_text and values:
        _fill_corroborated_grams(values, text, basis, unit_review_text)
    if not values:
        raise HTTPException(422, "No nutrition values with readable units were found. Crop to one clear nutrition column and try again.")
    names = {" ".join(match[1].split()) for line in lines if (match := _PRODUCT_NAME.fullmatch(line))}
    draft = {"basis": basis, "nutrients": values}
    if len(names) == 1:
        name = next(iter(names))
        if any(char.isalpha() for char in name):
            draft["food"] = name
    return draft


def _fill_corroborated_grams(values, first_text, basis, second_text):
    """Require an independently readable unit and the same numeric value."""
    try:
        second = parse_label(second_text)
    except HTTPException:
        return
    extra = second["nutrients"]
    if second["basis"] != basis or any(extra[key] != values[key] for key in extra.keys() & values.keys()):
        return
    for key in ("protein", "carbs", "fat", "fiber", "sugars", "saturated_fat", "salt"):
        if key in values or key not in extra:
            continue
        comparable = []
        for line in first_text.splitlines():
            suspect = re.fullmatch(r"(.+?\b\d+[.,]\d+)9[ \t]*", line)
            if suspect and (parsed := _ROWS[key].fullmatch(suspect[1] + " g")):
                comparable.append(float((parsed[1] or parsed[2]).replace(",", ".")))
        if comparable == [extra[key]]:
            values[key] = extra[key]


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
