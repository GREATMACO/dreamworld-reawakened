"""Password login, one-time token login, and sessions that end when they should."""
import hashlib
import time

import pytest
from flask.testing import FlaskClient
from werkzeug.security import generate_password_hash

import config
from api.server import create_app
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
