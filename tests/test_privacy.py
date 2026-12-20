"""Privacy settings: new accounts default to Everyone, the profile reports what is stored, only the owner changes it."""
import pytest
from flask.testing import FlaskClient
from werkzeug.security import generate_password_hash

from api.server import create_app
from game_sync_server.entralinked.utility.db_manager import db
from utils.account_manager import accounts
from utils.patching import substitutions

app = create_app()
PROFILE = "pgl.member.profile.my_profile"
GAMES = {"Ash1": "PRIVAC0001", "Gary": "PRIVAC0002"}


@pytest.fixture(autouse=True)
def two_accounts() -> None:
    with accounts._conn as conn:
        for table in ("accounts", "account_gscds", "login_tokens"):
            conn.execute(f"DELETE FROM {table}")
    for name, gscd in GAMES.items():
        db.write_gscd(gscd)
        db.update(gscd, "player_data", lambda data, name=name: data.setdefault("member", {}).update(
            {"avator_id": 1, "pgl_name": name, "player_name": name, "rom_id": 21, "trial_flag": 0, "player_badge_num": 0,
             "langcode": 2, "member_savedata_id": 1000 + len(name)}))
        assert accounts.create_account(name, generate_password_hash("pikachu123"), "", 1, 1, "token" + name)
        db.update(gscd, "game_sync", lambda sync: sync.update({"hours_played": 1, "minutes_played": 2}))
        accounts.activate_account("token" + name)
        accounts.mark_registered(name)
        accounts.link_gscd(name, gscd)


def login(name: str) -> FlaskClient:
    client = app.test_client()
    answer = client.post("/api/?p=pgl.top.login", data={"username": name, "password": "pikachu123"}).get_json()
    assert answer == {}
    return client


def refused(response) -> bool:
    """The server answers a bad privacy call with an error status or an error body."""
    return response.status_code >= 400 or "error" in (response.get_json(silent=True) or {})


def stored(name: str) -> tuple[str, str]:
    account = accounts.get_account_by_username(name)
    return account["pgl_privacy"], account["dw_privacy"]


def test_a_new_account_is_visible_to_everyone() -> None:
    assert stored("Ash1") == ("everyone", "everyone")


def test_the_database_itself_defaults_to_everyone() -> None:
    with accounts._conn as conn:
        conn.execute("INSERT INTO accounts (username, password_hash, email) VALUES ('Bare', 'x', '')")
    assert stored("Bare") == ("everyone", "everyone")


def test_a_choice_at_creation_is_kept() -> None:
    assert accounts.create_account("Shy", generate_password_hash("pikachu123"), "", 1, 1, "t", "nobody", "friends")
    assert stored("Shy") == ("nobody", "friends")


def test_the_profile_reports_the_stored_values() -> None:
    client = login("Ash1")
    assert client.get("/api/", query_string={"p": PROFILE}).get_json()["disclosure_flag"] == 0
    accounts.set_privacy("Ash1", "pgl_privacy", "friends")
    accounts.set_privacy("Ash1", "dw_privacy", "nobody")
    profile = client.get("/api/", query_string={"p": PROFILE}).get_json()
    assert (profile["disclosure_flag"], profile["list_disclosure_flag"]) == (1, 2)


def test_the_player_changes_both_settings() -> None:
    client = login("Ash1")
    assert client.post("/api/?p=pgl.member.profile.disclosure_switch", data={"disclosure_flag": "2"}).get_json() == {}
    assert client.post("/api/?p=pgl.member.profile.list_disclosure_switch", data={"list_disclosure_flag": "1"}).get_json() == {}
    assert stored("Ash1") == ("nobody", "friends")


def test_nobody_else_is_changed() -> None:
    client = login("Ash1")
    client.post("/api/?p=pgl.member.profile.disclosure_switch", data={"disclosure_flag": "2"})
    assert stored("Gary") == ("everyone", "everyone")


def test_a_player_cannot_change_another_players_settings() -> None:
    gary = login("Gary")
    # a username in the body or the query is never read: the session decides whose settings change
    gary.post("/api/?p=pgl.member.profile.disclosure_switch&username=Ash1", data={"disclosure_flag": "2", "username": "Ash1"})
    assert stored("Ash1") == ("everyone", "everyone")
    assert stored("Gary") == ("nobody", "everyone")


def test_a_visitor_without_a_login_changes_nothing() -> None:
    assert refused(app.test_client().post("/api/?p=pgl.member.profile.disclosure_switch", data={"disclosure_flag": "2"}))
    assert stored("Ash1") == ("everyone", "everyone")


@pytest.mark.parametrize("value", ["3", "-1", "x", ""])
def test_a_bad_value_is_refused(value: str) -> None:
    client = login("Ash1")
    assert refused(client.post("/api/?p=pgl.member.profile.disclosure_switch", data={"disclosure_flag": value}))
    assert stored("Ash1") == ("everyone", "everyone")


DIALOG_EN = (b'<p class="dialog-lead">Your PGL privacy settings are managed on your Pokemon.com Profile page. To view and change your settings, '
             b'please visit Pokemon.com.<br />Visit Pokemon.com now: <a href="http://www.pokemon.com">http://www.pokemon.com</a><br /></p>')


def test_the_privacy_dialog_points_to_our_account_page(monkeypatch: pytest.MonkeyPatch) -> None:
    with app.test_request_context("/language/en"):
        substitutions._file_subs.cache_clear()
        assert substitutions.apply_substitutions(DIALOG_EN, "index.html") == DIALOG_EN  # no companion, no change
        monkeypatch.setattr(substitutions, "ACCOUNT_PAGE", "/dw/account")
        substitutions._file_subs.cache_clear()
        patched = substitutions.apply_substitutions(DIALOG_EN, "index.html")
    substitutions._file_subs.cache_clear()
    assert b"pokemon.com" not in patched.lower()
    assert b'<a href="/dw/account">Account page</a>' in patched
