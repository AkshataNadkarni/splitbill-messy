from app.ledger import net_balances
from app.models import transfer_payload


def _money(paise: int) -> str:
    whole, cents = divmod(paise, 100)
    return f"{whole}.{cents:02d}"


def balances_for(expenses: list[dict], members: list[str]) -> dict[str, int]:
    balances = net_balances(expenses)
    return {member: balances.get(member, 0) for member in members}


def _by_outstanding(
    balances: dict[str, int], group: list[str], positive: bool
) -> list[tuple[int, str]]:
    rows = []
    for name in group:
        amount = balances.get(name, 0)
        if positive and amount > 0:
            rows.append((amount, name))
        elif not positive and amount < 0:
            rows.append((-amount, name))
    return rows


def settle(expenses: list[dict], participants: list[str]) -> list[dict[str, str]]:
    balances = net_balances(expenses)
    debtors = _by_outstanding(balances, participants, positive=False)
    creditors = _by_outstanding(balances, participants, positive=True)
    owed = [amount for amount, _name in debtors]
    due = [amount for amount, _name in creditors]
    transfers: list[dict[str, str]] = []
    debtor_index = 0
    creditor_index = 0
    while debtor_index < len(debtors) and creditor_index < len(creditors):
        paid = min(owed[debtor_index], due[creditor_index])
        transfers.append(
            transfer_payload(debtors[debtor_index][1], creditors[creditor_index][1], _money(paid))
        )
        owed[debtor_index] -= paid
        due[creditor_index] -= paid
        if owed[debtor_index] == 0:
            debtor_index += 1
        if due[creditor_index] == 0:
            creditor_index += 1
    return transfers
