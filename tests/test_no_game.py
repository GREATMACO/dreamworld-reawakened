"""Accounts without a linked game, and what the 2012 pages may not do: report visitors to others or link to nothing."""
import pytest
from flask.testing import FlaskClient

from api.server import create_app
from config import SUPPORTED_LANGUAGES
from game_sync_server.entralinked.utility.db_manager import db
from utils import assets
from utils.account_manager import accounts
from utils.patching import substitutions

app = create_app()
GSCD = "NOGAMEYET1"


@pytest.fixture
def client() -> FlaskClient:
    with accounts._conn as conn:
        for table in ("accounts", "account_gscds"):
            conn.execute(f"DELETE FROM {table}")
    accounts.create_account("Newbie", "x", "", 1, 1, "token")
    accounts.activate_account("token")
    accounts.mark_registered("Newbie")
    client = app.test_client()
    with app.test_request_context():
        from flask import session

        from utils.auth import log_in
        log_in(accounts.get_account_by_username("Newbie"))
        values = dict(session)
    with client.session_transaction() as session:
        session.update(values)
    return client


def member(client: FlaskClient) -> dict:
    return client.get("/api/?p=pgl.top.init").get_json()["member"]


def test_the_pages_get_an_avatar_and_a_world(client: FlaskClient) -> None:
    me = member(client)
    assert (me["trial_flag"], me["avator_id"], me["world_id"]) == (1, 4, 1)


def test_my_page_gets_its_list(client: FlaskClient) -> None:
    assert client.get("/api/?p=pgl.member.profile.my_pdw_profile_by_pgl").get_json() == {"encount_pokemons": []}


def test_a_login_from_before_the_first_game_learns_of_it(client: FlaskClient) -> None:
    db.write_gscd(GSCD)
    db.update(GSCD, "player_data", lambda data: data.setdefault("member", {}).update(pgl_name="Newbie", rom_id=22, trial_flag=0))
    assert member(client)["trial_flag"] == 1
    accounts.link_gscd("Newbie", GSCD)  # in another browser
    assert member(client)["trial_flag"] == 0
    with client.session_transaction() as session:
        assert session["gscd"] == GSCD


def test_a_game_of_somebody_else_is_not_taken(client: FlaskClient) -> None:
    with accounts._conn as conn:
        conn.execute("INSERT INTO account_gscds VALUES (?, 'Other')", (GSCD,))
        conn.execute("UPDATE accounts SET active_gscd = ? WHERE username = 'Newbie'", (GSCD,))
    assert member(client)["trial_flag"] == 1


@pytest.mark.parametrize("lang", SUPPORTED_LANGUAGES)
def test_no_demo_is_offered(lang: str) -> None:
    offer = substitutions._no_demo_offer(lang)
    assert offer in substitutions._file_subs(lang)["index.html"]
    assert offer.old.startswith(offer.new)
    assert len(offer.old) > len(offer.new)


def test_visitors_are_not_reported_to_google() -> None:
    page = b"""<body><script type="text/javascript">
    var _gaq = _gaq || [];
    (function() {
      var ga = document.createElement('script'); ga.type = 'text/javascript'; ga.async = true;
      ga.src = ('https:' == document.location.protocol ? 'https://ssl' : 'http://www') + '.google-analytics.com/ga.js';
      var s = document.getElementsByTagName('script')[0]; s.parentNode.insertBefore(ga, s);
    })();
  </script><script>(function() { stays(); })();</script><ul><li><a href="" class="trafficy">Usage</a></li><li>x</li></ul></body>"""
    out = substitutions._patch_page(page)
    assert b"google" not in out
    assert b"trafficy" not in out
    assert b"_gaq = _gaq || []" in out  # pages may still push to it
    assert b"stays()" in out
    assert b"<li>x</li>" in out


def test_support_page_links_only_guides_that_are_there(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setattr(assets, "ASSETS_DIR", tmp_path)
    guides = tmp_path / "en.pokemon-gl.com" / "support" / "faq" / "en"
    guides.mkdir(parents=True)
    page = (b'<dl class="supprot_comDl"><dt>Questions</dt></dl><dl class="supprot_comDl clear"><dt><img src="/x/txtimg04.gif" /></dt></dl><ul>'
            b'<li class="menu01"><a href="/support/faq/en/Register.pdf"><img /></a></li>\n<li class="menu03"><a href="/support/faq/en/Sleep.pdf"><img /></a></li>'
            b'</ul><div class="supprot_pdfBox clearfix"><div><a></a></div><p>Reader</p>\n</div><p>Websites</p>')
    assert assets._only_archived_guides(page) == b'<dl class="supprot_comDl"><dt>Questions</dt></dl><p>Websites</p>'
    (guides / "Sleep.pdf").touch()
    out = assets._only_archived_guides(page)
    assert b"Sleep.pdf" in out
    assert b"Register.pdf" not in out
    assert b"txtimg04" in out
    assert assets._only_archived_guides(b"<p>other</p>") == b"<p>other</p>"


def test_a_page_missing_in_a_language_is_the_english_one(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setattr(assets, "ASSETS_DIR", tmp_path)
    for name, text in {"en.pokemon-gl.com/error/logout_error/index.html": "logged out", "en.pokemon-gl.com/error.php": "error",
                       "de.pokemon-gl.com/wifi/index.html": "deutsch", "en.pokemon-gl.com/wifi/index.html": "english",
                       "en.pokemon-gl.com/only/picture.png": "x"}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    client = app.test_client()
    client.set_cookie("dw_lang", "de")

    assert client.get("/error/logout_error/").text == "logged out"
    assert client.get("/error/logout_error").location == "/error/logout_error/"
    assert client.get("/error.php?code=502").text == "error"
    assert client.get("/wifi/").text == "deutsch"
    assert client.get("/only/picture.png").status_code == 404  # pages only: a picture has to be there in the language
    assert client.get("/nothing/").status_code == 404
    (tmp_path / "secret.html").write_text("outside of the site folders")
    assert client.get("/../secret.html").status_code == 404
