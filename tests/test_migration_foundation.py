import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest

pytest.importorskip("sqlalchemy")
pytest.importorskip("alembic")

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from backend.schema_models import baseline_metadata as metadata

revision_file = Path(__file__).parents[1] / "migrations/versions/0001_wellnexa_baseline.py"
spec = importlib.util.spec_from_file_location("wellnexa_baseline", revision_file)
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)


def test_metadata_covers_pg_baseline():
    assert set(metadata.tables) == set(baseline.APP_TABLES)
    assert len(metadata.tables) == 14
    assert sum(len(table.columns) for table in metadata.tables.values()) == 75
    dialect = postgresql.dialect()
    ddl = "\n".join(str(CreateTable(t).compile(dialect=dialect)) for t in metadata.sorted_tables)
    indexes = {i.name: str(CreateIndex(i).compile(dialect=dialect))
               for t in metadata.tables.values() for i in t.indexes}
    assert len(indexes) == 9
    assert "BIGSERIAL" in ddl
    assert "version INTEGER" in ddl
    assert "storage_path TEXT" in ddl
    assert "REFERENCES users (id) ON DELETE SET NULL" in ddl
    assert "CREATE UNIQUE INDEX" in indexes["doctor_slot"]
    assert "WHERE status IN ('requested','approved','scheduled')" in indexes["patient_slot"]


def test_existing_table_aborts_before_ddl(monkeypatch):
    bind = Mock()
    bind.dialect.name = "postgresql"
    monkeypatch.setattr(baseline.op, "get_bind", lambda: bind)
    inspector = Mock()
    inspector.has_table.side_effect = lambda name, **_: name == "users"
    monkeypatch.setattr(baseline, "inspect", lambda _: inspector)
    with pytest.raises(RuntimeError, match="Existing WellNexa objects"):
        baseline.upgrade()
    assert bind.exec_driver_sql.call_count == 1  # only the transaction-scoped lock
    with pytest.raises(RuntimeError, match="intentionally disabled"):
        baseline.downgrade()
