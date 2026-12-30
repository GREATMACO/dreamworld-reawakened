"""E-Z Mail between Dream Pals and Game Pals: who may write to whom, and the mail table.

A mail holds ids only (utils/mail_texts.py), never text. Privacy "nobody" sends and receives nothing and a block cuts both
ways. Mail is kept for KEEP_DAYS days; deleting it hides it from the one who deleted it.
"""
import json
from datetime import datetime, timedelta

from config import SAVE_DIR
from game_sync_server.entralinked.utility.db_manager import db
from game_sync_server.entralinked.utility.sqlite_store import SQLiteStore
from utils import mail_texts, save_data
from utils.account_manager import accounts
from utils.blocks import blocks
from utils.constants import DreamPalStatus
from utils.pals import game_pals

KEEP_DAYS = 30
SENT_PER_DAY = 10
SENT_PER_PAL_PER_DAY = 3
INBOX_LIMIT = 100


class MailManager(SQLiteStore):
    """The dsd_mail table. Sender and recipient are Game Sync IDs."""

    SCHEMA = (
        """
        CREATE TABLE IF NOT EXISTS dsd_mail (
            mail_id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender TEXT NOT NULL,
            recipient TEXT NOT NULL,
            template_id INTEGER NOT NULL,
            words TEXT NOT NULL,
            created_at TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            sender_deleted INTEGER NOT NULL DEFAULT 0,
            recipient_deleted INTEGER NOT NULL DEFAULT 0
        )""",
        "CREATE INDEX IF NOT EXISTS dsd_mail_recipient ON dsd_mail (recipient)",
        "CREATE INDEX IF NOT EXISTS dsd_mail_sender ON dsd_mail (sender)",
    )

    def create_table(self) -> None:
        """Create the table now, with the trigger that erases a game's mail together with its save.

        The account page erases saves too, on the same database, and knows nothing of this table.
        """
        db.gscd_exists("")  # the first use of db creates player_saves, which the trigger is on
        with self._conn as conn:
            conn.execute(
                "CREATE TRIGGER IF NOT EXISTS dsd_mail_erase AFTER DELETE ON player_saves BEGIN"
                " DELETE FROM dsd_mail WHERE sender = OLD.gscd OR recipient = OLD.gscd; END")

    def purge(self) -> None:
        """Drop the mail that is too old."""
        oldest = datetime.strptime(save_data.now_jst_str(), "%Y-%m-%d %H:%M:%S") - timedelta(days=KEEP_DAYS)
        with self._conn as conn:
            conn.execute("DELETE FROM dsd_mail WHERE created_at < ?", (oldest.strftime("%Y-%m-%d %H:%M:%S"),))

    def add(self, sender: str, recipient: str, template_id: int, words: list[int]) -> None:
        """Store a mail. ValueError if the sender has sent too much today."""
        self.purge()
        today = save_data.today_jst_str()
        with self._conn as conn:
            # one statement, so requests running at the same time cannot get past the limits together
            added = conn.execute(
                "INSERT INTO dsd_mail (sender, recipient, template_id, words, created_at) SELECT ?, ?, ?, ?, ?"
                " WHERE (SELECT COUNT(*) FROM dsd_mail WHERE sender = ? AND created_at >= ?) < ?"
                " AND (SELECT COUNT(*) FROM dsd_mail WHERE sender = ? AND recipient = ? AND created_at >= ?) < ?",
                (sender, recipient, template_id, json.dumps(words), save_data.now_jst_str(),
                 sender, today, SENT_PER_DAY, sender, recipient, today, SENT_PER_PAL_PER_DAY)).rowcount
            if not added:
                raise ValueError("Too much mail today")
            # today's rows stay: they are what the limits count
            conn.execute(
                "DELETE FROM dsd_mail WHERE recipient = ? AND created_at < ? AND mail_id NOT IN"
                " (SELECT mail_id FROM dsd_mail WHERE recipient = ? ORDER BY mail_id DESC LIMIT ?)",
                (recipient, today, recipient, INBOX_LIMIT))

    def month(self, me: str, box: str, year: int, month: int) -> list[dict]:
        """Return the mail of one month in the player's inbox or in the sent box, oldest first."""
        self.purge()
        mine, hidden = {"received": ("recipient", "recipient_deleted"), "sent": ("sender", "sender_deleted")}[box]
        rows = self._conn.execute(
            f"SELECT * FROM dsd_mail WHERE {mine} = ? AND {hidden} = 0 AND substr(created_at, 1, 7) = ? ORDER BY mail_id",
            (me, f"{year:04d}-{month:02d}"))
        return [dict(row) for row in rows]

    def unread(self, me: str) -> list[dict]:
        """Return the unread mail in the inbox."""
        rows = self._conn.execute(
            "SELECT * FROM dsd_mail WHERE recipient = ? AND is_read = 0 AND recipient_deleted = 0", (me,))
        return [dict(row) for row in rows]

    def mark_read(self, me: str, mail_ids: list[int]) -> None:
        with self._conn as conn:
            conn.executemany("UPDATE dsd_mail SET is_read = 1 WHERE mail_id = ? AND recipient = ?",
                             [(mail_id, me) for mail_id in mail_ids])

    def delete(self, me: str, mail_id: int) -> None:
        """Hide a mail from the player's own box. ValueError if it is not theirs.

        The row stays until it is too old, so deleting does not give back what the limits count.
        """
        with self._conn as conn:
            changed = conn.execute(
                "UPDATE dsd_mail SET sender_deleted = sender_deleted OR sender = ?,"
                " recipient_deleted = recipient_deleted OR recipient = ?"
                " WHERE mail_id = ? AND (sender = ? OR recipient = ?)", (me, me, mail_id, me, me)).rowcount
        if not changed:
            raise ValueError("No such mail")


mails = MailManager(SAVE_DIR / "pokemon_saves.db")


def open_to_mail(gscd: str) -> bool:
    """Whether the player has an account that lets them send and receive mail."""
    account = accounts.get_account_by_username(accounts.get_gscd_owner(gscd))
    return bool(account) and account["pgl_privacy"] != "nobody"


def may_exchange(me: str, other: str) -> bool:
    """Whether the two players may see each other's mail."""
    return (me != other and open_to_mail(me) and open_to_mail(other)
            and not blocks.between(accounts.get_gscd_owner(me), accounts.get_gscd_owner(other)))


def dream_recipients(me: str) -> list[str]:
    """Return the Dream Pals the player can write to now."""
    return [other for other in db.dream_pals(me, DreamPalStatus.PALS) if may_exchange(me, other)]


def game_recipients(me: str) -> list[str]:
    """Return the Game Pals the player can write to now."""
    return [other for other in game_pals(me) if may_exchange(me, other)]


def send(me: str, other: str, template_id: int, words: list[int]) -> None:
    """Send a mail to a Dream Pal or Game Pal. ValueError or KeyError if that is not allowed."""
    if other not in dream_recipients(me) and other not in game_recipients(me):
        raise ValueError("Not someone to write to")
    mail_texts.render(template_id, words)  # raises for unknown ids
    mails.add(me, other, template_id, words)


def unread_count(me: str) -> int:
    return sum(may_exchange(me, mail["sender"]) for mail in mails.unread(me))
