"""Password login, one-time token login, and sessions that end when they should."""
import hashlib
import time

import pytest
from flask.testing import FlaskClient
from werkzeug.security import generate_password_hash

import config
from api.server import create_app
from utils import auth
from utils.account_manager import accounts
from utils.patching import substitutions

app = create_app()
GSCD = "JURSKF78KG"


@pytest.fixture(autouse=True)
def account() -> None:
    conn = accounts._conn
    with conn:
        for table in ("accounts", "account_gscds", "login_tokens"):
            conn.execute(f"DELETE FROM {table}")
        conn.execute("INSERT INTO accounts (username, password_hash, email, activated, registered, pgl_privacy, dw_privacy)"
                     " VALUES ('Ash1', ?, '', 1, 1, 'nobody', 'nobody')", (generate_password_hash("pikachu123"),))


def add_token(token: str, lifetime: int = 60) -> None:
    with accounts._conn as conn:
        conn.execute("INSERT INTO login_tokens VALUES (?, 'Ash1', ?)",
                     (hashlib.sha256(token.encode()).hexdigest(), int(time.time()) + lifetime))


def login(client: FlaskClient, **body: str) -> dict:
    return client.post("/api/?p=pgl.top.login", data=body).get_json()


def who(client: FlaskClient) -> str | None:
    return client.get("/api/?p=pgl.top.init").get_json().get("username")


def test_password_login() -> None:
    client = app.test_client()
    wrong = login(client, username="Ash1", password="nope")
    assert "error" in wrong
    assert login(client, username="Nobody", password="nope") == wrong
    assert who(client) is None
    assert login(client, username="ash1", password="pikachu123") == {}
    assert who(client) == "Ash1"


def test_a_token_works_once() -> None:
    add_token("t" * 43)
    client = app.test_client()
    assert login(client, password_token="t" * 43) == {}
    assert who(client) == "Ash1"
    assert "error" in login(app.test_client(), password_token="t" * 43)


def test_expired_and_unknown_tokens_are_refused_even_with_a_right_password() -> None:
    add_token("old", lifetime=-1)
    for token in ("old", "x", ""):
        assert "error" in login(app.test_client(), password_token=token, username="Ash1", password="wrong")


def test_a_new_password_ends_the_old_sessions() -> None:
    client = app.test_client()
    login(client, username="Ash1", password="pikachu123")
    with accounts._conn as conn:
        conn.execute("UPDATE accounts SET password_hash = ?", (generate_password_hash("another123"),))
    assert who(client) is None


def test_a_session_ends_when_its_game_moves_to_another_account() -> None:
    with accounts._conn as conn:
        conn.execute("INSERT INTO account_gscds VALUES (?, 'Ash1')", (GSCD,))
        conn.execute("UPDATE accounts SET active_gscd = ?", (GSCD,))
    client = app.test_client()
    login(client, username="Ash1", password="pikachu123")
    with client.session_transaction() as session:
        assert session["gscd"] == GSCD
    with accounts._conn as conn:
        conn.execute("UPDATE account_gscds SET username = 'Gary'")
    client.get("/api/?p=pgl.top.index")
    with client.session_transaction() as session:
        assert "username" not in session
        assert "gscd" not in session


def session_cookie(client: FlaskClient, **body: str) -> str:
    header = client.post("/api/?p=pgl.top.login", data={"username": "Ash1", "password": "pikachu123", **body}).headers["Set-Cookie"]
    assert header.startswith("session=")
    return header


def test_remember_me_outlives_the_window_and_a_normal_login_does_not() -> None:
    assert "Expires" not in session_cookie(app.test_client())
    assert "Expires" not in session_cookie(app.test_client(), remember="yes")
    client = app.test_client()
    remembered = session_cookie(client, remember="1")
    assert "Expires" in remembered and "HttpOnly" in remembered and "SameSite=Lax" in remembered
    assert client.get("/api/?p=pgl.top.init").get_json()["remembered"] is True
    assert "Expires" not in session_cookie(client)  # logging in again without it ends the long one
    assert client.get("/api/?p=pgl.top.init").get_json()["remembered"] is False


def test_only_a_changed_session_is_sent_again() -> None:
    """The cookie holds the state of the island, so a slow answer must not bring back an older one."""
    client = app.test_client()
    session_cookie(client, remember="1")
    assert "Set-Cookie" not in client.get("/api/?p=pgl.top.init").headers


def test_a_remembered_login_ends_after_30_days_even_if_used(monkeypatch: pytest.MonkeyPatch) -> None:
    client = app.test_client()
    session_cookie(client, remember="1")
    now, day = time.time(), 24 * 60 * 60
    for days, name in ((15, "Ash1"), (29, "Ash1"), (31, None)):
        monkeypatch.setattr(auth.time, "time", lambda days=days: now + days * day)
        with client.session_transaction() as session:
            session["touched"] = days  # signed again, so Flask's own limit starts anew
        assert who(client) == name


def test_a_new_password_ends_a_remembered_login() -> None:
    client = app.test_client()
    session_cookie(client, remember="1")
    with accounts._conn as conn:
        conn.execute("UPDATE accounts SET password_hash = ?", (generate_password_hash("another123"),))
    assert who(client) is None


@pytest.mark.parametrize("remember", ["0", "1"])
def test_a_copied_cookie_is_worthless_after_logging_out(remember: str) -> None:
    client, thief, other = app.test_client(), app.test_client(), app.test_client()
    value = session_cookie(client, remember=remember).split(";")[0].removeprefix("session=")
    thief.set_cookie("session", value)
    session_cookie(other, remember="1")
    assert who(thief) == "Ash1"
    client.get("/?p=logout")
    assert who(client) is None
    assert who(thief) is None
    assert who(other) == "Ash1"  # another device stays logged in


def test_a_session_from_before_this_version_stays_logged_in() -> None:
    client = app.test_client()
    session_cookie(client)
    with client.session_transaction() as session:
        del session["login_id"]
    assert who(client) == "Ash1"
    client.get("/?p=logout")
    assert who(client) is None


def test_the_link_dialog_can_point_to_another_page(monkeypatch: pytest.MonkeyPatch) -> None:
    call = b"that.showGsidcRegisterDialog();"
    with app.test_request_context():
        substitutions._global_subs.cache_clear()
        assert substitutions.apply_substitutions(call, "profile.js") == call
        monkeypatch.setattr(substitutions, "ACCOUNT_PAGE", "/dw/account")
        substitutions._global_subs.cache_clear()
        assert substitutions.apply_substitutions(call, "profile.js") == b'location.replace("/dw/account");'
    substitutions._global_subs.cache_clear()


@pytest.fixture
def account_page(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "ACCOUNT_PAGE", "/dw/account")


@pytest.mark.usefixtures("account_page")
def test_with_an_account_page_only_the_companion_logs_in() -> None:
    """A proxy filter on ?p= can be passed with a malformed query, so the app itself has to refuse."""
    client = app.test_client()
    answer = client.post("/api/?p=pgl.top.login&x=;", data={"username": "Ash1", "password": "pikachu123"})
    assert answer.status_code == 403
    assert who(client) is None
    add_token("t" * 43)
    assert login(client, password_token="t" * 43) == {}


@pytest.mark.usefixtures("account_page")
def test_with_an_account_page_the_site_neither_links_games_nor_signs_up() -> None:
    client = app.test_client()
    for name in ("init_create", "gsid_create", "init_create_confirm"):
        assert client.post(f"/api/?p=pgl.member.profile.{name}&x=%zz", data={"gscd": GSCD}).status_code == 403
    assert client.get(f"/api/?p=pgl.member.profile.rom_check&gscd={GSCD}&x=;").status_code == 403
    assert client.get("/www.pokemon.com/en/account/pgl/signup/").status_code == 404
    assert client.post("/www.pokemon.com/en/account/pgl/signup/", data={}).status_code == 404
    assert client.get("/www.pokemon.com/en/account/pgl/activated/abc").status_code == 404


def test_the_session_cookie_keeps_its_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "ACCOUNT_PAGE", "/dw/account")
    client = create_app().test_client()
    add_token("c" * 43)
    cookie = client.post("/api/?p=pgl.top.login", data={"password_token": "c" * 43}).headers["Set-Cookie"]
    assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie
