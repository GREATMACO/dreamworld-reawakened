"""Befriending: game_clear -> tree_top -> tree_offer, through the Flask app."""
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
        return response.get_json(force=True)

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


def test_only_one_wish_per_dream_and_nothing_is_stored_after_it() -> None:
    player = Player()
    first, second = player.offered()[:2]
    player.clear(first)
    player.clear(second)
    a, b = player.candidates()
    assert player.offer(a["get_pokemon_id"]) == {}
    berries, encounters = player.berries(), player.encounters()

    assert "error" in player.offer(b["get_pokemon_id"])
    assert "error" in player.offer(a["get_pokemon_id"])
    player.clear(player.offered()[0])
    assert player.candidates() == []
    assert (player.berries(), player.encounters()) == (berries, encounters)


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
    assert client.get("/api/?p=pdw.dreamland.tree_top").get_json(force=True)["encount_list"] == []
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
