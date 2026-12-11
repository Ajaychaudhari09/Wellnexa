"""Build a name-only snapshot of clear single rows in India's 2022 Gazette."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

SHA256 = "203eb9706895cd8d4cd01fc625414ccff06d35324634ae110c3ec6e0efdad54c"
OUTPUT = Path(__file__).resolve().parents[1] / "frontend/src/rx-catalog/india-nlem-2022.json"
ROW = re.compile(r"^\s*((?:\d+\.){1,3}\d+)\s{2,}([A-Za-z0-9][A-Za-z0-9 /().,'’*-]{1,65}?)\s{2,}([PST](?:\s*,\s*[PST]){0,2})(?:\s{2,}|$)")
# No combination/dose extraction, ambiguous wrapped names, or regulatory categories.
EXCLUDE = re.compile(r"[()/+]|\b(?:and|with|or|acidic|vaccine|vaccines|antivenom|immunoglobulin|diagnostic|contrast|suture|test|testing|condom|iud|dialysis|plasma|blood|toxoid)\b", re.I)
PRINT_CORRECTIONS = {
    "acetylsalicylicacid": "Acetylsalicylic acid", "all-trans retinoicacid": "All-trans retinoic acid",
    "coagulation factorix": "Coagulation factor IX", "coagulation factorviii": "Coagulation factor VIII",
    "irinotecan hcltrihydrate": "Irinotecan HCl trihydrate",
    "medroxyprogesteroneacetate": "Medroxyprogesterone acetate", "oral rehydrationsalts": "Oral rehydration salts",
    "d- penicillamine": "D-penicillamine", "para- aminosalicylic acid": "Para-aminosalicylic acid",
}


def extract(text):
    names = {}
    for page in text.split("\f"):
        lines = page.splitlines()
        for i, line in enumerate(lines):
            if not (match := ROW.match(line)):
                continue
            name = " ".join(match[2].strip(" *").split())
            name = PRINT_CORRECTIONS.get(name.casefold(), name)
            following = lines[i + 1] if i + 1 < len(lines) else ""
            a, b = match.span(2)
            continuation = following[:a].isspace() and following[a:b+1].strip()
            if (len(name) < 2 or EXCLUDE.search(name) or continuation and not continuation.startswith("*")
                    or re.search(r"\b(?:mg|mcg|grams?|mL|IU|strength)\b|%", name)):
                continue
            names.setdefault(name.casefold(), name)
    if not {"paracetamol", "lignocaine", "salbutamol", "amoxicillin"} <= names.keys():
        raise ValueError("Did not recover the expected section names.")
    if not 250 <= len(names) <= 400:
        raise ValueError("Unexpected India reference snapshot size.")
    return sorted(names.values(), key=str.casefold)


if __name__ == "__main__":
    source = Path(sys.argv[1])
    if hashlib.sha256(source.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Gazette PDF must match the pinned NPPA download.")
    text = subprocess.check_output(["pdftotext", "-layout", "-f", "59", "-l", "108", str(source), "-"], text=True)
    names = extract(text)
    OUTPUT.write_text(json.dumps(names, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Extracted {len(names)} India essential medicine names.")
