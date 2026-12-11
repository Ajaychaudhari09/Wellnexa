"""A patient-facing summary, not a system backup or a dump of stored payloads."""
import io
from datetime import datetime, timezone
from math import isfinite
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import care
from .store import entries

NOTICE = "Private health information. This downloaded file is not encrypted. Keep it somewhere secure."
KINDS = ("profile", "lab", "vital", "medicine", "prescription", "food", "fitness", "mood", "reminder", "condition")
UNITS = {
    "steps": "steps", "exercise": "min", "sleep": "hr", "water": "L", "weight": "kg",
    "distance": "km", "active_calories": "kcal", "active_minutes": "min",
    "systolic": "mmHg", "diastolic": "mmHg", "pulse": "bpm", "glucose": "mg/dL",
}


def timestamp(value, tz=timezone.utc):
    if type(value) not in (int, float) or not isfinite(value):
        return None
    try:
        return datetime.fromtimestamp(value, tz).isoformat(timespec="minutes")
    except (OverflowError, ValueError, OSError):
        return None


def cell(value):
    if type(value) is str:
        return "".join(ch for ch in value if ch.isprintable() or ch in "\t\n")
    if type(value) is int or (type(value) is float and isfinite(value)):
        return value
    return None


def table(title, columns, rows):
    return {"title": title, "columns": [{"key": key, "label": label} for key, label in columns],
            "rows": [{key: cell(row.get(key)) for key, _ in columns} for row in rows]}


def collect(db, user, clock):
    # Only fetch allowlisted kinds and the signed-in patient's appointments.
    # Do not fetch unreviewed OCR or original documents, journal/chat text, audit entries,
    # consent metadata, user identity, access grants, or device/session data.
    by_kind = {key: [] for key in KINDS}
    for row in entries(db, user["id"], KINDS):
        by_kind[row["kind"]].append(row)
    profile = by_kind["profile"][0] if by_kind["profile"] else {}
    try:
        zone = ZoneInfo(profile.get("timezone", "Asia/Kolkata"))
    except (TypeError, ValueError, ZoneInfoNotFoundError):
        zone = timezone.utc

    def visits():
        for visit in care.appointments(db, user):
            visit_type = ("Simulation only" if visit.get("demo_booking") == "simulation" else
                          "WellNexa booking" if visit.get("doctor") else "External visit")
            yield {"time": timestamp(visit.get("when"), zone), "type": visit_type, "status": visit.get("status")}

    def foods():
        for food in by_kind["food"]:
            macros = food.get("nutrients", {})
            yield {**food, **{key: macros.get(key) for key in ("kcal", "protein", "carbs", "fat")}}

    def drugs():
        for prescription in by_kind["prescription"]:
            for drug in prescription.get("medicines", []):
                yield {**drug, "date": (timestamp(prescription.get("created"), zone) or "")[:10]}

    def metrics(kind):
        return [{**row, "unit": UNITS.get(row.get("metric"))} for row in by_kind[kind]]

    tables = {
        "profile": table("Health profile", (("height", "Height (cm)"), ("weight", "Weight (kg)"),
            ("diet", "Diet preference"), ("activity", "Activity level"), ("calories", "Daily calorie target")),
            [profile] if profile else []),
        "lab_results": table("Saved lab results", (("day", "Result date"), ("name", "Test"), ("value", "Value"),
            ("unit", "Unit"), ("low", "Printed low"), ("high", "Printed high")),
            by_kind["lab"]),
        "vital_readings": table("Vital readings", (("day", "Date"), ("metric", "Measure"), ("value", "Value"),
            ("unit", "Unit")), metrics("vital")),
        "medicines": table("Medicine schedules", (("name", "Medicine"), ("dose", "Dose"),
            ("frequency", "Frequency"), ("start", "Starts"), ("end", "Ends"), ("status", "Status")), by_kind["medicine"]),
        "prescriptions": table("Saved prescriptions", (("date", "Saved on"), ("name", "Medicine"), ("dose", "As recorded"),
            ("frequency", "Frequency"), ("duration", "Duration")), drugs()),
        "nutrition": table("Food logs", (("day", "Date"), ("meal", "Meal"), ("food", "Food"),
            ("kcal", "kcal"), ("protein", "Protein (g)"), ("carbs", "Carbs (g)"), ("fat", "Fat (g)")), foods()),
        "fitness": table("Fitness and lifestyle", (("day", "Date"), ("metric", "Measure"),
            ("value", "Value"), ("unit", "Unit")), metrics("fitness")),
        "wellness": table("Wellness check-ins", (("day", "Date"), ("mood", "Mood (1–5)"),
            ("stress", "Stress (1–5)")), by_kind["mood"]),
        "appointments": table("Appointments", (("time", "Local time"), ("type", "Type"),
            ("status", "Status")), visits()),
        "reminders": table("Saved reminder schedules", (("time", "First time"), ("category", "Category"),
            ("repeat", "Repeat")), [
            {"time": timestamp(item.get("when"), zone), "category": item.get("category"),
             "repeat": item.get("repeat", "once")} for item in by_kind["reminder"]
        ]),
        "conditions": table("Saved conditions", (("name", "Condition"), ("diagnosed_date", "Recorded diagnosis date"),
            ("status", "Status")), by_kind["condition"]),
    }
    return {"schema_version": 1, "exported_at": timestamp(clock), "privacy_notice": NOTICE, "tables": tables}


def pdf(data):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    result = io.BytesIO()
    doc = SimpleDocTemplate(result, pagesize=A4, leftMargin=36, rightMargin=36,
                            topMargin=36, bottomMargin=36, title="WellNexa health summary")
    styles = getSampleStyleSheet()
    text_style = ParagraphStyle("ExportCell", fontSize=9, leading=12, splitLongWords=1)
    head_style = ParagraphStyle("ExportHeader", parent=text_style, fontName="Helvetica-Bold", textColor=colors.white)
    story = [
        Paragraph("WellNexa health summary", styles["Title"]),
        Paragraph(escape(NOTICE), styles["BodyText"]),
        Paragraph("Exported: " + escape(data["exported_at"] or ""), styles["BodyText"]),
        Spacer(1, 13),
    ]

    def paragraph(value, style):
        return Paragraph(escape(str(value if value is not None else "–")).replace("\n", "<br/>"), style)

    for section in data["tables"].values():
        if not section["rows"]:
            continue
        story.append(Paragraph(escape(section["title"]), styles["Heading2"]))
        columns = section["columns"]
        grid = [[paragraph(column["label"], head_style) for column in columns]]
        grid.extend([paragraph(row[column["key"]], text_style) for column in columns] for row in section["rows"])
        table_item = LongTable(grid, colWidths=[doc.width / len(columns)] * len(columns), repeatRows=1)
        table_item.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#43346A")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, colors.HexColor("#F4F1F8"))),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#DDD7E8")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.extend((table_item, Spacer(1, 9)))
    if not any(section["rows"] for section in data["tables"].values()):
        story.append(Paragraph("No saved records are included yet.", styles["BodyText"]))

    def footer(canvas, _):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#4E465C"))
        canvas.drawString(36, 20, "Private health information")
        canvas.drawRightString(A4[0] - 36, 20, f"Page {canvas.getPageNumber()}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return result.getvalue()
