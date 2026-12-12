from app.currency_utils import format_rupees, parse_rupees
from app.settlement_engine import balances_for, settle


def test_parse_and_format_rupees():
    assert parse_rupees("100.00") == 10000
    assert parse_rupees("0.01") == 1
    assert format_rupees(10050) == "100.50"


def test_rejects_invalid_rupee_strings():
    for amount in ("", "100", "100.0", "100.000", "-1.00", "Rs100.00", " 100.00", "0.00"):
        try:
            parse_rupees(amount)
        except ValueError:
            continue
        raise AssertionError(f"{amount!r} should be rejected")


def test_self_only_expense_creates_no_transfer():
    expenses = [
        {
            "payer": "Asha",
            "amount": "50.00",
            "participants": ["Asha"],
        }
    ]
    assert balances_for(expenses, ["Asha"]) == {"Asha": 0}
    assert settle(expenses, ["Asha"]) == []


def test_partial_participants_use_only_their_shares():
    expenses = [
        {
            "payer": "Asha",
            "amount": "30.00",
            "participants": ["Asha", "Dev"],
        }
    ]
    assert balances_for(expenses, ["Asha", "Dev", "Rhea"]) == {
        "Asha": 1500,
        "Dev": -1500,
        "Rhea": 0,
    }


def test_paise_remainders_go_to_earlier_participants():
    expenses = [
        {
            "payer": "Asha",
            "amount": "1.01",
            "participants": ["Dev", "Rhea", "Asha"],
        }
    ]
    assert balances_for(expenses, ["Dev", "Rhea", "Asha"]) == {
        "Dev": -34,
        "Rhea": -34,
        "Asha": 68,
    }


def test_one_rupee_across_three_people_gives_remainders_to_earlier_names():
    expenses = [
        {
            "payer": "Asha",
            "amount": "1.00",
            "participants": ["Dev", "Rhea", "Asha"],
        }
    ]
    assert settle(expenses, ["Dev", "Rhea", "Asha"]) == [
        {"from": "Dev", "to": "Asha", "amount": "1.00"},
    ]


def test_multiple_expenses_net_balances():
    expenses = [
        {
            "payer": "Asha",
            "amount": "60.00",
            "participants": ["Dev", "Rhea", "Asha"],
        },
        {
            "payer": "Dev",
            "amount": "30.00",
            "participants": ["Dev", "Rhea"],
        },
    ]
    assert settle(expenses, ["Dev", "Rhea", "Asha"]) == [
        {"from": "Dev", "to": "Asha", "amount": "5.00"},
        {"from": "Rhea", "to": "Asha", "amount": "35.00"},
    ]
