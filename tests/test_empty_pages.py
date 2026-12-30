"""Texts and pages: those without data on this server say "nothing here", and don't break."""
import pytest

import config
from api.server import create_app
from utils import patching
from utils.account_manager import accounts
from utils.patching import substitutions

client = create_app().test_client()
with client.session_transaction() as session:
    session["gscd"] = "EMPTYPAGES"  # pdw.* calls need a login


def answer(method: str, name: str) -> object:
    if method == "GET":
        response = client.get("/api/", query_string={"p": name})
    else:
        response = client.post("/api/", data={"p": name})
    assert response.status_code == 200, name
    return response.get_json(force=True)


@pytest.mark.parametrize(("method", "name"), [
    ("GET", "gbu.worldbattle.worldbattle_list"), ("GET", "pgl.mail.mail_receive_list"), ("GET", "pgl.mail.mail_question_list"),
    ("POST", "pgl.mail.mail_send_list"), ("POST", "pgl.mail.mail_genre_list")])
def test_lists_are_empty(method: str, name: str) -> None:
    assert answer(method, name) == []


def test_promotions_mail_pals_and_trades_are_empty() -> None:
    assert answer("GET", "pgl.mail.friend_list") == {"cnt": 0, "list": []}
    assert answer("GET", "gts.journal.trade_list") == {"trade_list": []}  # not made-up trades


def test_the_battle_tab_does_not_offer_a_competition() -> None:
    profile = answer("GET", "pgl.member.profile.my_gbu_profile")
    assert (profile["worldbattle_history"], profile["video_code"]) == ([], [])
    assert "status" not in profile["worldbattle_status"]  # 0 reads "A competition is available to enter."


def test_the_trade_tab_has_the_time_and_no_trades() -> None:
    history = answer("GET", "gts.profile.gts_history")
    assert (history["trade_history"], history["bookmark_list"]) == ([], [])
    assert {name: len(value) for name, value in history["last_batchtime"].items()} == {"yyyy": 4, "mm": 2, "dd": 2, "hh": 2, "mi": 2}


def test_reports_open_on_the_tab_with_data() -> None:
    [sub] = substitutions._file_subs("en")["report.js"]
    assert sub.old in b"states.type = validate(path[1], ['gts', 'gbu', 'wifi-competitions', 'global-records']);"
    assert sub.new.startswith(b"validate(path[1], ['global-records'")


@pytest.mark.parametrize("name", ["battledata.json", "battledata_en.json", "battledata_ko.json"])
def test_the_battle_ticker_gets_an_empty_list(name: str) -> None:
    answer = client.get(f"/swf/json/{name}?r=1")
    assert answer.status_code == 200
    assert answer.get_json() == {"battle_history_list": []}


def test_a_census_without_countries_has_no_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(accounts, "get_country_id", lambda _username: None)
    assert answer("GET", "pgl.journal.census")["census_list"] == []


def test_pages_behind_the_proxy_load_nothing_over_http(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "ACCOUNT_PAGE", "/dw/account")
    policy = client.get("/api/", query_string={"p": "hb"}).headers["Content-Security-Policy"]
    assert policy == "upgrade-insecure-requests; frame-ancestors 'self'"


def test_the_scripts_ask_for_our_files_without_http() -> None:
    for name in ("this.host", "that.host", "self.host", "host", "PGL.Report.host"):
        line = f"x('http://' + {name}.getSwfHost() + '/a.swf');".encode()
        assert patching.apply_substitutions(line, "pgl.js") == f"x('//' + {name}.getSwfHost() + '/a.swf');".encode()
