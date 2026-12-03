import pytest

from backend.operator_doctors import operator_url, perform_review


def test_operator_url_requires_named_postgresql_identity_and_host_verification():
    with pytest.raises(ValueError, match="named reviewer"):
        operator_url("postgresql://127.0.0.1/wellnexa")
    with pytest.raises(ValueError, match="verify-full"):
        operator_url("postgresql://doctor-review@example.invalid/wellnexa?sslmode=require")
    with pytest.raises(ValueError, match="explicit host"):
        operator_url("postgresql://doctor-review@example.invalid/wellnexa?hostaddr=127.0.0.1")
    local = "postgresql://synthetic-reviewer@127.0.0.1/wellnexa"
    remote = "postgresql://synthetic-reviewer@example.invalid/wellnexa?sslmode=verify-full"
    assert operator_url(local) == local
    assert operator_url(remote) == remote


def test_operator_command_has_parameterized_function_and_no_asserted_actor():
    from unittest.mock import MagicMock

    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = (42,)
    assert perform_review(
        conn, "a" * 32, "approved", name="Dr Example", issuer="Example State Council", registration="Y1-204",
        registry="nmc", identity_method="clinic_confirmation",
    ) == 42
    assert conn.execute.call_args.args == (
        "SELECT wellnexa_ops.review_doctor(%s,%s,%s,%s,%s,%s,%s,%s)",
        ("a" * 32, "approved", "Dr Example", "Example State Council", "Y1-204", "nmc", "clinic_confirmation", None),
    )
