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
DRUG_LINE = re.compile(r"^\s*(?:\d+[.)]\s*)?([\w][\w .+()/\-]{1,64}?)\s+(\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|IU))\s+(.{1,100})$", re.I)
FREQUENCY = re.compile(r"\b(?:once daily|twice daily|three times daily|once a day|every \d+ hours?|[01]-[01]-[01]|at bedtime|as needed)\b", re.I)
DURATION = re.compile(r"\b(?:for\s+)?(\d+\s+(?:days?|weeks?|months?))\b", re.I)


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
                "kind": "lab",
                "detected": detected,
                "confirmed": None,
                "user_corrected": False,
                "status": "needs_review",
                "confirmed_at": None,
                "linked_record_id": None,
            })
        elif kind == "prescription" and (match := DRUG_LINE.match(line)):
            name, dose, rest = match.groups()
            frequency, duration = FREQUENCY.search(rest), DURATION.search(rest)
            detected = {
                "name": name,
                "dose": dose,
                "frequency": frequency[0] if frequency else "",
                "duration": duration[1] if duration else "",
            }
            result.append({
                **detected,
                "candidate_id": make_candidate_id(page_num, idx, "prescription", detected),
                "source_page": page_num,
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
                text = page.get_text()[:20000]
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
    if not candidates:
        warnings.append("No structured values were found. Review the text or enter the details manually.")
    out = {"pages": pages, "candidates": candidates, "warnings": warnings}
    if kind == "report":
        out["report_type"] = infer_report_type(candidates)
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
