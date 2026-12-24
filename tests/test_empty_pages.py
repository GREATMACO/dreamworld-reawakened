"""Texts and pages: those without data on this server say "nothing here", and don't break."""
import pytest

from api.server import create_app
from utils.patching import substitutions

client = create_app().test_client()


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
    assert answer("GET", "pdw.campaign.campaign_list") == {"campaign_list": []}
    assert answer("GET", "pdw.home.campaign_island_list") == {"campaign_island_list": []}  # "Go to the special home."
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


def test_the_wake_up_dialog_keeps_its_letters() -> None:
    """Ruffle drops a letter where these two lines wrap on their own."""
    with create_app().test_request_context():
        text = substitutions.apply_substitutions(
            "<a>to meet the Pokémon you took.</a><b>to appear on the Friend Board.</b>".encode(), "pdw_strings.xml").decode()
    assert text == "<a>to meet the Pokémon\nyou took.</a><b>to appear on the Friend\nBoard.</b>"
