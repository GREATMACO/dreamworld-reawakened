"""Logging a browser session in to a Trainer Club account."""
import hashlib
import secrets
import time

from flask import session

from utils.account_manager import accounts
from utils.models import Account

# How long "remember me" lasts, counted from the login and not from the last visit. No session cookie is accepted for longer.
REMEMBER_SECONDS = 30 * 24 * 60 * 60


def _password_mark(account: Account) -> str:
    """Changes with the account's password. The session cookie is readable, so it holds only this."""
    return hashlib.sha256(account["password_hash"].encode()).hexdigest()[:16]


def log_in(account: Account, remember: bool = False) -> None:
    """Log this browser session in to an activated account.

    With `remember` the login outlives the browser window and ends after REMEMBER_SECONDS.
    """
    session.permanent = remember
    session.pop("remember_until", None)
    if remember:
        session["remember_until"] = int(time.time()) + REMEMBER_SECONDS
    session["login_id"] = secrets.token_urlsafe(12)
    session["username"] = account["username"]
    session["password_mark"] = _password_mark(account)

    if account["active_gscd"]:
        session["gscd"] = account["active_gscd"]


def log_out() -> None:
    """End the login for good: a copy of its cookie is worthless afterwards, too."""
    if "login_id" in session:
        accounts.end_login(session["login_id"], REMEMBER_SECONDS)
    session.clear()


def drop_stale_session() -> None:
    """Log the session out if it was ended or remembered long enough, its password was changed, or its Game Sync ID now
    belongs to another account. A login from before the account got its first game, in another browser, learns of the game here.
    """
    if "username" not in session:
        return
    account = accounts.get_account_by_username(session["username"])
    gscd = session.get("gscd")
    if (account is None or session.get("password_mark") != _password_mark(account)
            or 0 < session.get("remember_until", 0) < time.time()
            or ("login_id" in session and accounts.is_login_ended(session["login_id"]))
            or (gscd and accounts.get_gscd_owner(gscd) != account["username"])):
        session.clear()
    elif not gscd and account["active_gscd"] and accounts.get_gscd_owner(account["active_gscd"]) == account["username"]:
        session["gscd"] = account["active_gscd"]
