"""Minimal metadata for approved narrative reports, separate from OCR text."""
from hashlib import sha256

from .store import put

KIND = "reviewed_report"
LABELS = {
    "EYE_EXAM": "Eye exam", "DEXA": "Bone density report", "BONE_XRAY": "Bone X-ray",
    "XRAY": "X-ray", "MRI": "MRI", "CT": "CT scan", "ECG": "ECG",
    "ECHOCARDIOGRAM": "Echocardiogram", "PATHOLOGY": "Pathology / biopsy report",
    "DISCHARGE_SUMMARY": "Discharge summary", "ULTRASOUND": "Ultrasound",
    "IMAGING": "Imaging report", "MIXED_REPORT": "Mixed report", "UNKNOWN": "Unclassified report",
}


def index_id(owner, document):
    return sha256(f"{KIND}:{owner}:{document}".encode()).hexdigest()[:32]


def synchronize(db, owner, doc):
    ident = index_id(owner, doc["id"])
    if not doc.get("reviewed_at"):
        db.execute("DELETE FROM entries WHERE id=? AND owner=? AND kind=?", (ident, owner, KIND))
        return
    put(db, owner, KIND, {"document": doc["id"], "report_type": doc.get("report_type", "UNKNOWN"),
                          "reviewed_at": doc["reviewed_at"]}, ident)
