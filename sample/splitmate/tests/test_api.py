"""Checks the whole app from the outside, the way a browser uses it."""
import importlib

from fastapi.testclient import TestClient


def test_trip_from_start_to_finish(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITMATE_DB", str(tmp_path / "test.db"))
    main = importlib.import_module("app.main")
    client = TestClient(main.create_app())

    group_id = client.post("/api/groups", json={"name": "Goa", "members": ["Asha", "Ravi"]}).json()["id"]
    dinner = {"description": "Dinner", "amount_paise": 50000, "paid_by": "Asha"}
    assert client.post(f"/api/groups/{group_id}/expenses", json=dinner).status_code == 201

    payments = client.get(f"/api/groups/{group_id}/settlement").json()
    assert payments == [{"from_member": "Ravi", "to_member": "Asha", "amount_paise": 25000}]
    assert client.get("/api/groups/999").status_code == 404
    assert "SplitMate" in client.get("/").text
