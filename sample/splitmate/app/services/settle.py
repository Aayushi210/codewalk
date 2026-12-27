"""Turns balances into a short list of payments."""
from app.models import Payment


def settle_up(balances: dict[str, int]) -> list[Payment]:
    """Matches the person who owes most with the person owed most, until all are at zero."""
    remaining = dict(balances)
    payments = []
    while any(remaining.values()):
        debtor = min(remaining, key=remaining.get)
        creditor = max(remaining, key=remaining.get)
        amount = min(-remaining[debtor], remaining[creditor])
        remaining[debtor] += amount
        remaining[creditor] -= amount
        payments.append(
            Payment(from_member=debtor, to_member=creditor, amount_paise=amount)
        )
    return payments
