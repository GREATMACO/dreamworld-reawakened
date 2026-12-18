"""Logging a browser session in to a Trainer Club account."""
import hashlib

from flask import session

from utils.account_manager import accounts
from utils.models import Account


def _password_mark(account: Account) -> str:
    """Changes with the account's password. The session cookie is readable, so it holds only this."""
    return hashlib.sha256(account["password_hash"].encode()).hexdigest()[:16]


def log_in(account: Account) -> None:
    """Log this browser session in to an activated account."""
    session["username"] = account["username"]
    session["password_mark"] = _password_mark(account)

    if account["active_gscd"]:
        session["gscd"] = account["active_gscd"]


def drop_stale_session() -> None:
    """Log the session out if its password was changed or its Game Sync ID now belongs to another account."""
    if "username" not in session:
        return
    account = accounts.get_account_by_username(session["username"])
    gscd = session.get("gscd")
    if (account is None or session.get("password_mark") != _password_mark(account)
            or (gscd and accounts.get_gscd_owner(gscd) != account["username"])):
        session.clear()
