from backend.food_label import parse_label
from backend.ocr_worker import parse


def test_report_keeps_readable_results_with_final_flags_and_noisy_labels():
    rows = parse("Hemoglobin 11.4 g/dL 12.0-15.5 L\nGlucose, fasting, 104 mg/dL 70-99 H\n"
                 "Creatinine  i  0.82 mg/dL 0.50-1.10\nTroponin I 0.01 ng/mL\n"
                 "Ferritin 9 ng/mL 15-150 als", "report")
    assert [x["name"] for x in rows] == ["Hemoglobin", "Fasting glucose", "Creatinine", "Troponin I"]
    assert (rows[0]["value"], rows[0]["low"], rows[0]["high"]) == (11.4, 12, 15.5)
    assert rows[2]["possible_ocr_character_correction"] and "Creatinine  i" in rows[2]["source_text"]


def test_legacy_prescription_reads_literal_schedule_but_never_guesses_dose():
    source = "Rx Amoxicillin 250 mg tablets # 42\nTT tablets p.o. Tid: X 7 days"
    [draft] = parse(source, "prescription")
    assert tuple(draft[k] for k in ("name", "strength", "dose", "frequency", "duration")) == (
        "Amoxicillin", "250 mg", "", "Tid", "7 days")
    assert "TT tablets" in draft["source_text"] and draft["linked_record_id"] is None
    [clear] = parse(source.replace("TT tablets", "2 tablets"), "prescription")
    assert clear["dose"] == "2 tablets"
    [detached] = parse(source.replace("# 42\n", "# 42\n\n"), "prescription")
    assert not any(detached[k] for k in ("dose", "frequency", "duration"))


def test_label_retry_only_fills_corroborated_missing_gram_units():
    primary = "Nutrition per 100g\nEnergy 40 kcal\nFat 1.29\nFibre 1.19\nof which sugars 1.29\nProtein 2.59"
    secondary = "Nutrition per 100g\nEnergy 40 kcal\nFibre 1.1g\nwhich sugars 1,2g\nProtein 25g\nSalt 0.5g"
    assert parse_label(primary, unit_review_text=secondary)["nutrients"] == {"kcal": 40, "fiber": 1.1, "sugars": 1.2}
    for conflict in (secondary.replace("100g", "100ml"), secondary.replace("40 kcal", "49 kcal")):
        assert parse_label(primary, unit_review_text=conflict)["nutrients"] == {"kcal": 40}
    assert "fiber" not in parse_label(primary + "\nFibre 1.89", unit_review_text=secondary)["nutrients"]
