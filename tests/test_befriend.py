"""Befriending: game_clear -> tree_top -> tree_offer -> Friend Board, through the Flask app."""
import hashlib
from itertools import count
from urllib.parse import urlencode

import pytest

from api.server import create_app
from game_sync_server.entralinked.model.player.dream_data import DreamEncounter
from game_sync_server.entralinked.utility.db_manager import db
from utils import befriend, managers

BERRY = 149  # Cheri Berry, in the starting chest
NOT_A_BERRY = 1
_players = count(1)
app = create_app()


class Player:
    """A tucked-in player with a logged-in browser session."""

    def __init__(self, status: int = 1) -> None:
        self.gscd = f"TEST{next(_players):06d}"
        db.write_gscd(self.gscd)
        self.tuck_in(1, status)
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["gscd"] = self.gscd

    def tuck_in(self, dream: int, status: int = 1) -> None:
        member = {"play_status": status, "sleep_pokemon_count": dream, "dreamland_visits_left": 5, "rom_id": 21,
                  "experiment_point": 0, "point": 0, "player_badge_num": 0, "type1": 0, "type2": 0, "world_id": 1}

        def change(data: dict) -> None:
            data.setdefault("member", {}).update(member)

        db.update(self.gscd, "player_data", change)
        db.update(self.gscd, "sleeping_pokemon", lambda sleeper: sleeper.update(pokemon_no=25, form_no=0))

    def call(self, name: str, method: str = "get", **params: object) -> dict:
        if method == "get":
            return self.client.get("/api/", query_string={"p": name, **params}).get_json(force=True)
        response = self.client.post("/api/", data=urlencode({"p": name, **params}),
                                    content_type="application/x-www-form-urlencoded")
        return response.get_json(force=True, silent=True)  # None: refused with a server error

    def offered(self) -> list[dict]:
        """The island's Pokémon objects."""
        return [o for o in self.call("pdw.dreamland.top")["object_list"] if "pokemon" in o]

    def clear(self, obj: dict, rank: int = 5) -> dict:
        object_pokemon_id = obj["object_pokemon_id"]
        result = hashlib.md5(f"{rank}{obj['otoken']}{object_pokemon_id}".encode()).hexdigest()
        return self.call("pdw.dreamland.game_clear", "post", object_id=obj["object_id"],
                         object_pokemon_id=object_pokemon_id, pokeitem_id=0, result=result)

    def candidates(self) -> list[dict]:
        return self.call("pdw.dreamland.tree_top")["encount_list"]

    def befriend(self) -> dict:
        self.clear(self.offered()[0])
        return self.candidates()[-1]

    def offer(self, get_pokemon_id: object, berry: object = BERRY) -> dict:
        return self.call("pdw.dreamland.tree_offer", "post", pokeitem_id=berry, get_pokemon_id=get_pokemon_id)

    def board(self, status_type: int = 1, offset: int = 0, rowcount: int = 50) -> dict:
        return self.call("pdw.home.board_pokemon_list", status_type=status_type, offset=offset, rowcount=rowcount)

    def board_ids(self, status_type: int = 1) -> list[int]:
        return [e["get_pokemon_id"] for e in self.board(status_type)["pokemon_list"]]

    def take(self, *ids: object) -> dict:
        return self.call("pdw.home.board_pokemon_selects", "post",
                         **{f"get_pokemon_id[{n}]": value for n, value in enumerate(ids)})

    def wish_many(self, number: int) -> list[int]:
        """Befriend and wish for this many Pokémon."""
        content = {"pokemon_no": 81, "form_no": 0, "sex_id": 9, "action_type": 0}
        ids: list[int] = []
        with app.test_request_context():
            from flask import session
            session["gscd"] = self.gscd
            for _ in range(number):
                befriend.add(content, 33, f"board{next(_players)}")
                new_id = befriend.candidates()[-1]["get_pokemon_id"]
                assert befriend.wish(new_id, BERRY + len(ids) % 20)  # the chest has a few of each
                ids.append(new_id)
        return ids

    def encounters(self) -> list[dict]:
        return (db.read(self.gscd, "game_sync") or {}).get("encounters", [])

    def berries(self) -> int:
        stack = managers.get_chest(self.gscd).fetch_item_by_id(BERRY)
        return stack["item_cnt"] if stack else 0


def test_won_minigame_is_listed_with_the_fields_the_swf_reads() -> None:
    player = Player()
    obj = player.offered()[0]
    reward = player.clear(obj)
    [entry] = player.candidates()
    assert {"get_pokemon_id", "pokemon_no", "form_no", "pokename", "sex_id", "waza_name_disp", "waza_count",
            "speabi3", "type1", "type2", "updated_at"} <= entry.keys()
    assert entry["pokemon_no"] == obj["pokemon"]["pokemon_no"]
    assert entry["waza_name_disp"] == (reward["pokemon"]["waza_name_disp"] or "")
    date, time = entry["updated_at"].split(" ")  # the SWF splits it exactly like this
    assert len(date.split("-")) == 3 and time


def test_wish_queues_the_encounter_and_takes_one_berry() -> None:
    player = Player()
    obj = player.offered()[0]
    player.clear(obj)
    [entry] = player.candidates()
    before = player.berries()

    assert player.offer(entry["get_pokemon_id"]) == {}

    [encounter] = player.encounters()
    DreamEncounter(**encounter)  # upstream's game sync server must still be able to load it
    assert encounter["species"] == obj["pokemon"]["pokemon_no"]
    assert encounter["form"] == obj["pokemon"]["form_no"]
    assert encounter["gender"] in (0, 1, 2)
    assert encounter["animation"] == obj["pokemon"]["action_type"]
    assert 0 <= encounter["move"] <= 559
    assert player.berries() == before - 1
    assert player.candidates() == []


def test_befriending_and_wishing_keep_working_after_a_wish() -> None:
    player = Player()
    first, second = player.offered()[:2]
    player.clear(first)
    player.clear(second)
    a, b = player.candidates()
    assert player.offer(a["get_pokemon_id"]) == {}
    assert [c["get_pokemon_id"] for c in player.candidates()] == [b["get_pokemon_id"]]
    assert "error" in player.offer(a["get_pokemon_id"])  # already on the board
    player.clear(first)  # replayed: it is on the board, so not a candidate again
    assert len(player.candidates()) == 1

    player.clear(player.offered()[0])
    assert len(player.candidates()) == 2
    assert player.offer(b["get_pokemon_id"]) == {}
    assert player.board_ids() == [a["get_pokemon_id"], b["get_pokemon_id"]]
    assert len(player.encounters()) == 2


def test_board_lists_the_wished_pokemon_with_the_fields_the_swf_reads() -> None:
    player = Player()
    entry = player.befriend()
    assert player.board() == {"total_count": 0, "pokemon_list": []}
    player.offer(entry["get_pokemon_id"])
    listed = player.board()
    assert listed["total_count"] == 1
    assert listed["pokemon_list"] == [{**entry, "is_selected": 1}]
    assert player.board(2) == {"total_count": 0, "pokemon_list": []}


def test_after_the_next_tuck_in_a_selected_pokemon_is_sent() -> None:
    player = Player()
    [a] = player.wish_many(1)
    player.tuck_in(2)
    assert player.board_ids() == []
    assert player.board_ids(2) == [a]
    assert "error" in player.take(a)


def test_choosing_among_more_than_ten() -> None:
    player = Player()
    ids = player.wish_many(12)
    assert [e["is_selected"] for e in player.board()["pokemon_list"]] == [1] * 10 + [0] * 2
    assert len(player.encounters()) == 10

    assert player.take(ids[10], ids[11], ids[11]) == {}
    assert [e["is_selected"] for e in player.board()["pokemon_list"]] == [0] * 10 + [1] * 2
    assert len(player.encounters()) == 2

    player.tuck_in(2)
    assert player.board_ids(2) == [ids[11], ids[10]]  # sent, newest first
    assert player.board(2, offset=1, rowcount=10)["total_count"] == 2
    assert len(player.board(2, offset=1, rowcount=10)["pokemon_list"]) == 1
    # the ten left over all fit, so the game offers no choice: they are queued again
    assert [e["is_selected"] for e in player.board()["pokemon_list"]] == [1] * 10
    assert len(player.encounters()) == 10


@pytest.mark.parametrize("bad", ["abc", "-1", "1.5", "999999999"])
def test_bad_or_foreign_selection_changes_nothing(bad: str) -> None:
    owner, player = Player(), Player()
    [foreign] = owner.wish_many(1)
    [mine] = player.wish_many(1)
    before = player.encounters()
    assert "error" in player.take(mine, bad)
    assert "error" in player.take(foreign)
    assert player.encounters() == before
    assert player.board_ids() == [mine]


def test_at_most_ten_can_be_taken() -> None:
    player = Player()
    ids = player.wish_many(11)
    before = player.encounters()
    assert "error" in player.take(*ids)
    assert player.encounters() == before


def test_full_board_takes_no_berry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(befriend, "MAX_WAITING", 1)
    player = Player()
    player.wish_many(1)
    entry = player.befriend()
    berries = player.berries()
    assert "error" in player.offer(entry["get_pokemon_id"])
    assert player.berries() == berries


def test_wish_of_the_first_version_shows_up_on_the_board() -> None:
    player = Player()
    wished = player.befriend()
    player.clear(next(o for o in player.offered() if o["pokemon"]["pokemon_no"] != wished["pokemon_no"]))  # not a twin
    other = player.candidates()[-1]

    def first_version(data: dict) -> None:
        data["befriended"]["wished"] = True

    db.update(player.gscd, "player_data", first_version)
    candidate = (db.read(player.gscd, "player_data") or {})["befriended"]["candidates"][0]
    queued = {"species": candidate["pokemon_no"], "move": candidate["move_id"] or 0, "form": candidate["form_no"],
              "gender": 0, "animation": 0}
    db.update(player.gscd, "game_sync", lambda sync: sync.update(encounters=[queued]))

    assert player.board_ids() == [wished["get_pokemon_id"]]
    assert [c["get_pokemon_id"] for c in player.candidates()] == [other["get_pokemon_id"]]
    assert len(player.encounters()) == 1


@pytest.mark.parametrize("rank", [0, 6])  # failed, or a result matching no rank
def test_lost_or_forged_minigame_befriends_nobody(rank: int) -> None:
    player = Player()
    player.clear(player.offered()[0], rank)
    assert player.candidates() == []


def test_object_that_was_not_offered_is_not_stored() -> None:
    player = Player()
    shown = {o["object_pokemon_id"] for o in player.offered()}
    other = Player()
    foreign = next(o for o in other.offered() + other.offered() if o["object_pokemon_id"] not in shown)
    player.clear(foreign)  # a correct hash, but with another player's token
    assert player.candidates() == []


def test_one_island_object_counts_once() -> None:
    player = Player()
    obj = player.offered()[0]
    player.clear(obj)
    player.clear(obj)
    assert len(player.candidates()) == 1


def test_candidates_of_another_player_cannot_be_wished_for() -> None:
    owner, thief = Player(), Player()
    entry = owner.befriend()
    thief.befriend()
    berries = thief.berries()
    assert "error" in thief.offer(entry["get_pokemon_id"])
    assert (thief.encounters(), thief.berries()) == ([], berries)
    assert len(owner.candidates()) == 1


def test_missing_berry_leaves_the_wish_open() -> None:
    player = Player()
    entry = player.befriend()
    managers.get_chest(player.gscd).remove_item(BERRY, player.berries())
    assert "error" in player.offer(entry["get_pokemon_id"])
    assert player.encounters() == []
    assert len(player.candidates()) == 1
    assert player.offer(entry["get_pokemon_id"], BERRY + 1) == {}


@pytest.mark.parametrize("bad_id", ["", "-1", "1.5", "abc", "1 OR 1=1", "9" * 10, "999999999"])
def test_bad_ids_change_nothing(bad_id: str) -> None:
    player = Player()
    entry = player.befriend()
    berries = player.berries()
    assert "error" in player.offer(bad_id)
    assert "error" in player.offer(entry["get_pokemon_id"], bad_id)
    assert (player.encounters(), player.berries()) == ([], berries)
    assert len(player.candidates()) == 1


def test_only_berries_can_be_offered() -> None:
    player = Player()
    entry = player.befriend()
    assert "error" in player.offer(entry["get_pokemon_id"], NOT_A_BERRY)
    assert player.encounters() == []


@pytest.mark.parametrize("status", [0, 3])  # awake, ready to wake
def test_nothing_happens_unless_dreaming(status: int) -> None:
    player = Player()
    entry = player.befriend()
    player.tuck_in(1, status)
    assert player.candidates() == []
    assert "error" in player.offer(entry["get_pokemon_id"])
    assert player.encounters() == []


def test_new_tuck_in_forgets_the_candidates_and_old_visit_tokens() -> None:
    player = Player()
    old = player.offered()[:2]
    player.clear(old[0])
    [entry] = player.candidates()
    player.tuck_in(2)
    assert player.candidates() == []
    assert "error" in player.offer(entry["get_pokemon_id"])
    player.clear(old[1])  # the session still holds the previous dream's tokens
    assert player.candidates() == []


def test_without_a_login_nothing_is_read_or_written() -> None:
    client = app.test_client()
    answer = client.get("/api/?p=pdw.dreamland.tree_top")
    assert answer.get_json(force=True)["error"]["details"] == {"is_session_timeout": "1"}  # "You are logged out"
    assert answer.headers["X-Logged-Out"] == "1"
    response = client.post("/api/?p=pdw.dreamland.tree_offer", data="pokeitem_id=149&get_pokemon_id=1",
                           content_type="application/x-www-form-urlencoded")
    assert "error" in response.get_json(force=True)


def test_offer_is_post_only() -> None:
    player = Player()
    entry = player.befriend()
    response = player.client.get("/api/", query_string={"p": "pdw.dreamland.tree_offer", "pokeitem_id": BERRY,
                                                        "get_pokemon_id": entry["get_pokemon_id"]})
    assert response.status_code == 501
    assert player.encounters() == []


@pytest.mark.parametrize(("sex_id", "gender"), [(0, 0), (1, 1), (9, 2)])
def test_gender_and_move_mapping(sex_id: int, gender: int) -> None:
    player = Player()
    content = {"pokemon_no": 81, "form_no": 0, "sex_id": sex_id, "action_type": 6}
    with app.test_request_context():
        from flask import session
        session["gscd"] = player.gscd
        befriend.add(content, None, f"token{sex_id}")
        [candidate] = befriend.candidates()
        assert befriend.wish(candidate["get_pokemon_id"], BERRY)
    assert player.encounters() == [{"species": 81, "move": 0, "form": 0, "gender": gender, "animation": 6}]


def test_list_is_capped() -> None:
    player = Player()
    content = {"pokemon_no": 81, "form_no": 0, "sex_id": 9, "action_type": 0}
    with app.test_request_context():
        from flask import session
        session["gscd"] = player.gscd
        for i in range(befriend.MAX_CANDIDATES + 5):
            befriend.add(content, 33, f"token{i}")
        kept = befriend.candidates()
    assert len(kept) == befriend.MAX_CANDIDATES
    assert kept[-1]["otoken"] == f"token{befriend.MAX_CANDIDATES + 4}"


def test_a_second_tab_does_not_take_the_reward_from_the_first() -> None:
    # visits are random: the same object in both would rightly pay once per visit, so take two visits that do not share one
    for _ in range(50):
        player = Player()
        visit_1, visit_2 = player.offered(), player.offered()
        first, second = visit_1[0], visit_2[0]
        if (first["object_pokemon_id"] not in {o["object_pokemon_id"] for o in visit_2}
                and second["object_pokemon_id"] not in {o["object_pokemon_id"] for o in visit_1}):
            break
    else:
        raise AssertionError("no two visits without a shared object")
    assert player.clear(first)["pokemon"]["pokemon_no"] == first["pokemon"]["pokemon_no"]
    assert player.clear(second)["pokemon"]["pokemon_no"] == second["pokemon"]["pokemon_no"]
    assert len(player.candidates()) == 2
    assert player.clear(first) is None and player.clear(second) is None  # each one pays once
    third = player.offered()[0]
    player.offered()
    player.offered()
    player.clear(third)
    assert len(player.candidates()) == 2  # only the last two visits count


def test_a_session_from_before_the_two_visits_still_pays() -> None:
    player = Player()
    obj = player.offered()[0]
    with player.client.session_transaction() as session:
        session["dreamland_otokens"] = session["dreamland_otokens"][-1]
    assert player.clear(obj)["pokemon"]


def test_two_visits_fit_into_the_cookie() -> None:
    player = Player()
    player.offered()
    player.client.get("/api/", query_string={"p": "pdw.dreamland.top"})
    cookie = player.client.get_cookie("session")
    assert cookie is not None and len(cookie.value) < 3500  # browsers drop a cookie of more than 4096 bytes
