import pytest

from backend.operator_patients import checked_url

REF = "abcdefghijklmnopqrst"


def test_named_patient_operator_accepts_only_expected_supabase_tls_endpoint():
    direct = f"postgresql://qa_reviewer@db.{REF}.supabase.co/postgres?sslmode=verify-full"
    assert checked_url(direct, REF) == direct
    session = f"postgresql://qa_reviewer.{REF}@aws-0-region.pooler.supabase.com:5432/postgres?sslmode=verify-full"
    assert checked_url(session, REF) == session
    for unsafe in (
        session.replace(":5432", ":6543"),
        direct.replace("verify-full", "require"),
        direct.replace("qa_reviewer", "postgres"),
        direct.replace(REF, "zyxwvutsrqponmlkjihg"),
        direct + "&hostaddr=127.0.0.1",
        direct.replace(f"db.{REF}.supabase.co", "localhost"),
    ):
        with pytest.raises(ValueError):
            checked_url(unsafe, REF)
