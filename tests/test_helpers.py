import os

import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.config import currency_label, database_path
from app.currency_utils import as_money, round_rupees, to_float
from app.exceptions import swallow
from app.ledger import net_balances
from app.main import create_app
from app.notifications import format_summary
from app.routes_expenses import _check_expense
from app.routes_groups import _require_name


def test_config_defaults_and_overrides(monkeypatch, tmp_path):
    monkeypatch.delenv("SPLITBILL_DB", raising=False)
    monkeypatch.delenv("SPLITBILL_CURRENCY", raising=False)
    assert database_path() == "splitbill.db"
    assert currency_label() == "Rs"

    custom_path = os.path.join(tmp_path, "custom.db")
    monkeypatch.setenv("SPLITBILL_DB", custom_path)
    monkeypatch.setenv("SPLITBILL_CURRENCY", "INR")
    assert database_path() == custom_path
    assert currency_label() == "INR"


def test_currency_helpers_handle_strings_and_numbers():
    assert to_float(" Rs ₹12.50 ") == 12.5
    assert to_float(12.5) == 12.5
    assert round_rupees("12.345") == 12.35
    assert as_money("Rs12.50") == "12.50"
    assert as_money(12.345) == 12.35


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {"payer": None, "amount": "1.00"},
        {"payer": " ", "amount": "1.00"},
        {"payer": "Unknown", "amount": "1.00"},
        {"payer": "Asha", "amount": "0.00"},
        {"payer": "Asha", "amount": "1.00", "description": 1},
        {"payer": "Asha", "amount": "1.00", "participants": "Asha"},
        {"payer": "Asha", "amount": "1.00", "participants": []},
        {"payer": "Asha", "amount": "1.00", "participants": [1]},
        {"payer": "Asha", "amount": "1.00", "participants": ["Unknown"]},
        {"payer": "Asha", "amount": "1.00", "participants": ["Asha", "Asha"]},
    ],
)
def test_expense_validation_rejects_invalid_values(payload):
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
def test_group_validation_rejects_invalid_values(payload):
    with pytest.raises(ValueError):
        _require_name(payload)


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


def test_summaries_cover_settled_and_transfer_messages(monkeypatch):
    monkeypatch.delenv("CURRENCY", raising=False)
    assert format_summary("Dinner", []) == "Dinner is settled"

    monkeypatch.setenv("CURRENCY", "INR")
    assert format_summary(
        "Dinner",
        [{"from": "Dev", "to": "Asha", "amount": "5.00"}],
    ) == "Dinner | Dev pays Asha INR 5.00"


def test_api_errors_database_text_and_summaries(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "api.db"))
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
