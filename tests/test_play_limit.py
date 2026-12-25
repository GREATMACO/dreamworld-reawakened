"""The 1 hour play window and the 20 hour wait: what pgl.top.init reports and what pdw_start allows."""
import time
from itertools import count
from urllib.parse import urlencode

import pytest

from api import pgl_top
from api.server import create_app
from game_sync_server.entralinked.utility.db_manager import db
from utils import save_data
from utils.constants import SECONDS_PER_HOUR

app = create_app()
_players = count(1)
WAIT = 20 * SECONDS_PER_HOUR


class Player:
    def __init__(self, started_ago: int | None) -> None:
        self.gscd = f"LIMIT{next(_players):05d}"
        db.write_gscd(self.gscd)
        member = {"play_status": 1, "sleep_pokemon_count": 1, "dreamland_visits_left": 5, "rom_id": 21, "point": 0, "pokemon_no": 25,
                  "last_started_at": None if started_ago is None else int(time.time()) - started_ago}
        db.update(self.gscd, "player_data", lambda data: data.setdefault("member", {}).update(member))
        db.update(self.gscd, "sleeping_pokemon", lambda sleeper: sleeper.update(pokemon_no=25, form_no=0))
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["gscd"] = self.gscd

    def started_at(self) -> int | None:
        return save_data.read_member(self.gscd).get("last_started_at")

    def start(self) -> int:
        body = urlencode({"p": "pdw.home.pdw_start"})
        return self.client.post("/api/", data=body, content_type="application/x-www-form-urlencoded").status_code


@pytest.fixture(autouse=True)
def limit_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pgl_top, "DISABLE_PLAY_TIME_LIMIT", False)


def test_the_flag_is_off_by_default() -> None:
    assert pgl_top.DISABLE_PLAY_TIME_LIMIT is False


@pytest.mark.parametrize(("ago", "state"), [
    (None, "open"),                    # never played
    (0, "reenter"),                    # just started
    (SECONDS_PER_HOUR - 5, "reenter"),
    (SECONDS_PER_HOUR + 5, "closed"),  # the hour is over
    (WAIT - 5, "closed"),
    (WAIT + 5, "open"),                # the 20 hours are over
])
def test_window_state(ago: int | None, state: str) -> None:
    assert save_data.play_window_state(Player(ago).gscd) == state


def test_remaintime_counts_down_the_20_hours() -> None:
    assert save_data.get_nextstart_remaintime(Player(None).gscd) == 0
    assert abs(save_data.get_nextstart_remaintime(Player(0).gscd) - WAIT) <= 2
    assert abs(save_data.get_nextstart_remaintime(Player(2 * SECONDS_PER_HOUR).gscd) - 18 * SECONDS_PER_HOUR) <= 2


def test_start_after_the_wait_begins_a_new_session() -> None:
    player = Player(WAIT + 60)
    assert player.start() == 200
    assert time.time() - player.started_at() < 5


def test_reentering_inside_the_hour_keeps_the_original_start() -> None:
    player = Player(30 * 60)
    before = player.started_at()
    assert player.start() == 200
    assert player.started_at() == before


def test_start_after_the_hour_is_refused_and_changes_nothing() -> None:
    player = Player(2 * SECONDS_PER_HOUR)
    before = player.started_at()
    assert player.start() != 200
    assert player.started_at() == before


def test_the_flag_bypasses_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pgl_top, "DISABLE_PLAY_TIME_LIMIT", True)
    player = Player(2 * SECONDS_PER_HOUR)
    assert player.start() == 200
    assert time.time() - player.started_at() < 5


def timecheck(player: Player) -> int:
    body = urlencode({"p": "pdw.home.pdw_timecheck"})
    return player.client.post("/api/", data=body, content_type="application/x-www-form-urlencoded").status_code


def test_timecheck_passes_inside_the_hour_and_fails_after_it() -> None:
    assert timecheck(Player(10 * 60)) == 200
    assert timecheck(Player(None)) == 200
    assert timecheck(Player(SECONDS_PER_HOUR + 60)) != 200
    assert timecheck(Player(WAIT + 60)) == 200


def _keep(player: Player) -> int:
    return player.client.post("/api/", data=urlencode({"p": "pdw.home.dsd_keep"}),
                              content_type="application/x-www-form-urlencoded").status_code


def _progress(player: Player) -> tuple:
    member = save_data.read_member(player.gscd)
    return member.get("point"), member.get("dreamland_visits_left")


def test_our_reload_keeps_points_and_visits_left() -> None:
    player = Player(10 * 60)
    save_data.update_member({"point": 60, "dreamland_visits_left": 3}, player.gscd)
    assert _keep(player) == 200
    assert player.start() == 200
    assert _progress(player) == (60, 3)
    assert player.start() == 200  # once only: any later start resets as before
    assert _progress(player)[0] == 0


def test_keep_does_not_carry_into_a_new_session() -> None:
    player = Player(WAIT + 60)
    save_data.update_member({"point": 60, "dreamland_visits_left": 0}, player.gscd)
    assert _keep(player) == 200
    assert player.start() == 200
    point, visits = _progress(player)
    assert point == 0 and visits >= 10


# After 1 hour and 5 minutes the player has to leave. The SWFs show that dialog; the server stops whoever they miss.
OVER = SECONDS_PER_HOUR + 6 * 60


def _get(player: Player, call: str):
    return player.client.get("/api/", query_string={"p": call})


@pytest.mark.parametrize("call", ["pdw.dreamland.top", "pdw.home.my_island", "pdw.home.my_island_area", "pdw.home.friend_island"])
def test_no_new_screen_opens_when_the_play_time_is_over(call: str) -> None:
    answer = _get(Player(OVER), call)
    assert answer.get_json() == {"error": {"code": 403, "details": {"is_pdw_timeout": 1}}}  # bfp.common.Connection leaves
    assert answer.headers["X-Time-Over"] == "1"  # the page leaves for the SWFs with an older Connection


@pytest.mark.parametrize("ago", [None, 0, SECONDS_PER_HOUR - 5, SECONDS_PER_HOUR + 4 * 60, SECONDS_PER_HOUR + 5 * 60 + 10])
def test_the_five_extra_minutes_are_free(ago: int | None) -> None:
    """The original warned every minute after the hour and closed at 1:05."""
    assert not save_data.is_play_time_over(Player(ago).gscd)


def test_leaving_still_works_when_the_play_time_is_over() -> None:
    player = Player(OVER)
    db.update(player.gscd, "game_sync", lambda data: data.update(items=[], encounters=[]))
    for call in ("pdw.home.board_pokemon_list", "pdw.item.item_list", "pdw.home.pdw_end"):  # "Exit and prepare to wake up"
        answer = _get(player, call)
        assert answer.status_code == 200 and "X-Time-Over" not in answer.headers, call
    assert save_data.read_member(player.gscd)["play_status"] == 3


def test_an_empty_time_limit_never_ends_the_play_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pgl_top, "DISABLE_PLAY_TIME_LIMIT", True)
    assert "X-Time-Over" not in _get(Player(OVER), "pdw.home.my_island_area").headers
