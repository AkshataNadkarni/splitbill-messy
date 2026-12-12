import os

import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.config import currency_label, database_path
from app.currency_utils import format_rupees
from app.db import get_conn
from app.exceptions import swallow
from app.ledger import net_balances
from app.main import create_app
from app.models import expense_payload, group_payload, transfer_payload
from app.notifications import format_summary
from app.routes_expenses import _check_expense
from app.routes_groups import _require_name


def test_config_defaults_and_environment_overrides(monkeypatch, tmp_path):
    monkeypatch.delenv("SPLITBILL_DB", raising=False)
    monkeypatch.delenv("SPLITBILL_CURRENCY", raising=False)
    monkeypatch.delenv("CURRENCY", raising=False)
    assert database_path() == "splitbill.db"
    assert currency_label() == "Rs"

    db_path = os.path.join(tmp_path, "custom.db")
    monkeypatch.setenv("SPLITBILL_DB", db_path)
    monkeypatch.setenv("SPLITBILL_CURRENCY", "INR")
    assert database_path() == db_path
    assert currency_label() == "INR"

    monkeypatch.delenv("SPLITBILL_CURRENCY")
    monkeypatch.setenv("CURRENCY", "CAD")
    assert currency_label() == "CAD"


def test_db_path_environment_fallback(monkeypatch, tmp_path):
    monkeypatch.delenv("SPLITBILL_DB", raising=False)
    db_path = os.path.join(tmp_path, "legacy.db")
    monkeypatch.setenv("DB_PATH", db_path)
    conn = get_conn()
    try:
        assert conn.execute("SELECT COUNT(*) FROM groups").fetchone()[0] == 0
    finally:
        conn.close()


def test_format_rupees_accepts_a_rupee_string():
    assert format_rupees("12.34") == "12.34"


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {"payer": " ", "amount": "1.00"},
        {"payer": 1, "amount": "1.00"},
        {"payer": "Unknown", "amount": "1.00"},
        {"payer": "Asha", "amount": "0.00"},
        {"payer": "Asha", "amount": "1.00", "description": 1},
        {"payer": "Asha", "amount": "1.00", "participants": "Asha"},
        {"payer": "Asha", "amount": "1.00", "participants": [None]},
        {"payer": "Asha", "amount": "1.00", "participants": ["Asha", "Asha"]},
    ],
)
def test_expense_validation_rejects_invalid_fields(payload):
    with pytest.raises(ValueError):
        _check_expense(payload, ["Asha", "Dev"])


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {"name": " "},
        {"name": "Dinner"},
        {"name": "Dinner", "participants": []},
        {"name": "Dinner", "participants": "Asha"},
        {"name": "Dinner", "participants": [1]},
        {"name": "Dinner", "participants": [" "]},
        {"name": "Dinner", "participants": ["Asha", "Asha"]},
    ],
)
def test_group_validation_rejects_invalid_payloads(payload):
    with pytest.raises(ValueError):
        _require_name(payload)


def test_payload_builders_copy_participants():
    participants = ["Asha", "Dev"]
    group = group_payload(1, "Dinner", participants)
    expense = expense_payload(2, "Asha", "10.00", "cab", participants)
    transfer = transfer_payload("Dev", "Asha", "5.00")

    participants.append("Rhea")
    assert group == {"id": 1, "name": "Dinner", "participants": ["Asha", "Dev"]}
    assert expense == {
        "id": 2,
        "payer": "Asha",
        "amount": "10.00",
        "description": "cab",
        "participants": ["Asha", "Dev"],
    }
    assert transfer == {"from": "Dev", "to": "Asha", "amount": "5.00"}


def test_format_summary_with_and_without_transfers(monkeypatch):
    monkeypatch.delenv("CURRENCY", raising=False)
    monkeypatch.setenv("SPLITBILL_CURRENCY", "INR")
    assert format_summary("Dinner", []) == "Dinner is settled"
    assert format_summary(
        "Dinner",
        [{"from": "Dev", "to": "Asha", "amount": "5.00"}],
    ) == "Dinner | Dev pays Asha INR 5.00"


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (LookupError("missing"), 404),
        (ValueError("invalid"), 422),
        (TypeError("invalid"), 422),
        (RuntimeError("unexpected"), 500),
    ],
)
def test_swallow_translates_errors(error, status):
    @swallow
    def broken():
        raise error

    response = broken()

    assert isinstance(response, JSONResponse)
    assert response.status_code == status


def test_api_errors_database_text_and_summaries(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "api.db"))
    monkeypatch.setenv("SPLITBILL_CURRENCY", "Rs")
    client = TestClient(create_app())

    assert client.get("/groups/999").status_code == 404
    assert client.get("/groups/999/settlement").status_code == 404
    assert client.get("/groups/999/summary").status_code == 404
    assert client.post(
        "/groups/999/expenses",
        json={"payer": "Asha", "amount": "1.00"},
    ).status_code == 404

    created = client.post(
        "/groups",
        json={"name": "O'Brien dinner", "participants": ["O'Brien", "Dev"]},
    )
    assert created.status_code == 201
    group_id = created.json()["id"]
    assert client.get(f"/groups/{group_id}").json()["name"] == "O'Brien dinner"
    assert client.get(f"/groups/{group_id}/summary").json() == {
        "summary": "O'Brien dinner is settled"
    }

    expense = client.post(
        f"/groups/{group_id}/expenses",
        json={
            "payer": "O'Brien",
            "amount": "10.00",
            "description": "friend's cab",
            "participants": ["O'Brien", "Dev"],
        },
    )
    assert expense.status_code == 201
    assert expense.json()["description"] == "friend's cab"
    assert client.get(f"/groups/{group_id}/summary").json() == {
        "summary": "O'Brien dinner | Dev pays O'Brien Rs 5.00"
    }


def test_ledger_rejects_an_unbalanced_journal(monkeypatch):
    monkeypatch.setattr("app.ledger._shares", lambda _journal, _total, _people: [0])

    with pytest.raises(RuntimeError, match="ledger does not balance"):
        net_balances(
            [{"participants": ["Asha"], "amount": "1.00", "payer": "Asha"}]
        )
