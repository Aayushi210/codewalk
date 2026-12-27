"""Saves and loads groups. Only this file knows the SQL for groups."""
from app.storage.database import connect


def save_group(name: str, members: list[str]) -> int:
    """Stores a group with its members and returns the new group's id."""
    with connect() as db:
        group_id = db.execute(
            "INSERT INTO groups (name) VALUES (?)", (name,)
        ).lastrowid
        db.executemany(
            "INSERT INTO members (group_id, name) VALUES (?, ?)",
            [(group_id, member) for member in members],
        )
    return group_id


def find_group(group_id: int) -> dict | None:
    """Loads a group and its member names, or returns None if there is no such group."""
    with connect() as db:
        group = db.execute("SELECT * FROM groups WHERE id = ?", (group_id,)).fetchone()
        if group is None:
            return None
        rows = db.execute(
            "SELECT name FROM members WHERE group_id = ? ORDER BY rowid", (group_id,)
        )
        return {**dict(group), "members": [row["name"] for row in rows]}
