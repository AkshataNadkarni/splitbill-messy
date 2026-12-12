import os

import pytest
from fastapi.responses import JSONResponse

from app.config import currency_label, database_path
from app.currency_utils import format_rupees
from app.exceptions import swallow
from app.models import expense_payload, group_payload, transfer_payload
from app.notifications import format_summary
from app.routes_expenses import _check_expense
from app.routes_groups import _require_name, read_group


def test_config_defaults_and_environment_overrides(monkeypatch, tmp_path):
    monkeypatch.delenv("SPLITBILL_DB", raising=False)
    monkeypatch.delenv("SPLITBILL_CURRENCY", raising=False)
    assert database_path() == "splitbill.db"
    assert currency_label() == "Rs"

    db_path = os.path.join(tmp_path, "custom.db")
    monkeypatch.setenv("SPLITBILL_DB", db_path)
    monkeypatch.setenv("SPLITBILL_CURRENCY", "INR")
    assert database_path() == db_path
    assert currency_label() == "INR"


def test_format_rupees_accepts_a_rupee_string():
    assert format_rupees("12.34") == "12.34"


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {"payer": " ", "amount": "1.00"},
        {"payer": 1, "amount": "1.00"},
        {"payer": "Unknown", "amount": "1.00"},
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
        {"name": "Dinner", "participants": [1]},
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
    monkeypatch.setenv("SPLITBILL_CURRENCY", "INR")
    assert format_summary("Dinner", []) == "Dinner is settled"
    assert format_summary(
        "Dinner",
        [{"from": "Dev", "to": "Asha", "amount": "5.00"}],
    ) == "Dinner | Dev pays Asha INR 5.00"


def test_swallow_translates_unexpected_exceptions():
    @swallow
    def broken():
        raise RuntimeError("unexpected")

    response = broken()
    assert isinstance(response, JSONResponse)
    assert response.status_code == 500
    assert response.body == b'{"detail":"something broke"}'


def test_read_group_returns_not_found_when_missing(monkeypatch):
    monkeypatch.setattr("app.routes_groups.get_group", lambda _group_id: None)

    response = read_group(123)

    assert response.status_code == 404

