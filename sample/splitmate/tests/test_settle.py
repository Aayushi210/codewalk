"""Checks the money rules without starting the web server."""
from app.services.balances import compute_balances
from app.services.settle import settle_up


def test_one_payer_is_paid_back():
    expenses = [{"paid_by": "Asha", "amount_paise": 30000}]
    balances = compute_balances(["Asha", "Ravi", "Meera"], expenses)
    assert balances == {"Asha": 20000, "Ravi": -10000, "Meera": -10000}
    assert len(settle_up(balances)) == 2


def test_leftover_paise_are_not_lost():
    balances = compute_balances(["Asha", "Ravi", "Meera"], [{"paid_by": "Asha", "amount_paise": 100}])
    assert sum(balances.values()) == 0
