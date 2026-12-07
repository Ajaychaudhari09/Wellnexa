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

import fitz
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 24_000_000
LAB_NAMES = {
    "hemoglobin": "Hemoglobin", "haemoglobin": "Hemoglobin", "hb": "Hemoglobin",
    "glucose": "Glucose", "fasting glucose": "Fasting glucose", "hba1c": "HbA1c",
    "platelets": "Platelets", "creatinine": "Creatinine", "total cholesterol": "Total cholesterol",
    "hdl": "HDL", "ldl": "LDL", "triglycerides": "Triglycerides", "tsh": "TSH",
    "wbc": "White blood cell count", "white blood cell count": "White blood cell count",
}
TEST = "|".join(sorted(map(re.escape, LAB_NAMES), key=len, reverse=True))
LAB_LINE = re.compile(rf"^\s*({TEST})\s*[:|]?\s+(-?\d+(?:\.\d+)?)\s*([%µμA-Za-z0-9/\^·]+)(?:\s+\(?(-?\d+(?:\.\d+)?)\s*[-–]\s*(-?\d+(?:\.\d+)?)\)?)?", re.I)
FREQUENCY = re.compile(r"\b(?:once daily|twice daily|three times daily|four times daily|once a day|every \d+ hours?|[01]-[01]-[01]|at bedtime|as needed)\b", re.I)
DURATION = re.compile(r"\b(?:for\s+)?(\d+\s+(?:days?|weeks?|months?))\b", re.I)
STRENGTH = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg\s*/\s*m[lL]|mcg|[µμ]g|mg|g|mL|IU|%)" r"(?![\w.])", re.I)
FORM = re.compile(r"\b(?:eye drops?|ear drops?|nasal (?:spray|drops?)|tablets?|capsules?|ointment|cream|gel|syrup|solution|suspension|injection)\b", re.I)
FORM_PREFIX = re.compile(r"^(Tab\.|Cap\.)\s+", re.I)
DOSE = re.compile(r"\b(?:\d+(?:\.\d+)?\s*(?:drops?|tablets?|capsules?|puffs?|sprays?)\b|(?:apply|instill|take)\s+(?:a thin layer|\d+(?:\.\d+)?\s*(?:mg|mcg|g|mL)\b))(?:\s+(?:in(?:to)?|to|on)\s+(?:the\s+)?(?:right eye|left eye|both eyes|affected area))?", re.I)
EYE_HEADER = re.compile(r"\b(?:ophthalmology|optometry|eye\s+(?:report|exam(?:ination)?)|spectacle\s+prescription|refraction|tonometry|visual\s+acuity)\b", re.I)
EYE_SIDE = r"(?P<side>OD|OS|OU|right eye|left eye|both eyes)"
EYE_LABEL = r"(?P<label>visual acuity|VA|IOP|intraocular pressure|sphere|sph|cylinder|cyl|axis|add)"
EYE_VALUE = r"(?P<value>\d{1,3}/\d{1,3}|[+\-−]?\d{1,3}(?:\.\d{1,3})?)"
EYE_UNIT = r"(?P<unit>mm\s*Hg|diopt(?:er|re)s?|D|degrees?|deg|°)"
EYE_PATTERNS = (
    re.compile(rf"^\s*{EYE_SIDE}\b\s*[:|\-]?\s+{EYE_LABEL}\b\s*[:=|]?\s*{EYE_VALUE}\s*{EYE_UNIT}?\s*$", re.I),
    re.compile(rf"^\s*{EYE_LABEL}\b\s+{EYE_SIDE}\b\s*[:=|]?\s*{EYE_VALUE}\s*{EYE_UNIT}?\s*$", re.I),
)
EYE_SIDES = {"od": "Right eye (OD)", "os": "Left eye (OS)", "ou": "Both eyes (OU)", "right eye": "Right eye", "left eye": "Left eye", "both eyes": "Both eyes"}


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


def medicine_line(line):
    # Only suggest a printed name on a row anchored by a medication form or strength.
    # A strength adjacent to the name is not a patient dose.
    content = re.sub(r"^\s*(?:\d+[.)]\s*|Rx\s*:\s*)", "", line, flags=re.I).strip()
    prefixed_form = FORM_PREFIX.match(content)
    if prefixed_form:
        content = content[prefixed_form.end():]
    dose = DOSE.search(content)
    frequency = FREQUENCY.search(content)
    duration = DURATION.search(content)
    boundaries = [m.start() for m in (dose, frequency, duration) if m]
    head = content[:min(boundaries, default=len(content))].strip(" \t:;,–—-")
    strength, form = STRENGTH.search(head), FORM.search(head)
    if not (strength or form or prefixed_form) or not (boundaries or form or prefixed_form):
        return None
    # Strength and dosage form are literal source fields, in either order.
    name = head
    for part in sorted((m for m in (strength, form) if m), key=lambda m: m.start(), reverse=True):
        name = name[:part.start()] + " " + name[part.end():]
    name = " ".join(name.strip(" \t:;,–—-").split())
    if not re.fullmatch(r"[^\W\d_][\w .+()/-]{1,64}", name) or re.search(
        r"\b(?:weight|height|allerg(?:y|ies)|follow[- ]?up|diagnosis|patient|signature|quantity|dispense|instructions|recommended|recheck|continue|review|stop)\b", name, re.I
    ):
        return None
    return {"name": name, "strength": strength[0] if strength else "",
            "form": form[0] if form else prefixed_form[1] if prefixed_form else "",
            "dose": dose[0] if dose else "", "frequency": frequency[0] if frequency else "",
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


def scan(image, stop):
    grey = ImageOps.autocontrast(image.convert("L"))
    pixels = io.BytesIO()
    grey.save(pixels, format="PNG")
    cmd = resolve_tesseract()
    result = subprocess.run([cmd, "stdin", "stdout", "-l", os.getenv("WELLNEXA_OCR_LANG", "eng"), "tsv"],
                            input=pixels.getvalue(), capture_output=True, check=True,
                            timeout=max(1, stop - time.monotonic()), env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    lines, scores = {}, []
    for line in result.stdout.decode("utf-8", errors="replace").splitlines()[1:]:
        parts = line.split("\t", 11)
        if len(parts) == 12 and parts[11].strip() and float(parts[10]) >= 0:
            key = tuple(parts[1:5])
            lines.setdefault(key, []).append(parts[11])
            scores.append(float(parts[10]))
    return "\n".join(" ".join(words) for words in lines.values()), round(sum(scores) / len(scores), 1) if scores else 0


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
    if "tsh" in names:
        return "THYROID"
    return "UNKNOWN"


def parse(text, kind, page_num=1):
    result = []
    for idx, line in enumerate(text.splitlines()):
        if kind == "report" and (match := LAB_LINE.match(line)):
            label, value, unit, low, high = match.groups()
            detected = {
                "name": LAB_NAMES[label.casefold()],
                "value": float(value),
                "unit": unit,
                "low": float(low) if low else None,
                "high": float(high) if high else None,
            }
            result.append({
                **detected,
                "candidate_id": make_candidate_id(page_num, idx, "lab", detected),
                "source_page": page_num,
                "source_text": line.strip()[:240],
                "kind": "lab",
                "detected": detected,
                "confirmed": None,
                "user_corrected": False,
                "status": "needs_review",
                "confirmed_at": None,
                "linked_record_id": None,
            })
        elif kind == "prescription" and (detected := medicine_line(line)):
            result.append({
                **detected,
                "candidate_id": make_candidate_id(page_num, idx, "prescription", detected),
                "source_page": page_num,
                "source_text": line.strip()[:240],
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
                if text.strip():
                    pages.append({"text": text, "confidence": None, "mode": "PDF text"})
                    continue
                scale = min(2, 1900 / max(page.rect.width, page.rect.height, 1))
                pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY, alpha=False)
                text, confidence = scan(Image.frombytes("L", (pix.width, pix.height), pix.samples), stop)
                pages.append({"text": text[:20000], "confidence": confidence, "mode": "OCR"})
    else:
        with Image.open(io.BytesIO(raw)) as image:
            if image.width * image.height > 24_000_000:
                raise ValueError("Image is too large to process.")
            text, confidence = scan(ImageOps.exif_transpose(image), stop)
            pages.append({"text": text[:20000], "confidence": confidence, "mode": "OCR"})
    candidates = [candidate for page_num, page in enumerate(pages, 1)
                  if page["confidence"] is None or page["confidence"] >= 60
                  for candidate in parse(page["text"], kind, page_num)][:100]
    warnings = [f"Page {i + 1} needs manual review." for i, page in enumerate(pages)
                if not page["text"].strip() or (page["confidence"] is not None and page["confidence"] < 60)]
    eye_report = kind == "report" and any(EYE_HEADER.search(page["text"]) for page in pages)
    eyes = [finding for page_num, page in enumerate(pages, 1)
            if page["confidence"] is None or page["confidence"] >= 60
            for finding in eye_findings(page["text"], page_num)][:50] if eye_report else []
    if not candidates and not eyes:
        warnings.append("No structured fields were recognized. Compare the extracted text with the original or enter the details yourself.")
    out = {"pages": pages, "candidates": candidates, "warnings": warnings}
    if kind == "report":
        out["report_type"] = "EYE_EXAM" if eye_report else infer_report_type(candidates)
        if eyes:
            out["eye_findings"] = eyes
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
