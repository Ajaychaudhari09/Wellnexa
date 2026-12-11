"""Decode untrusted documents in a disposable subprocess."""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from datetime import date

import fitz
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 24_000_000
LAB_NAMES = {
    "hemoglobin": "Hemoglobin", "haemoglobin": "Hemoglobin", "hb": "Hemoglobin",
    "glucose": "Glucose", "fasting glucose": "Fasting glucose", "glucose, fasting": "Fasting glucose", "hba1c": "HbA1c",
    "platelets": "Platelets", "creatinine": "Creatinine", "serum creatinine": "Creatinine",
    "egfr": "eGFR", "urea": "Urea", "blood urea": "Urea", "bun": "BUN", "blood urea nitrogen": "BUN",
    "uric acid": "Uric acid", "sodium": "Sodium", "potassium": "Potassium", "chloride": "Chloride",
    "albumin": "Albumin", "microalbumin": "Microalbumin",
    "calcium": "Calcium", "phosphorus": "Phosphorus", "alkaline phosphatase": "Alkaline phosphatase", "alp": "Alkaline phosphatase",
    "vitamin d": "Vitamin D", "25-oh vitamin d": "25-OH Vitamin D", "vitamin b12": "Vitamin B12", "ferritin": "Ferritin",
    "total bilirubin": "Total bilirubin", "bilirubin": "Total bilirubin",
    "ast": "AST", "alt": "ALT", "sgot": "AST", "sgpt": "ALT",
    "total cholesterol": "Total cholesterol", "hdl": "HDL", "ldl": "LDL", "triglycerides": "Triglycerides",
    "tsh": "TSH", "ft3": "FT3", "ft4": "FT4",
    "wbc": "White blood cell count", "white blood cell count": "White blood cell count",
    "hematocrit": "Hematocrit", "haematocrit": "Hematocrit", "hct": "Hematocrit",
    "mcv": "MCV", "mch": "MCH", "mchc": "MCHC", "rdw": "RDW",
    "crp": "C-reactive protein", "c-reactive protein": "C-reactive protein",
    "esr": "ESR", "erythrocyte sedimentation rate": "ESR",
}
# Correct O only inside a decimal-shaped value containing at least one actual digit.
# Never repair integer-looking tokens, labels, units, OD/OS, or missing decimal punctuation.
NUMBER = (r"[+\-−]?(?:(?:\d{1,3}(?:,\d{3})+|\d{1,12})(?:\.\d{1,8})?"
          r"|(?=[0-9O.]*[0-9])[0-9O]{1,7}\.[0-9O]{1,7})")
# Require an actual recognized unit after the numeric result; a number or reference range is not a unit.
UNITS = re.compile(
    r"(?:%|m[lL]\s*/\s*min(?:\s*/\s*1\.73\s*m\s*(?:\^?\s*2|[²2]))?|g\s*/\s*cm\s*(?:\^?\s*2|[²2])"
    r"|(?:mg|mcg|[µμu]g|ng|pg|g|mmol|[µμu]mol|pmol|nmol|mol|m[Il]U|[Il]U|mU|U|meq|K|M|cells|copies)\s*/\s*(?:d[lL]|m[lL]|[lL]|[µμu][lL]|mm[³3]|g)"
    r"|(?:x\s*)?10\s*\^\s*(?:3|6|9|12)\s*/\s*(?:[µμu][lL]|[lL])"
    r"|(?:cells|RBCs?|WBCs?)?\s*/\s*(?:HPF|LPF)|mm\s*/\s*h(?:r|our)?|mm\s*Hg|f[lL]|pg|seconds?|sec)", re.I)
LAB_PREFIX = (
    rf"^\s*(?P<label>(?:[A-Za-z]|[0-9]{{1,3}}[-, ]?[A-Za-z])[A-Za-z0-9 ()%/+.&_,\-]{{0,75}}?)\s*(?:[:|]\s*|\s+)"
    rf"(?P<value>{NUMBER})\s*\|?\s*(?P<flag>[HL]\b)?"
)
PRINTED_RANGE = rf"\(?(?P<low>{NUMBER})\s*[-–—]\s*(?P<high>{NUMBER})\)?"
TRAILING_LAB_FLAG = r"(?:\s+\|?\s*[HL]\b)?"
LAB_LINE = re.compile(
    rf"{LAB_PREFIX}\s*(?P<unit>{UNITS.pattern})(?:\s*[HL]\b)?(?:\s*\|?\s*{PRINTED_RANGE})?{TRAILING_LAB_FLAG}\s*$", re.I
)
LAB_RANGE_THEN_UNIT = re.compile(
    rf"{LAB_PREFIX}\s*\|?\s*{PRINTED_RANGE}\s*\|?\s*(?P<unit>{UNITS.pattern}){TRAILING_LAB_FLAG}\s*$", re.I
)
COLLECTION_DATE = re.compile(
    r"^\s*(?:sample collection date|specimen collection date|collection date|sample collected(?: on)?|specimen collected(?: on)?|collected(?: on)?)"
    r"\s*(?:[:|]\s*|\s+)(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})\b", re.I)


def collected_day(text):
    values = set()
    for line in text.splitlines():
        if not (match := COLLECTION_DATE.match(line)):
            continue
        parts = re.split("[-/]", match[1])
        first, second, third = map(int, parts)
        if len(parts[0]) == 4:
            y, m, d = first, second, third
        elif first > 12 and second <= 12:
            y, m, d = third, second, first
        elif second > 12 and first <= 12:
            y, m, d = third, first, second
        else:
            return None  # Do not guess a regional date order.
        try:
            values.add(date(y, m, d).isoformat())
        except ValueError:
            return None
    return next(iter(values)) if len(values) == 1 else None


def normalize_lab_text(text):
    literal_power = re.sub(r"10([³⁶⁹¹²]+)", lambda m: "10^" + unicodedata.normalize("NFKC", m[1]), text)
    return unicodedata.normalize("NFKC", literal_power).replace("−", "-").replace("∕", "/").replace("×", "x")


def lab_candidate(line, day):
    clean = normalize_lab_text(line)
    match = LAB_LINE.fullmatch(clean) or LAB_RANGE_THEN_UNIT.fullmatch(clean)
    if not match:
        return None
    printed_label = match["label"]
    label = " ".join(printed_label.split()).rstrip(",")
    # Narrow OCR artifact on a known analyte, not a suffix like Troponin I.
    stray_creatinine = re.fullmatch(r"((?:[Ss]erum )?[Cc]reatinine)\s{2,}i", printed_label)
    if stray_creatinine:
        label = stray_creatinine[1]
    # Exclude common administrative and reference-only rows, even if they contain a unit.
    if re.search(r"\b(?:reference|normal range|patient|sample|specimen|collection|age|address|doctor|page|method|control|calibrator|threshold|target|dose|medication|refill|instruction|weight|height|visual acuity|intraocular pressure|iop|od|os|ou|right eye|left eye|both eyes)\b", label, re.I):
        return None
    def parsed(key):
        return float(match[key].upper().replace("O", "0").replace(",", "")) if match[key] else None

    value, low, high = parsed("value"), parsed("low"), parsed("high")
    if abs(value) > 1e7 or (low is not None and low >= high):
        return None
    unit = re.sub(r"\s*/\s*", "/", match["unit"])
    unit = re.sub(r"\s+", " ", unit).replace("μ", "µ")
    if exponent := re.fullmatch(r"(?:x\s*)?10\s*\^\s*(3|6|9|12)/([µu]l|l)", unit, re.I):
        base = "L" if exponent[2].casefold() == "l" else "µL"
        unit = f"10^{exponent[1]}/{base}"
    unit = {"g/dl":"g/dL", "mg/dl":"mg/dL", "mg/l":"mg/L", "mmol/l":"mmol/L", "µmol/l":"µmol/L",
            "miu/l":"mIU/L", "mlu/l":"mIU/L", "miu/ml":"mIU/mL", "mlu/ml":"mIU/mL",
            "iu/l":"IU/L", "lu/l":"IU/L", "iu/ml":"IU/mL", "lu/ml":"IU/mL",
            "uiu/ml":"µIU/mL", "u/l":"U/L", "fl":"fL",
            "ml/min":"mL/min", "ml/min/1.73m2":"mL/min/1.73m2", "ml/min/1.73 m2":"mL/min/1.73m2",
            "ml/min/1.73m²":"mL/min/1.73m2", "ml/min/1.73 m²":"mL/min/1.73m2",
            "g/cm2":"g/cm2", "g/cm^2":"g/cm2", "g/cm²":"g/cm2", "mg/g":"mg/g"}.get(unit.casefold(), unit)
    result = {"name": LAB_NAMES.get(label.casefold(), label), "value": value, "unit": unit, "low": low, "high": high}
    if day:
        result["day"] = day
    repaired = bool(stray_creatinine) or any("O" in (match[key] or "").upper() for key in ("value", "low", "high"))
    return result, repaired


# Match columns by their printed heading, not by a numeric position guess.
LAB_COLUMNS = {
    "name": {"test", "test name", "investigation", "analyte", "parameter", "component"},
    "value": {"result", "results", "value", "observed value", "observed result", "measured value", "test result", "reported value", "result value"},
    "unit": {"unit", "units", "measurement unit", "unit of measure", "uom"},
    "range": {"reference", "reference range", "reference interval", "normal range", "ref range",
              "ref interval", "biological reference interval", "biological reference range"},
}


def table_cells(line):
    if "|" in line:
        return [cell.strip() for cell in line.strip().removeprefix("|").removesuffix("|").split("|")]
    return re.split(r"\s{2,}|\t+", line.strip())


def lab_columns(line, qualitative=False):
    cells = table_cells(line)
    layout = {}
    for i, cell in enumerate(cells):
        label = " ".join(cell.casefold().replace(".", "").split())
        for key, names in LAB_COLUMNS.items():
            if label in names:
                if key in layout:
                    return None
                layout[key] = i
    required = {"name", "value"} if qualitative else {"name", "value", "unit"}
    return (len(cells), layout) if required <= layout.keys() else None


def table_lab_candidate(line, columns, day):
    size, fields = columns
    cells = table_cells(line)
    if len(cells) != size:
        return None
    label, value, unit = (cells[fields[key]] for key in ("name", "value", "unit"))
    if not label or not re.fullmatch(NUMBER, normalize_lab_text(value)) or not UNITS.fullmatch(normalize_lab_text(unit)):
        return None
    # A comparison threshold or text range isn't a pair of numeric bounds.
    printed = cells[fields["range"]] if "range" in fields else ""
    printed = re.sub(r"\s+to\s+", "-", printed, flags=re.I).replace("−", "-")
    bounds = re.fullmatch(PRINTED_RANGE, printed)
    return lab_candidate(f"{label}: {value} {unit}" + (f" {printed}" if bounds else ""), day)



URINE_QUALITATIVE = re.compile(
    r"^((?:Urine )?(?:nitrites?|protein|glucose|ketones?|blood|bilirubin|leukocyte esterase|bacteria))"
    r"\s*[:|]\s*(negative|positive|trace|detected|not detected|absent|present)$", re.I)
QUALITATIVE_FOOTER = re.compile(
    r"^(?:reference(?: ranges?| intervals?| values?)?|normal (?:ranges?|values?)|"
    r"expected (?:results?|values?)|interpretation|notes?|comments?|controls?\s+(?:results?|values?))\b", re.I)
QUALITATIVE_RESULTS = re.compile(r"^(?:urinalysis |test |patient )?results?\s*:?$", re.I)


def qualitative_lab_section(text, page_num, *, urine=False):
    columns, lines = None, []
    in_results = True
    acceptable = {"negative", "positive", "trace", "detected", "not detected",
                  "reactive", "non-reactive", "nonreactive", "indeterminate", "equivocal"}
    for line in text.splitlines():
        cleaned = line.strip()
        if found := lab_columns(line, qualitative=True):
            columns, in_results = found, True
            continue
        if QUALITATIVE_RESULTS.fullmatch(cleaned):
            in_results = True
            continue
        if QUALITATIVE_FOOTER.match(cleaned):
            columns, in_results = None, False
            continue
        if SECTION_HEADER.fullmatch(cleaned) or SECTION_END.match(cleaned):
            columns = None
        if urine and in_results and (match := URINE_QUALITATIVE.fullmatch(cleaned)):
            lines.append(f"{match[1]}: {match[2]}")
            if len(lines) == 10:
                break
            continue
        if not columns:
            continue
        size, fields = columns
        cells = table_cells(line)
        if len(cells) == size:
            name, result = (cells[fields[key]] for key in ("name", "value"))
            if 2 <= len(name) <= 75 and result.casefold() in acceptable:
                lines.append(f"{name}: {result}")
            if len(lines) >= 10:
                break
    return {"label": "Reported qualitative results", "text": "\n".join(lines)[:650], "source_page": page_num} if lines else None


CLOCK = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
FREQUENCY = re.compile(
    rf"\b(?:(?:once daily|twice daily|(?:two|three|four|[234]) times daily|once a day|twice a day|daily)"
    rf"(?:\s+at\s+{CLOCK}(?:\s*(?:,|\band\b)\s*{CLOCK}){{0,3}})?|"
    r"every \d+ hours?|[01]-[01]-[01]|at bedtime|as needed)\b", re.I,
)
DURATION = re.compile(
    r"(?<![\d./–—-])\b(?:for\s+)?(\d+(?:\.\d+)?(?:\s*(?:[-–—]|\bto\b)\s*\d+(?:\.\d+)?)?"
    r"\s+(?:days?|weeks?|months?))\b", re.I)
STRENGTH = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg\s*/\s*m[lL]|mcg|[µμ]g|mg|g|mL|IU|%)" r"(?![\w.])", re.I)
FORM = re.compile(r"\b(?:eye drops?|ear drops?|nasal (?:spray|drops?)|tablets?|capsules?|ointment|cream|gel|syrup|solution|suspension|injection)\b", re.I)
FORM_PREFIX = re.compile(r"^(Tab\.|Cap\.)\s+", re.I)
DOSE_AMOUNT = r"(?:\d{1,2}\s*/\s*[1-9]\d?|\d+(?:\.\d+)?(?:\s*(?:[-–—]|\bto\b)\s*\d+(?:\.\d+)?)?)"
DOSE = re.compile(
    rf"(?<![\w./–—-])(?:{DOSE_AMOUNT}\s*(?:drops?|tablets?|capsules?|puffs?|sprays?)\b|"
    rf"(?:apply|instill|take)\s+(?:a thin layer|{DOSE_AMOUNT}\s*(?:mg|mcg|g|mL)\b))"
    r"(?:\s+(?:in(?:to)?|to|on)\s+(?:the\s+)?(?:right eye|left eye|both eyes|affected area|OD|OS|OU)\b)?", re.I)
PRESCRIPTION_DIRECTION = re.compile(r"^\s*(?:take|instill|apply|inhale|use)\s+", re.I)
# Keep ambiguous letters such as TT in source text, never as a tablet count.
LEGACY_ORAL_SIG = re.compile(
    rf"(?:sig\s*[:.]?\s*)?(?P<dose>(?:{DOSE_AMOUNT}|[ilt]{{1,3}})\s+(?:tablets?|capsules?))"
    r"\s+p\.?\s*o\.?\s+(?P<frequency>t\.?\s*i\.?\s*d\.?)[\s:;,]*[x×]\s*"
    r"(?P<duration>\d{1,2}\s+days?)\s*\.?$", re.I)
EYE_SIDE = r"(?P<side>OD|OS|OU|right eye|left eye|both eyes)"
EYE_LABEL = r"(?P<label>visual acuity|VA|IOP|intraocular pressure|sphere|sph|cylinder|cyl|axis|add)"
EYE_VALUE = r"(?P<value>\d{1,3}/\d{1,3}|[+\-−]?\d{1,3}(?:\.\d{1,3})?)"
EYE_UNIT = r"(?P<unit>mm\s*Hg|diopt(?:er|re)s?|D|degrees?|deg|°)"
EYE_PATTERNS = (
    re.compile(rf"^\s*{EYE_SIDE}\b\s*[:|\-]?\s+{EYE_LABEL}\b\s*[:=|]?\s*{EYE_VALUE}\s*{EYE_UNIT}?\s*$", re.I),
    re.compile(rf"^\s*{EYE_LABEL}\b\s+{EYE_SIDE}\b\s*[:=|]?\s*{EYE_VALUE}\s*{EYE_UNIT}?\s*$", re.I),
)
EYE_SIDES = {"od": "Right eye (OD)", "os": "Left eye (OS)", "ou": "Both eyes (OU)", "right eye": "Right eye", "left eye": "Left eye", "both eyes": "Both eyes"}


# An explicit title in the page header determines the format. Words mentioned
# in findings or prose never override it.
REPORT_HEADINGS = [
    ("DEXA", r"(?:DEXA|DXA|BONE DENSITY|BONE DENSITOMETRY)(?: (?:BONE DENSITY|SCAN|STUDY|REPORT|RESULTS)){0,3}"),
    ("BONE_XRAY", r"(?:BONE|SKELETAL) X[- ]?RAY(?: (?:REPORT|EXAMINATION|RESULTS))?"),
    ("EYE_EXAM", r"(?:OPHTHALMOLOGY|OPTOMETRY|EYE EXAM(?:INATION)?|EYE REPORT|SPECTACLE PRESCRIPTION|REFRACTION|TONOMETRY)(?: (?:EXAM|REPORT|RESULTS|STUDY))?"),
    ("MRI", r"(?:MRI|MR IMAGING|MAGNETIC RESONANCE IMAGING)(?: (?:OF (?:THE )?)?(?:SCAN|STUDY|REPORT|RESULTS|BRAIN|HEAD|SPINE|CERVICAL|LUMBAR|THORACIC|KNEE|SHOULDER|HIP|PELVIS|ABDOMEN|BREAST|WRIST|ANKLE|FOOT)(?: [A-Z0-9()/-]+){0,5})?"),
    ("CT", r"(?:CT (?:SCAN|STUDY|REPORT|HEAD|CHEST|ABDOMEN|PELVIS|BRAIN|SPINE)|COMPUTED TOMOGRAPHY)(?: [A-Z0-9()/-]+){0,7}"),
    ("ECG", r"(?:ECG|EKG|ELECTROCARDIOGRAM|12[- ]LEAD ECG|HOLTER)(?: (?:REPORT|TRACING|STUDY|RESULTS))?"),
    ("ECHOCARDIOGRAM", r"(?:(?:2D |TRANSTHORACIC )?ECHO(?:CARDIOGRAM|CARDIOGRAPHY)?|TTE)(?:[- ](?:REPORT|STUDY|RESULTS)){0,2}"),
    ("PATHOLOGY", r"(?:(?:HISTO)?PATHOLOGY|HISTOPATHOLOGICAL EXAMINATION|(?:SURGICAL )?BIOPSY)(?: (?:REPORT|RESULTS))?"),
    ("DISCHARGE_SUMMARY", r"(?:DISCHARGE SUMMARY|HOSPITAL DISCHARGE|INPATIENT SUMMARY|CONSULTATION SUMMARY)"),
    ("ULTRASOUND", r"(?:ULTRASOUND|ULTRASONOGRAPHY|SONOGRAPHY|USG)(?: (?:OF (?:THE )?)?(?:SCAN|STUDY|REPORT|RESULTS|ABDOMEN|PELVIS|ABDOMINOPELVIC|OBSTETRIC|RENAL|THYROID|BREAST|LIVER|DOPPLER|WHOLE)(?: [A-Z0-9()/-]+){0,5})?"),
    ("XRAY", r"(?:X[- ]?RAY|RADIOGRAPHY|RADIOGRAPH)(?: (?:OF (?:THE )?)?(?:(?:LEFT|RIGHT|BILATERAL) )?(?:REPORT|EXAMINATION|RESULTS|CHEST|HAND|WRIST|ELBOW|SHOULDER|ARM|FOOT|ANKLE|KNEE|FEMUR|TIBIA|HIP|PELVIS|BONE|SPINE|SKELETAL)(?: [A-Z0-9()/-]+){0,5})?"),
    ("IMAGING", r"(?:RADIOLOGY|DIAGNOSTIC IMAGING) (?:REPORT|RESULTS)"),
    ("URINALYSIS", r"(?:URINALYSIS|URINE(?: ROUTINE| ANALYSIS| EXAMINATION| MICROSCOPY| TEST)?)(?: (?:REPORT|RESULTS|R/M|R/E)){0,3}"),
    ("BLOOD_LAB", r"(?:BLOOD (?:TEST|REPORT|RESULTS|PANEL|CHEMISTRY|WORK)|LAB(?:ORATORY)? (?:REPORT|TEST RESULTS|RESULTS)|COMPLETE BLOOD COUNT|CBC|FULL BLOOD COUNT|LIPID PROFILE|THYROID PROFILE|KIDNEY FUNCTION TEST|RENAL FUNCTION TEST|RENAL PANEL|KFT|RFT|LIVER FUNCTION TEST|LFT|BONE PROFILE|MINERAL PANEL|VITAMIN PANEL|METABOLIC PANEL|HAEMATOLOGY|HEMATOLOGY|CLINICAL BIOCHEMISTRY|BIOCHEMISTRY|COAGULATION PROFILE|IRON STUDIES|HORMONE PANEL|SEROLOGY|LIPID PANEL|THYROID FUNCTION TEST)(?: (?:REPORT|RESULTS|PANEL))?"),
]
REPORT_HEADINGS = [(kind, re.compile(r"^(?:SYNTHETIC )?(?:" + title + r")[ :.-]*$", re.I)) for kind, title in REPORT_HEADINGS]
SECTION_HEADER = re.compile(
    r"^(?P<label>findings?|impression|conclusion|interpretation|observations?|"
    r"(?:gross|microscopic) (?:description|examination))(?:\s*[:–—-]\s*(?P<body>.*)|\s*)$", re.I)
SECTION_END = re.compile(
    r"^(?:clinical (?:history|information|indication)|history|indication|technique|comparison|recommendation(?:s)?|"
    r"(?:final |clinical )?diagnosis|"
    r"patient(?: name| id)?|date of birth|collection date|accession(?: no)?|report date|signed(?: by)?|verified by|radiologist|doctor(?: name)?|"
    r"referring physician|report prepared by|electronically signed|end of report|page \d+)(?:\b|\s*:)", re.I)
NARRATIVE_TYPES = frozenset({"EYE_EXAM","DEXA","BONE_XRAY","MRI","CT","ECG","ECHOCARDIOGRAM","PATHOLOGY","DISCHARGE_SUMMARY","ULTRASOUND","XRAY","IMAGING","UNKNOWN","MIXED_REPORT"})


def report_heading(text):
    fallback = None
    for line in [part.strip() for part in text.splitlines() if part.strip()][:12]:
        if SECTION_HEADER.fullmatch(line) or re.match(r"^(?:clinical history|clinical indication|indication|technique|comparison)\b", line, re.I):
            break
        for kind, pattern in REPORT_HEADINGS:
            if pattern.fullmatch(re.sub(r"\s+", " ", line)):
                if kind == "IMAGING":
                    fallback = kind
                    continue
                if kind == "BLOOD_LAB" and re.match(r"^(?:SYNTHETIC )?LAB(?:ORATORY)? ", line, re.I):
                    fallback = fallback or kind
                    continue
                if kind == "XRAY" and re.search(r"\b(?:hand|wrist|elbow|shoulder|arm|foot|ankle|knee|femur|tibia|hip|pelvis|bone|spine|skeletal)\b", line, re.I):
                    return "BONE_XRAY"
                return kind
    return fallback


def narrative_sections(text, page_num):
    """Copy only labeled source text, preserving lines and provenance."""
    result, label, lines = [], None, []
    def flush():
        body = "\n".join(lines).strip()
        if label and body:
            result.append({"label": label, "text": body[:650].strip(), "source_page": page_num})

    for original in text.splitlines():
        line = " ".join(original.split())
        if not line:
            continue
        heading = SECTION_HEADER.fullmatch(line)
        if heading:
            flush()
            tag = heading["label"].casefold()
            if tag.startswith(("gross ", "microscopic ")):
                label = tag.capitalize()
            else:
                label = "Impression" if tag in {"impression", "conclusion", "interpretation"} else "Findings"
            lines = [heading["body"]] if heading["body"] else []
        elif SECTION_END.match(line) or report_heading(line):
            flush()
            label, lines = None, []
        elif label is not None and len(lines) < 10:
            lines.append(line)
    flush()
    return result[:4]


def eye_findings(text, page_num):
    findings = []
    column_header = None
    for line in text.splitlines():
        source = line.strip()
        if header := re.fullmatch(r"(?:eye\s+)?(sph|sphere)\s+(cyl|cylinder)\s+(axis)(?:\s+(add))?", source, re.I):
            column_header = [label for label in header.groups() if label]
            continue
        for pattern in EYE_PATTERNS:
            match = pattern.fullmatch(line)
            if not match:
                continue
            fields = match.groupdict()
            findings.append({"laterality": EYE_SIDES[fields["side"].casefold()], "label": fields["label"],
                             "value": fields["value"], "unit": fields["unit"] or "",
                             "source_text": source[:240], "source_page": page_num})
            break
        else:
            if acuity := re.fullmatch(r"(?:VA|visual acuity)\s*:\s*(\d{1,3}/\d{1,3})", source, re.I):
                findings.append({"laterality": "Eye not specified", "label": "Visual acuity", "value": acuity[1],
                                 "unit": "", "source_text": source[:240], "source_page": page_num})
                column_header = None
                continue
            # A clearly labeled compact refraction table. Do not shift an incomplete row.
            row = re.fullmatch(r"(OD|OS|OU)\s+(.+)", source, re.I) if column_header else None
            values = row[2].split() if row else []
            if (row and len(values) == len(column_header) and
                all(re.fullmatch(r"[+\-−]?\d{1,3}(?:\.\d{1,3})?", value) for value in values) and
                re.fullmatch(r"\d{1,3}", values[2])):
                for label, value in zip(column_header, values):
                    findings.append({"laterality": EYE_SIDES[row[1].casefold()], "label": label,
                                     "value": value, "unit": "", "source_text": source[:240],
                                     "source_header": " ".join(column_header), "source_page": page_num})
            elif source:
                column_header = None
    return findings[:50]


def eye_prescription_rows(text, page_num):
    """Read clearly anchored eye-drop table cells without crossing row boundaries."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if re.search(r"\bname\b.*\bquantity\b.*\bfrequency\b.*\bduration\b.*\beye\b", line, re.I)), None)
    if start is None:
        return []
    result = []
    for idx in range(start + 1, min(start + 13, len(lines))):
        line = lines[idx]
        if re.match(r"^\s*(?:(?:dr|reg)[.]|(?:printed on|doctor|signature)\b)", line, re.I):
            break
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        product = re.match(r"^\s*[~'‘’\"._\s]*(?:\d+[.)-]?\s+)?(?P<name>[A-Z][A-Z0-9 .()+'/-]{1,64}?)\s*EYE\s*DROPS?\b", cells[0], re.I)
        if not product or len(cells) < 3:
            continue
        tail = cells[-1].strip()
        laterality = tail if re.fullmatch(r"right eye|left eye|both eyes|OD|OS|OU", tail, re.I) else ""
        duration = next((m[1] for c in cells[1:] if (m := DURATION.fullmatch(c))), "")
        freq = next((c for c in cells[1:] if FREQUENCY.fullmatch(c) or re.fullmatch(r"[1-9]\s*times?\s*(?:a day|daily|per day)", c, re.I)), "")
        # Only an exact dose in the quantity column of an aligned table qualifies.
        # A bare number, pack size or corrupted separator is not a dose.
        dose = cells[1] if len(cells) == 5 and re.fullmatch(r"[1-9]\d?\s+drops?", cells[1], re.I) else ""
        if not any((dose, freq, duration, laterality)):
            continue
        detected = {"name": product["name"].strip(), "form": "eye drops", "strength": "",
                    "dose": dose, "frequency": freq, "duration": duration, "laterality": laterality}
        result.append({**detected, "kind": "prescription", "source_page": page_num, "source_text": line.strip()[:240],
                       "candidate_id": make_candidate_id(page_num, idx, "eye_prescription", detected),
                       "detected": detected, "status": "needs_review", "confirmed": None,
                       "confirmed_at": None, "user_corrected": False, "linked_record_id": None})
    return result


def eye_report_heading(text):
    for line in text.splitlines():
        cleaned = line.strip()
        if re.fullmatch(r"(?:Ophthalmology|Optometry|(?:Eye|Ophthalmology) (?:exam|report)|(?:Eye)?glasses prescriptions?|Spectacle prescriptions?)[: -]*", cleaned, re.I):
            return "EYE_EXAM"
        if re.fullmatch(r"(?:SS(?:ES)? PRESCRIPTIONS|Ipthalmology)", cleaned, re.I) and re.search(
            r"\bVA\s*:|\beye\s*drops?\b", text, re.I
        ):
            return "EYE_EXAM"
    return "EYE_EXAM" if eye_prescription_rows(text, 1) else None


def medicine_line(line):
    # Only suggest a printed name on a row anchored by a medication form or strength.
    # A strength adjacent to the name is not a patient dose.
    content = re.sub(r"^\s*(?:\d+[.)]\s*|Rx\b(?:\s*:\s*|\s+))", "", line, flags=re.I).strip()
    content = re.sub(r"\s+#\s*\d{1,4}\s*$", "", content)
    prefixed_form = FORM_PREFIX.match(content)
    if prefixed_form:
        content = content[prefixed_form.end():]
    dose = DOSE.search(content)
    frequency = FREQUENCY.search(content)
    duration = DURATION.search(content)
    boundaries = [m.start() for m in (dose, frequency, duration) if m]
    if dose and (direction := re.search(r"\b(?:take|instill|apply|inhale|use)\s+$", content[:dose.start()], re.I)):
        boundaries.append(direction.start())
    head = content[:min(boundaries, default=len(content))].replace("|", " ").strip(" \t:;,–—-")
    strength, form = STRENGTH.search(head), FORM.search(head)
    if not (strength or form or prefixed_form) or not (boundaries or form or prefixed_form):
        return None
    # Strength and dosage form are literal source fields, in either order.
    name = head
    for part in sorted((m for m in (strength, form) if m), key=lambda m: m.start(), reverse=True):
        name = name[:part.start()] + " " + name[part.end():]
    name = " ".join(name.strip(" \t:;,–—-").split())
    if not re.fullmatch(r"[^\W\d_][\w .+()/-]{1,64}", name) or re.search(
        r"\b(?:weight|height|allerg(?:y|ies)|follow[- ]?up|diagnosis|patient|signature|prescriptions?|quantity|dispense|instructions|recommended|recheck|continue|review|stop)\b", name, re.I
    ):
        return None
    # Preserve qualifiers after the recognized frequency (for example “if needed”);
    # do not shorten a conditional instruction to a seemingly fixed schedule.
    freq_end = duration.start() if frequency and duration and duration.start() >= frequency.end() else len(content)
    printed_frequency = content[frequency.start():freq_end].strip(" \t:;,|–—-") if frequency else ""
    if frequency and freq_end != len(content) and (tail := content[duration.end():].strip(" \t:;,|.–—-")):
        printed_frequency = f"{printed_frequency} {tail}"
    return {"name": name, "strength": strength[0] if strength else "",
            "form": form[0] if form else prefixed_form[1] if prefixed_form else "",
            "dose": dose[0] if dose else "", "frequency": printed_frequency,
            "duration": duration[1] if duration else ""}


def resolve_tesseract():
    for candidate in (
        os.getenv("WELLNEXA_TESSERACT_CMD"),
        shutil.which("tesseract"),
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        "/usr/bin/tesseract",
        "/opt/homebrew/bin/tesseract",
    ):
        if candidate and os.path.isfile(candidate):
            return candidate
    raise FileNotFoundError("tesseract")


def scan(image, stop, *, preserve_columns=False, psm=None, threshold=None):
    grey = ImageOps.autocontrast(image.convert("L"))
    if threshold is not None:
        grey = grey.point(lambda pixel: 255 if pixel > threshold else 0)
    pixels = io.BytesIO()
    grey.save(pixels, format="PNG")
    cmd = resolve_tesseract()
    modes = ["--psm", str(psm)] if psm is not None else []
    result = subprocess.run([cmd, "stdin", "stdout", "-l", os.getenv("WELLNEXA_OCR_LANG", "eng"), *modes, "tsv"],
                            input=pixels.getvalue(), capture_output=True, check=True,
                            timeout=max(1, stop - time.monotonic()), env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    lines, scores, right_edges = {}, [], {}
    for line in result.stdout.decode("utf-8", errors="replace").splitlines()[1:]:
        parts = line.split("\t", 11)
        if len(parts) == 12 and parts[11].strip() and float(parts[10]) >= 0:
            key = tuple(parts[1:5])
            left, width, height = map(int, (parts[6], parts[8], parts[9]))
            gap = left - right_edges.get(key, left)
            separator = "  " if preserve_columns and gap >= max(12, height * 1.5) else " "
            words = lines.setdefault(key, [])
            words.append((separator if words else "") + parts[11])
            right_edges[key] = left + width
            scores.append(float(parts[10]))
    return "\n".join("".join(words) for words in lines.values()), round(sum(scores) / len(scores), 1) if scores else 0


def make_candidate_id(page_num, idx, kind, detected):
    raw_key = f"{page_num}:{idx}:{kind}:{json.dumps(detected, sort_keys=True)}"
    return hashlib.sha256(raw_key.encode()).hexdigest()[:32]


def infer_report_type(candidates):
    names = {c.get("name", "").casefold() for c in candidates}
    if names & {"hemoglobin", "platelets", "white blood cell count"}:
        return "CBC"
    if names & {"total cholesterol", "hdl", "ldl", "triglycerides"}:
        return "LIPID_PROFILE"
    if names & {"glucose", "fasting glucose", "hba1c"}:
        return "BLOOD_GLUCOSE"
    if names & {"creatinine", "egfr", "urea", "bun", "uric acid", "microalbumin"}:
        return "KIDNEY_PANEL"
    if names & {"total bilirubin", "ast", "alt"}:
        return "LIVER_PANEL"
    if names & {"25-oh vitamin d", "vitamin d", "calcium", "phosphorus", "alkaline phosphatase"}:
        return "BONE_PROFILE"
    if names & {"tsh", "ft3", "ft4"}:
        return "THYROID"
    if names & {name.casefold() for name in LAB_NAMES.values()}:
        return "BLOOD_LAB"
    return "UNKNOWN"


def parse(text, kind, page_num=1):
    result = []
    day = collected_day(text) if kind == "report" else None
    columns = None
    lines = text.splitlines()
    wrapped_through = -1
    for idx, line in enumerate(lines):
        if idx <= wrapped_through:
            continue
        parsed_lab = None
        lab_source = line.strip()
        if kind == "report":
            if found := lab_columns(line):
                columns = found
                continue
            if SECTION_HEADER.fullmatch(line.strip()) or QUALITATIVE_FOOTER.fullmatch(line.strip().rstrip(":")):
                break
            if columns and len(table_cells(line)) == columns[0]:
                parsed_lab = table_lab_candidate(line, columns, day)
            else:
                parsed_lab = lab_candidate(line, day)
            # A known analyte on its own line can be followed by the printed
            # value and unit. Do not cross blanks, sections, or another label.
            name = lab_source.rstrip(":").strip()
            if (not parsed_lab and not columns and name.casefold() in LAB_NAMES
                    and idx + 1 < len(lines)):
                for end in range(idx + 1, min(idx + 3, len(lines))):
                    tail = [part.strip() for part in lines[idx + 1:end + 1]]
                    if not all(tail):
                        break
                    if parsed_lab := lab_candidate(f"{name}: " + " ".join(tail), day):
                        lab_source = "\n".join([lab_source, *tail])
                        wrapped_through = end
                        break
        if parsed_lab:
            detected, repaired = parsed_lab
            result.append({
                **detected,
                "candidate_id": make_candidate_id(page_num, idx, "lab", detected),
                "source_page": page_num,
                "source_text": lab_source[:240],
                "kind": "lab",
                "possible_ocr_character_correction": repaired,
                "detected": detected,
                "confirmed": None,
                "user_corrected": False,
                "status": "needs_review",
                "confirmed_at": None,
                "linked_record_id": None,
            })
        elif kind == "prescription" and (detected := medicine_line(line)):
            source = line.strip()
            for next_line in (line.strip() for line in lines[idx + 1:idx + 4]):
                if not any(detected[key] for key in ("dose", "frequency", "duration")):
                    if legacy := LEGACY_ORAL_SIG.fullmatch(next_line):
                        detected.update(dose=legacy["dose"] if DOSE.fullmatch(legacy["dose"]) else "",
                                        frequency=legacy["frequency"], duration=legacy["duration"])
                        source += "\n" + next_line
                        wrapped_through = idx + 1
                        break
                direction = (not any(detected[key] for key in ("dose", "frequency", "duration"))
                             and PRESCRIPTION_DIRECTION.match(next_line))
                schedule = (detected["dose"] and not detected["duration"]
                            and ((not detected["frequency"] and FREQUENCY.match(next_line))
                                 or (next_line.casefold().startswith("for ") and DURATION.match(next_line)))
                            and not (FORM.search(next_line) or STRENGTH.search(next_line) or DOSE.search(next_line)))
                if not (direction or schedule):
                    break
                combined = medicine_line(source.replace("\n", " ") + " " + next_line)
                if (not combined or combined["name"] != detected["name"] or not combined["dose"]
                        or not any(combined[key] and not detected[key] for key in ("dose", "frequency", "duration"))):
                    break
                detected = combined
                source += "\n" + next_line
            result.append({
                **detected,
                "candidate_id": make_candidate_id(page_num, idx, "prescription", detected),
                "source_page": page_num,
                "source_text": source[:240],
                "kind": "prescription",
                "detected": detected,
                "confirmed": None,
                "user_corrected": False,
                "status": "needs_review",
                "confirmed_at": None,
                "linked_record_id": None,
            })
    return result[:100]


def pdf_pages(raw):
    with fitz.open(stream=raw, filetype="pdf") as pdf:
        if pdf.is_encrypted:
            raise ValueError("Password-protected PDFs are unsupported.")
        if not 1 <= len(pdf) <= 20:
            raise ValueError("A PDF must have between 1 and 20 pages.")
        return len(pdf)


def extract(raw, media, kind):
    stop = time.monotonic() + 45
    pages = []
    if media == "application/pdf":
        pdf_pages(raw)
        with fitz.open(stream=raw, filetype="pdf") as pdf:
            for page in pdf:
                if time.monotonic() >= stop:
                    raise TimeoutError
                text = page.get_text(sort=True)[:20000]
                # Sorted PDF text can collapse the whitespace used as column separators.
                # Prefer source-order text only when a complete lab table heading is present.
                if kind == "report" and text.strip() and not any(lab_columns(line, qualitative=True) for line in text.splitlines()):
                    original = page.get_text()[:20000]
                    if any(lab_columns(line, qualitative=True) for line in original.splitlines()):
                        text = original
                if text.strip():
                    pages.append({"text": text, "confidence": None, "mode": "PDF text"})
                    continue
                scale = min(2, 1900 / max(page.rect.width, page.rect.height, 1))
                pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY, alpha=False)
                text, confidence = scan(Image.frombytes("L", (pix.width, pix.height), pix.samples), stop, preserve_columns=kind == "report")
                pages.append({"text": text[:20000], "confidence": confidence, "mode": "OCR"})
    else:
        with Image.open(io.BytesIO(raw)) as image:
            if image.width * image.height > 24_000_000:
                raise ValueError("Image is too large to process.")
            image = ImageOps.exif_transpose(image)
            text, confidence = scan(image, stop, preserve_columns=kind == "report")
            page = {"text": text[:20000], "confidence": confidence, "mode": "OCR"}
            # One bounded retry for possibly misread gram units, only on small label images.
            if (kind == "food_label" and confidence >= 60 and image.width * image.height <= 4_000_000
                    and re.search(r"\bper\s+100\s*(?:g|ml)\b", text, re.I)
                    and re.search(r"(?m)^[A-Za-z][A-Za-z ]*\s+\d+[.,]\d+9[ \t]*$", text)
                    and stop - time.monotonic() > 1.5):
                try:
                    retry, score = scan(image, min(stop, time.monotonic() + 2.5), psm=6, threshold=172)
                except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
                    pass
                else:
                    if score >= 60:
                        page["unit_review_text"] = retry[:20000]
            pages.append(page)
    readable = [(page_num, page["text"]) for page_num, page in enumerate(pages, 1)
                if page["confidence"] is None or page["confidence"] >= 60]
    warnings = [f"Page {i + 1} needs manual review." for i, page in enumerate(pages)
                if not page["text"].strip() or (page["confidence"] is not None and page["confidence"] < 60)]
    if kind != "report":
        candidates = [candidate for page_num, text in readable for candidate in (eye_prescription_rows(text, page_num) or parse(text, kind, page_num))][:100]
        if not candidates:
            warnings.append("No structured fields were recognized. Compare the extracted text with the original or enter the details yourself.")
        return {"pages": pages, "candidates": candidates, "warnings": warnings}

    classified = [(page_num, text, report_heading(text) or eye_report_heading(text)) for page_num, text in readable]
    headings = {heading for _, _, heading in classified if heading}
    report_type = ("MIXED_LAB" if headings <= {"BLOOD_LAB", "URINALYSIS"} else "MIXED_REPORT") if len(headings) > 1 else next(iter(headings), None)
    sections = [section for page_num, text, _ in classified for section in narrative_sections(text, page_num)][:5]
    numeric, qualitative, eyes, prescriptions = [], [], [], []
    has_lab_columns = False
    for page_num, text, heading in classified:
        if heading == "EYE_EXAM":
            eyes.extend(eye_findings(text, page_num))
            prescriptions.extend(eye_prescription_rows(text, page_num))
        if heading in NARRATIVE_TYPES:
            continue
        columns = any(lab_columns(line) for line in text.splitlines())
        if heading is None and not columns and headings & NARRATIVE_TYPES:
            continue
        has_lab_columns |= columns
        extracted = parse(text, kind, page_num)
        if heading is None and not columns and narrative_sections(text, page_num):
            extracted = [row for row in extracted if row["name"] in LAB_NAMES.values()]
        numeric.extend(extracted)
        if part := qualitative_lab_section(text, page_num, urine=heading == "URINALYSIS"):
            qualitative.append(part)
    inferred = infer_report_type(numeric)
    if report_type is None:
        report_type = "BLOOD_LAB" if numeric and has_lab_columns and inferred == "UNKNOWN" else inferred
    elif report_type == "BLOOD_LAB" and inferred != "UNKNOWN":
        report_type = inferred
    if numeric and has_lab_columns and report_type in NARRATIVE_TYPES - {"UNKNOWN"}:
        report_type = "MIXED_REPORT"
    candidates = numeric[:100] if report_type not in NARRATIVE_TYPES or report_type == "MIXED_REPORT" else []
    narrative = not candidates and (report_type in NARRATIVE_TYPES or bool(qualitative))
    out = {"pages": pages, "candidates": (candidates + prescriptions)[:100], "warnings": warnings, "report_type": report_type,
           "report_review_mode": "narrative" if narrative else "lab"}
    if eyes:
        out["eye_findings"] = eyes[:50]
    report_sections = (qualitative + (sections if narrative or report_type == "MIXED_REPORT" else []))[:5]
    if report_sections or narrative:
        out["report_sections"] = report_sections
    if prescriptions and not report_sections and not eyes:
        warnings.append("Medicine rows were recognized, but no clear eye findings were read. Check the original before confirming either.")
    if narrative and not report_sections and not eyes and not prescriptions:
        warnings.append("No labeled findings or impression were recognized. Compare the original and enter a private note; nothing is inferred.")
    elif not narrative and not candidates and not prescriptions:
        warnings.append("No clear numeric result and unit were recognized. Compare the extracted text with the original before entering values.")

    return out


if __name__ == "__main__":
    try:
        if sys.platform.startswith("linux"):
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (850_000_000, 850_000_000))
            resource.setrlimit(resource.RLIMIT_CPU, (55, 57))
        raw = sys.stdin.buffer.read(10 * 1024 * 1024 + 1)
        command, media, kind = sys.argv[1:]
        if command == "validate":
            if media == "application/pdf":
                pdf_pages(raw)
            else:
                with Image.open(io.BytesIO(raw)) as image:
                    if image.width * image.height > 24_000_000:
                        raise ValueError("Image is too large to process.")
                    image.verify()
            output = {"ok": True}
        else:
            output = extract(raw, media, kind)
    except FileNotFoundError:
        output = {"error": "Tesseract OCR is not installed on this server. Install Tesseract 5 or enter details manually."}
    except (TimeoutError, subprocess.TimeoutExpired, subprocess.CalledProcessError):
        output = {"error": "OCR could not finish. You can still enter details manually."}
    except ValueError as exc:
        # Limit messages to fixed validation wording.
        message = str(exc)
        allowed = {"Password-protected PDFs are unsupported.", "A PDF must have between 1 and 20 pages.", "Image is too large to process."}
        output = {"error": message if message in allowed else "The document could not be read."}
    except Exception:
        output = {"error": "The document could not be read. Check the file or enter details manually."}
    print(json.dumps(output))
