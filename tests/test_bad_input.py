"""A call with a missing parameter must not cost the player anything."""
import pytest

from tests.test_two_players import CHERI, CHESTO, app, players  # noqa: F401 (players is a fixture)


def test_a_half_sent_swap_keeps_the_item(players) -> None:  # noqa: F811
    ash, gary = players
    ash.give(CHERI, 1)
    gary.give(CHESTO, 1)
    try:
        gary.client.get("/api/", query_string={"p": "pdw.item.item_trade_update", "other_member_id": ash.id, "item_id": CHESTO})
    except KeyError:
        pass
    assert gary.has(CHESTO) == 1


@pytest.mark.parametrize(("method", "name", "params"), [
    ("get", "pdw.home.friend_island", {}),  # parameter missing
    ("get", "pdw.item.item_list", {"page": "1.5", "rowcount": "1.5", "offset": "1.5"}),  # not a number
    ("get", "pdw.item.friend_trade_list", {"other_member_savedata_id": "99999999999999999999"}),  # too big for the database
    ("post", "pdw.croft.kinomi_sowing", {}),
    ("post", "pdw.interior.my_interior_insert", {"my_interior_id": "-1", "interior_id": "-1"}),
])
def test_bad_input_is_answered_400(players, method: str, name: str, params: dict) -> None:  # noqa: F811
    client, query = players[0].client, {"p": name, **params}
    answer = client.get("/api/", query_string=query) if method == "get" else client.post("/api/", data=query)
    assert answer.status_code == 400


@pytest.mark.parametrize("body", ["junk", "p=hb&aaaa", "&"])
def test_a_body_that_is_no_form_is_answered_400(body: str) -> None:
    answer = app.test_client().post("/api/?p=hb", data=body, content_type="application/x-www-form-urlencoded")
    assert answer.status_code == 400


def test_an_expected_refusal_leaves_no_traceback(monkeypatch) -> None:
    warnings = []
    monkeypatch.setattr(app.logger, "warning", lambda *args, **kwargs: warnings.append(args))
    client = app.test_client()
    for response in (client.get("/api/", query_string={"p": "pgl.mail.friend_list"}),
                     client.post("/api/?p=pgl.member.profile.friend_block", data={"friend_member_savedata_id": "1"})):
        assert response.status_code == 400
    assert not warnings
