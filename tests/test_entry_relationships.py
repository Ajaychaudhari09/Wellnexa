from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend import main, store

HEAD = {"X-WellNexa-Request": "1"}


@pytest.fixture
def accounts(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "STATE", tmp_path)
    with TestClient(main.app, headers=HEAD) as owner, TestClient(main.app, headers=HEAD) as other:
        def register(client):
            response = client.post("/api/auth/register", json={
                "name": "Synthetic QA patient", "email": f"qa-{uuid4().hex}@example.invalid",
                "password": "Synthetic-QA-724!", "role": "patient",
            })
            assert response.status_code == 201, response.text
            return response.json()["id"]
        yield owner, register(owner), register(other)


@pytest.mark.parametrize("source_deleted", [False, True])
def test_delete_optional_prescription_link_keeps_schedule_and_history(accounts, source_deleted):
    owner, owner_id, other_id = accounts
    doc = None
    with store.connect() as db:
        if source_deleted:
            doc = store.put(db, owner_id, "document", {"type": "prescription", "name": "Synthetic.pdf"})
            db.execute("INSERT INTO documents(id,body,state) VALUES(?,?,?)", (doc, b"synthetic", "done"))
    rx_response = owner.post("/api/health/prescriptions", json={
        "document": doc, "medicines": [{"name": "Synthetic med", "dose": "1 unit",
                                         "frequency": "daily", "duration": "one day"}],
    })
    assert rx_response.status_code == 201, rx_response.text
    rx = rx_response.json()["id"]
    date = owner.get("/api/health/workspace").json()["today"]
    medicine = {"name": "Synthetic med", "dose": "1 unit", "frequency": "daily",
                "start": date, "end": date, "times": ["23:59"], "prescription": rx}
    response = owner.post("/api/health/medicines", json=medicine)
    assert response.status_code == 201, response.text
    med = response.json()["id"]
    with store.connect() as db:
        # A synthetic old orphan and an intentionally inconsistent fixture in
        # another owner scope must not be rewritten by clearing this link.
        old_orphan = store.put(db, owner_id, "medicine", {**medicine, "prescription": uuid4().hex})
        other_med = store.put(db, other_id, "medicine", medicine)
        event = store.put(db, owner_id, "dose_event", {"medicine": med, "day": date, "changed": store.now()})
    assert owner.delete("/api/health/record/" + (doc if source_deleted else rx)).status_code == 200
    assert owner.post("/api/health/medicines", json=medicine).status_code == 404
    with store.connect(write=False) as db:
        assert not store.entries(db, owner_id, ["prescription"])
        own_records = {row["id"]: row for row in store.entries(db, owner_id, ["medicine", "dose_event"])}
        assert own_records[med]["prescription"] is None and own_records[med]["dose"] == "1 unit"
        assert own_records[event]["medicine"] == med
        assert own_records[old_orphan]["prescription"] is not None
        assert store.entries(db, other_id, ["medicine"])[0]["id"] == other_med
        assert store.entries(db, other_id, ["medicine"])[0]["prescription"] == rx
        if doc:
            assert db.execute("SELECT id FROM documents WHERE id=?", (doc,)).fetchone() is None
    current = owner.get("/api/health/workspace").json()
    assert {row["id"]: row["prescription"] for row in current["rows"] if row["kind"] == "medicine"} == {
        med: None, old_orphan: None,
    }
    assert any(item["id"].startswith("dose." + med + ".") for item in current["reminders"])


def test_entry_upsert_cannot_replace_another_scope_and_kind(accounts):
    _, owner_id, other_id = accounts
    with store.connect() as db:
        ident = store.put(db, owner_id, "profile", {"name": "Before"})
        store.put(db, owner_id, "profile", {"name": "Original"}, ident)
        for owner, kind in ((other_id, "profile"), (owner_id, "notes")):
            with pytest.raises(RuntimeError, match="owner or type"):
                store.put(db, owner, kind, {"name": "Invalid replacement"}, ident)
        assert store.entries(db, owner_id, ["profile"])[0]["name"] == "Original"
        assert not store.entries(db, other_id, ["profile"])
