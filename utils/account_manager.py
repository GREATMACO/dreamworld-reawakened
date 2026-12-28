"""Trainer Club accounts and the Game Sync IDs linked to them (an SQLite database)."""
import hashlib
import sqlite3
import time
from typing import Literal, cast

from config import SAVE_DIR
from game_sync_server.entralinked.utility.sqlite_store import SQLiteStore
from utils.models import PRIVACY_LEVELS, Account, Privacy

# An account that isn't activated within a week is deleted.
UNACTIVATED_ACCOUNT_LIFETIME = 7 * 24 * 60 * 60


def privacy_level(setting: Privacy | None) -> int:
    """Return a privacy setting's index in PRIVACY_LEVELS."""
    return PRIVACY_LEVELS.index(setting or "nobody")


class AccountManager(SQLiteStore):
    """The accounts table (one row per login) and account_gscds (gscd -> owner)."""

    SCHEMA = (
        """
        CREATE TABLE IF NOT EXISTS accounts (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            email TEXT NOT NULL,
            country INTEGER,
            birth_month INTEGER,
            pgl_privacy TEXT NOT NULL DEFAULT 'everyone',
            dw_privacy TEXT NOT NULL DEFAULT 'everyone',
            activated INTEGER NOT NULL DEFAULT 0,
            activation_token TEXT,
            active_gscd TEXT,
            last_daily_bonus_date TEXT,
            shows_shiny INTEGER NOT NULL DEFAULT 1,
            registered INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL DEFAULT 0
        )""",
        """
        CREATE TABLE IF NOT EXISTS account_gscds (
            gscd TEXT PRIMARY KEY,
            username TEXT NOT NULL
        )""",
        # one-time logins written by a companion service on the same database (SHA-256 of the token, unix seconds)
        """
        CREATE TABLE IF NOT EXISTS login_tokens (
            token_hash TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            expires_at INTEGER NOT NULL
        )""",
        # logins ended by "Log Out": the session cookie is signed, not stored, so a copy of it would go on working (SHA-256 of its
        # login_id; the row can go once no cookie that old is accepted any more)
        """
        CREATE TABLE IF NOT EXISTS ended_logins (
            login_hash TEXT PRIMARY KEY,
            expires_at INTEGER NOT NULL
        )""",
    )

    def _fetch_one(self, query: str, *params: object) -> sqlite3.Row | None:
        return self._conn.execute(query, params).fetchone()

    def _fetch_account(self, query: str, *params: object) -> Account | None:
        row = self._fetch_one(query, *params)
        return cast(Account, dict(row)) if row else None

    def _execute(self, query: str, *params: object) -> None:
        with self._conn:
            self._conn.execute(query, params)

    def count_accounts(self) -> int:
        """Return the number of accounts."""
        return self._conn.execute("SELECT COUNT(*) FROM accounts WHERE registered == 1").fetchone()[0]

    def create_account(self, username: str, password_hash: str, email: str, country: int,
                       birth_month: int, activation_token: str,
                       pgl_privacy: Privacy = "everyone", dw_privacy: Privacy = "everyone") -> bool:
        """Create an account that is not activated yet.

        Return False and create nothing if the username is taken.
        """
        with self._conn:
            self._delete_expired_accounts()
            cursor = self._conn.execute(
                """
                INSERT INTO accounts
                    (username, password_hash, email, country, birth_month, pgl_privacy, dw_privacy, activation_token,
                     created_at)
                SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?
                WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE username = ? COLLATE NOCASE)
                """,
                (username, password_hash, email, country, birth_month, pgl_privacy, dw_privacy, activation_token,
                 int(time.time()), username),
            )
        return cursor.rowcount == 1

    def _delete_expired_accounts(self) -> None:
        self._conn.execute("DELETE FROM accounts WHERE activated = 0 AND created_at < ?",
                           (int(time.time()) - UNACTIVATED_ACCOUNT_LIFETIME,))

    def delete_expired_accounts(self) -> None:
        """Delete the accounts that weren't activated within UNACTIVATED_ACCOUNT_LIFETIME."""
        with self._conn:
            self._delete_expired_accounts()

    def get_account_by_activation_token(self, token: str) -> Account | None:
        """Return the account with this activation token, if any."""
        self.delete_expired_accounts()
        return self._fetch_account("SELECT * FROM accounts WHERE activation_token = ?", token)

    def get_account_by_username(self, username: str | None) -> Account | None:
        """Return the account with this username, or None if there is none.

        The match ignores case.
        """
        if not username:
            return None
        return self._fetch_account("SELECT * FROM accounts WHERE username = ? COLLATE NOCASE", username)

    def redeem_login_token(self, token: str) -> Account | None:
        """Use up a one-time login token and return its account, or None if it's unknown or expired."""
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self._conn:
            row = self._fetch_one("SELECT username FROM login_tokens WHERE token_hash = ? AND expires_at > ?",
                                  token_hash, int(time.time()))
            used = self._conn.execute("DELETE FROM login_tokens WHERE token_hash = ?", (token_hash,)).rowcount
        return self.get_account_by_username(row["username"]) if row and used else None

    def end_login(self, login_id: str, lifetime: int) -> None:
        """Refuse this login from now on. No cookie of it may be accepted after `lifetime` seconds anyway."""
        now = int(time.time())
        with self._conn:
            self._conn.execute("DELETE FROM ended_logins WHERE expires_at < ?", (now,))
            self._conn.execute("INSERT OR IGNORE INTO ended_logins VALUES (?, ?)",
                               (hashlib.sha256(login_id.encode()).hexdigest(), now + lifetime + 60))

    def is_login_ended(self, login_id: str) -> bool:
        """Whether this login was ended by logging out."""
        return self._fetch_one("SELECT 1 FROM ended_logins WHERE login_hash = ?",
                               hashlib.sha256(login_id.encode()).hexdigest()) is not None

    def activate_account(self, token: str) -> None:
        """Activate the account with this activation token."""
        self._execute("UPDATE accounts SET activated = 1 WHERE activation_token = ?", token)

    def get_country_id(self, username: str | None) -> int | None:
        """Return the country the account signed up with.

        Return None if there's no such account or it has no country.
        """
        account = self.get_account_by_username(username)
        return account["country"] if account else None

    def get_shows_shiny(self, username: str | None) -> bool:
        """Whether shiny Pokémon should render for this account.

        Defaults to True.
        """
        account = self.get_account_by_username(username)
        return bool(account["shows_shiny"]) if account else True

    def set_privacy(self, username: str, setting: Literal["pgl_privacy", "dw_privacy"], value: Privacy) -> None:
        """Change one of the account's privacy settings."""
        self._execute(f"UPDATE accounts SET {setting} = ? WHERE username = ?", value, username)

    def mark_registered(self, username: str) -> None:
        """Record that the account has registered their username."""
        self._execute("UPDATE accounts SET registered = 1 WHERE username = ?", username)

    def get_gscds_for_account(self, username: str) -> list[str]:
        """Return the account's linked Game Sync IDs."""
        cursor = self._conn.execute("SELECT gscd FROM account_gscds WHERE username = ? ORDER BY rowid", (username,))
        return [row["gscd"] for row in cursor.fetchall()]

    def get_gscd_owner(self, gscd: str) -> str | None:
        """Return the username a Game Sync ID is linked to, if any."""
        row = self._fetch_one("SELECT username FROM account_gscds WHERE gscd = ?", gscd)
        return row["username"] if row else None

    def link_gscd(self, username: str, gscd: str) -> None:
        """Link a Game Sync ID to an account.

        The first one linked becomes the account's active one.
        """
        with self._conn:
            self._conn.execute("INSERT OR IGNORE INTO account_gscds (gscd, username) VALUES (?, ?)", (gscd, username))
            self._conn.execute(
                "UPDATE accounts SET active_gscd = ? WHERE username = ? AND active_gscd IS NULL",
                (gscd, username),
            )

    def set_active_gscd(self, username: str, gscd: str) -> bool:
        """Change the account's active Game Sync ID to `gscd`.

        Return False if `gscd` isn't linked to this account.
        """
        with self._conn:
            cursor = self._conn.execute(
                """UPDATE accounts SET active_gscd = ? WHERE username = ?
                   AND EXISTS (SELECT 1 FROM account_gscds WHERE gscd = ? AND username = ?)""",
                (gscd, username, gscd, username))
        return cursor.rowcount == 1

    def claim_daily_bonus(self, username: str, today: str) -> bool:
        """Claim `username`'s daily bonus for `today`.

        Return True (and record `today`) the first time this is called for `username` on a
        given day. False if today's bonus was already claimed.
        """
        with self._conn:
            cursor = self._conn.execute(
                """UPDATE accounts SET last_daily_bonus_date = ?
                   WHERE username = ? AND last_daily_bonus_date IS NOT ?""",
                (today, username, today))
        return cursor.rowcount == 1


accounts = AccountManager(SAVE_DIR / "pokemon_saves.db")
