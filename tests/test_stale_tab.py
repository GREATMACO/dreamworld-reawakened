"""A tab left open over the wake-up must not change the state of the awake game.

The bridge keeps the higher of its own and the site's play_status, so a status set on an awake
game would make the next tuck-in start as "ready to wake".
"""
import pytest

from api.server import create_app
from game_sync_server.entralinked.utility.db_manager import db
from utils import save_data

app = create_app()


@pytest.mark.parametrize("call", ["pdw.home.pdw_end", "pgl.member.profile.pdw_end_by_pgl", "pgl.member.profile.my_state"])
def test_an_awake_game_stays_awake(call: str) -> None:
    gscd = f"AWAKE{sum(map(ord, call)):05d}"
    db.write_gscd(gscd)
    db.update(gscd, "player_data", lambda data: data.setdefault("member", {}).update(play_status=0, sleeping_flag=0))
    db.update(gscd, "game_sync", lambda data: data.update(items=[], encounters=[]))
    client = app.test_client()
    with client.session_transaction() as session:
        session["gscd"] = gscd
    assert client.get("/api/", query_string={"p": call}).status_code == 200
    member = save_data.read_member(gscd)
    assert (member["play_status"], member["sleeping_flag"]) == (0, 0)
