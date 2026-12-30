"""Blocked players, per account.

The account page (a companion service on the same database) writes the rows, as does the "Block" link of the pal lists. A block works in
both directions: neither of the two sees, visits or writes to the other. Nothing is deleted, so removing the row brings back
Dream Pals and requests.
"""
from config import SAVE_DIR
from game_sync_server.entralinked.utility.sqlite_store import SQLiteStore


MAX_BLOCKS = 200  # as on the account page


class BlockManager(SQLiteStore):
    """The blocks table: `owner` blocked `blocked`, both account names."""

    SCHEMA = (
        """
        CREATE TABLE IF NOT EXISTS blocks (
            owner TEXT COLLATE NOCASE,
            blocked TEXT COLLATE NOCASE,
            created_at TEXT,
            PRIMARY KEY (owner, blocked)
        )""",
    )

    def create_table(self) -> None:
        """Create the table now: the account page writes it and must not have to wait for the first read here."""
        self._conn  # noqa: B018  (the first connection runs SCHEMA)

    def add(self, owner: str, blocked: str, now: str) -> None:
        """Record that `owner` blocked `blocked`. ValueError if the list is full."""
        with self._conn as conn:
            if conn.execute("SELECT COUNT(*) FROM blocks WHERE owner = ? COLLATE NOCASE", (owner,)).fetchone()[0] >= MAX_BLOCKS:
                raise ValueError("The block list is full")
            conn.execute("INSERT OR IGNORE INTO blocks (owner, blocked, created_at) VALUES (?, ?, ?)", (owner, blocked, now))

    def remove(self, owner: str, blocked: str) -> None:
        with self._conn as conn:
            conn.execute("DELETE FROM blocks WHERE owner = ? COLLATE NOCASE AND blocked = ? COLLATE NOCASE", (owner, blocked))

    def between(self, first: str | None, second: str | None) -> bool:
        """Return whether either account blocked the other."""
        if not first or not second or first.casefold() == second.casefold():  # nobody is blocked from their own things
            return False
        return self._conn.execute(
            "SELECT 1 FROM blocks WHERE (owner = ? COLLATE NOCASE AND blocked = ? COLLATE NOCASE)"
            " OR (owner = ? COLLATE NOCASE AND blocked = ? COLLATE NOCASE)",
            (first, second, second, first)).fetchone() is not None


blocks = BlockManager(SAVE_DIR / "pokemon_saves.db")
