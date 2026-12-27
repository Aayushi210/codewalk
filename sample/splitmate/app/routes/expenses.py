"""Web addresses for adding expenses and asking who owes whom."""
from fastapi import APIRouter, HTTPException

from app.models import NewExpense, Payment
from app.services.balances import compute_balances
from app.services.settle import settle_up
from app.storage import expense_repo, group_repo

router = APIRouter(prefix="/groups/{group_id}")


def require_group(group_id: int) -> dict:
    """Finds the group or stops the request with a 404 error."""
    group = group_repo.find_group(group_id)
    if group is None:
        raise HTTPException(404, "Group not found")
    return group


@router.post("/expenses", status_code=201)
def add_expense(group_id: int, expense: NewExpense) -> dict:
    """Saves an expense, after checking that the payer belongs to the group."""
    group = require_group(group_id)
    if expense.paid_by not in group["members"]:
        raise HTTPException(400, "The payer is not in this group")
    expense_id = expense_repo.save_expense(group_id, expense)
    return {"id": expense_id}


@router.get("/settlement")
def read_settlement(group_id: int) -> list[Payment]:
    """Works out the payments that settle the whole group."""
    group = require_group(group_id)
    expenses = expense_repo.list_expenses(group_id)
    balances = compute_balances(group["members"], expenses)
    return settle_up(balances)
