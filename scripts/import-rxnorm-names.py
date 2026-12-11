"""Rebuild the local medicine name snapshot from NLM's public Prescribable API."""
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen

SOURCE = "https://rxnav.nlm.nih.gov/REST/Prescribe/allconcepts.json?tty=IN"
TARGET = Path(__file__).resolve().parents[1] / "frontend" / "src" / "rx-catalog"
GROUPS = ("a-f", "g-l", "m-r", "s-z")


def main():
    if len(sys.argv) > 1:
        payload = json.loads(Path(sys.argv[1]).read_text())
    else:
        with urlopen(SOURCE, timeout=30) as response:
            payload = json.load(response)
    names = {row["name"].strip() for row in payload["minConceptGroup"]["minConcept"]
             if row.get("tty") == "IN" and isinstance(row.get("name"), str)}
    names = sorted((name for name in names if len(name) <= 120 and re.fullmatch(r"[a-z][^\r\n]*", name, re.I)), key=str.casefold)
    if len(names) < 1000:
        raise ValueError("Unexpectedly few ingredient names; leave the previous snapshot alone.")
    TARGET.mkdir(parents=True, exist_ok=True)
    for span in GROUPS:
        rows = [name for name in names if span[0] <= name[0].lower() <= span[-1]]
        (TARGET / ("rx-" + span + ".json")).write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
