"""Opens the SQLite database file and creates its tables."""
import os
import sqlite3
from contextlib import contextmanager


@contextmanager
def connect():
    """Opens a connection, saves the changes if all went well, and always closes it."""
    connection = sqlite3.connect(os.environ.get("SPLITMATE_DB", "splitmate.db"))
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_tables() -> None:
    """Creates the three tables the first time the app starts."""
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS groups (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS members (
                group_id INTEGER NOT NULL, name TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY, group_id INTEGER NOT NULL,
                description TEXT NOT NULL, amount_paise INTEGER NOT NULL,
                paid_by TEXT NOT NULL);
            """
        )
