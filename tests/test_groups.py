import os

from fastapi.testclient import TestClient

from app.main import create_app


def test_creates_a_group(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    client = TestClient(create_app())
    response = client.post(
        "/groups",
        json={"name": "Friday dinner", "participants": ["Dev", "Rhea", "Asha"]},
    )
    assert response.status_code == 201
    assert response.json()["name"] == "Friday dinner"


def test_rejects_blank_names_and_preserves_apostrophe(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    client = TestClient(create_app())

    blank = client.post("/groups", json={"name": " ", "participants": ["Asha"]})
    assert blank.status_code in (400, 422)

    blank_participant = client.post(
        "/groups",
        json={"name": "Dinner", "participants": [" "]},
    )
    assert blank_participant.status_code in (400, 422)

    created = client.post(
        "/groups",
        json={"name": "Dinner", "participants": ["O'Brien", "Asha"]},
    )
    assert created.status_code == 201
    assert created.json()["participants"] == ["O'Brien", "Asha"]


def test_missing_group_is_not_found(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    client = TestClient(create_app())
    assert client.get("/groups/999/settlement").status_code == 404


def test_names_are_preserved_as_given(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    client = TestClient(create_app())
    created = client.post(
        "/groups",
        json={"name": "  Friday dinner  ", "participants": ["  Asha  ", "O'Brien"]},
    )
    assert created.status_code == 201
    assert created.json()["name"] == "  Friday dinner  "
    assert created.json()["participants"] == ["  Asha  ", "O'Brien"]


def test_group_rejects_duplicate_participants(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    client = TestClient(create_app())
    response = client.post(
        "/groups",
        json={"name": "Dinner", "participants": ["Asha", "Asha"]},
    )
    assert response.status_code in (400, 422)


def test_group_rejects_missing_participants(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    client = TestClient(create_app())
    for payload in (
        {"name": "Dinner"},
        {"name": "Dinner", "participants": []},
        {"name": "Dinner", "participants": "Asha"},
    ):
        response = client.post("/groups", json=payload)
        assert response.status_code in (400, 422)


def test_retrieves_created_group(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    client = TestClient(create_app())
    created = client.post(
        "/groups",
        json={"name": "Trip", "participants": ["Asha", "Dev"]},
    )
    group_id = created.json()["id"]
    retrieved = client.get(f"/groups/{group_id}")
    assert retrieved.status_code == 200
    assert retrieved.json() == {
        "id": group_id,
        "name": "Trip",
        "participants": ["Asha", "Dev"],
    }
