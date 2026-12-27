"""Works out how much each member is ahead or behind."""


def split_equally(amount_paise: int, people: int) -> list[int]:
    """Splits an amount into whole paise. Leftover paise go to the first people."""
    share, leftover = divmod(amount_paise, people)
    return [share + 1 if i < leftover else share for i in range(people)]


def compute_balances(members: list[str], expenses: list[dict]) -> dict[str, int]:
    """Returns each member's balance. Plus means they get money back, minus means they owe."""
    balances = {member: 0 for member in members}
    for expense in expenses:
        balances[expense["paid_by"]] += expense["amount_paise"]
        shares = split_equally(expense["amount_paise"], len(members))
        for member, share in zip(members, shares):
            balances[member] -= share
    return balances
