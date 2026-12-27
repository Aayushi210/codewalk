"""Saves and loads expenses. Only this file knows the SQL for expenses."""
from app.models import NewExpense
from app.storage.database import connect


def save_expense(group_id: int, expense: NewExpense) -> int:
    """Stores one expense and returns its new id."""
    with connect() as db:
        return db.execute(
            "INSERT INTO expenses (group_id, description, amount_paise, paid_by)"
            " VALUES (?, ?, ?, ?)",
            (group_id, expense.description, expense.amount_paise, expense.paid_by),
        ).lastrowid


def list_expenses(group_id: int) -> list[dict]:
    """Loads every expense of a group, oldest first."""
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM expenses WHERE group_id = ? ORDER BY id", (group_id,)
        )
        return [dict(row) for row in rows]
