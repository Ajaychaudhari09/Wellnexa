from io import BytesIO
import shutil

import fitz
import pytest
from PIL import Image, ImageDraw, ImageFont

from backend.ocr_worker import extract, parse


def _pdf(lines):
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 60), "\n".join(lines))
        return pdf.tobytes()


def test_inline_urinalysis_preserves_written_qualitative_and_numeric_results():
    report = extract(_pdf([
        "URINALYSIS REPORT", "Nitrite: Negative", "Protein: Trace", "Ketones: unreadable",
        "Specimen: Positive", "RBC 2 /HPF",
        "Reference ranges", "Protein: Negative", "Ketones: Negative",
        "Notes", "Glucose: Negative", "Interpretation", "Blood: Negative",
    ]), "application/pdf", "report")
    assert report["report_type"] == "URINALYSIS" and report["report_review_mode"] == "lab"
    [row] = report["candidates"]
    assert (row["name"], row["value"], row["unit"], row["source_page"]) == ("RBC", 2, "/HPF", 1)
    assert report["report_sections"] == [{
        "label": "Reported qualitative results", "text": "Nitrite: Negative\nProtein: Trace", "source_page": 1,
    }]


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract is required for scanned-image QA")
def test_scanned_wrapped_prescription_keeps_name_directions_and_trace():
    image = Image.new("RGB", (1850, 450), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=47)
    for i, text in enumerate(("SYNTHETIC PRESCRIPTION", "DemoDrops eye drops",
                              "Instill 1 drop twice daily at 8 AM and 8 PM for 5 days")):
        draw.text((55, 44 + 108 * i), text, fill="black", font=font)
    buffer = BytesIO()
    image.save(buffer, "PNG")
    result = extract(buffer.getvalue(), "image/png", "prescription")
    assert result["pages"][0]["mode"] == "OCR"
    [draft] = result["candidates"]
    assert draft["name"] == "DemoDrops" and draft["dose"] == "1 drop"
    assert draft["frequency"] == "twice daily at 8 AM and 8 PM" and draft["duration"] == "5 days"
    assert draft["source_page"] == 1 and "\nInstill 1 drop" in draft["source_text"]
    assert draft["status"] == "needs_review" and draft["linked_record_id"] is None


def test_wrapped_or_ranged_directions_are_not_guessed():
    result = parse("DemoDrug tablet\n\nTake 2 tablets\n"
                   "NextDrug capsule\nTake 1 to 2 capsules twice daily at 8 AM and 8 PM for 3-5 days if needed",
                   "prescription")
    assert len(result) == 2 and result[0]["dose"] == ""
    assert result[1]["dose"] == "1 to 2 capsules" and result[1]["duration"] == "3-5 days"
    assert result[1]["frequency"].endswith("if needed")
    [draft] = parse("DemoDrops eye drops: 1/2 drop once daily", "prescription")
    assert draft["dose"] == "1/2 drop"


def test_prescription_autofills_following_frequency_and_duration_without_crossing_rows():
    result = parse(
        "DemoDrops eye drops: Instill 1 drop\n"
        "Twice daily at 08:00 and 20:00\n"
        "For 5 days if needed\n"
        "NextDrug tablet: Take 1 tablet\n"
        "\n"
        "Once daily for 2 days",
        "prescription",
    )
    first, second = result
    assert (first["name"], first["dose"], first["frequency"], first["duration"]) == (
        "DemoDrops", "1 drop", "Twice daily at 08:00 and 20:00 if needed", "5 days",
    )
    assert "\nTwice daily" in first["source_text"] and "\nFor 5 days" in first["source_text"]
    assert second["name"] == "NextDrug" and not second["frequency"] and not second["duration"]


def test_prescription_continuation_does_not_absorb_another_medicine_line():
    first, second = parse(
        "DemoDrops eye drops: Instill 1 drop\n"
        "Once daily take 1 tablet of another medicine\n"
        "NextDrug tablet: Take 1 tablet",
        "prescription",
    )
    assert not first["frequency"]
    assert second["name"] == "NextDrug" and second["dose"] == "1 tablet"
