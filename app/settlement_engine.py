from app.currency_utils import parse_rupees


def balances_for(expenses, members):
    balances = {member: 0 for member in members}
    for expense in expenses:
        amount_cents = parse_rupees(expense["amount"])
        participants = expense["participants"] or list(members)
        balances[expense["payer"]] += amount_cents
        if amount_cents % 100 == 0:
            whole_shares, remainder_cents = divmod(amount_cents // 100, len(participants))
            share_cents = whole_shares * 100
        else:
            share_cents, remainder_cents = divmod(amount_cents, len(participants))
        for index, person in enumerate(participants):
            person_share = share_cents
            if amount_cents % 100 == 0:
                if index < remainder_cents:
                    person_share += 100
            elif index < remainder_cents:
                person_share += 1
            balances[person] -= person_share
    return balances


def settle(expenses, members):
    balances = balances_for(expenses, members)
    debtors = [
        (-balances[name], name)
        for name in members
        if balances[name] < 0
    ]
    creditors = [
        (balances[name], name)
        for name in members
        if balances[name] > 0
    ]
    transfers = []
    i = 0
    j = 0
    while i < len(debtors) and j < len(creditors):
        owed, debtor = debtors[i]
        due, creditor = creditors[j]
        paid = min(owed, due)
        rendered = f"{paid // 100}.{paid % 100:02d}"
        transfers.append({"from": debtor, "to": creditor, "amount": rendered})
        owed -= paid
        due -= paid
        debtors[i] = (owed, debtor)
        creditors[j] = (due, creditor)
        if owed <= 0:
            i += 1
        if due <= 0:
            j += 1
    return transfers
