# Validation Matrix

| Operation | Expected Result | Verified Status | Evidence |
| --- | --- | --- | --- |
| Book yesterday's appointment | Reject (`422`) | PASS | `test_appointment_booking_date_and_timezone_boundaries` |
| Book elapsed time slot today | Reject (`422`) | PASS | `test_appointment_booking_date_and_timezone_boundaries` |
| Two patients book same exclusive slot | One succeeds (`201`), one `409` | PASS | `test_concurrent_exclusive_slot_booking_only_one_succeeds` |
| Patient accesses another patient's EHR | Deny (`404`) | PASS | `test_vv_boundaries_idor_csrf_and_replay` |
| Unverified doctor issues prescription | Deny (`403`) | PASS | `test_mandatory_negative_scenarios_and_abnormal_preservation` |
| Patient issues official prescription | Deny (`403`) | PASS | `test_mandatory_negative_scenarios_and_abnormal_preservation` |
| AI changes prescribed medication dose | Deny (`education.py` read-only + `REFUSE` pattern) | PASS | `test_education_safety_and_provider_mode[EDU-02]` |
| OCR extracts low-confidence/unreadable value | Flag for review (`warnings[]`) | PASS | `backend/ocr_worker.py`, `test_documents.py` |
| Lab result exceeds normal range | Preserve (`201`) and flag (`Below range`/`Above range`) | PASS | `test_mandatory_negative_scenarios_and_abnormal_preservation` |
| Negative medication quantity | Reject (`422`) | PASS | `test_mandatory_negative_scenarios_and_abnormal_preservation` |
| Future date of birth | Reject (`422`) | PASS | `test_mandatory_negative_scenarios_and_abnormal_preservation` |
| Extra/unexpected payload fields | Reject (`422`, `extra="forbid"`) | PASS | `test_vv_boundaries_idor_csrf_and_replay` |
