"""Two players use the house, garden, Share Shelf, map, room, and island through the Flask app."""
import hashlib
import time

import pytest
from flask.testing import FlaskClient
from werkzeug.security import generate_password_hash

from api import pdw_home
from api.pdw_dreamland import _CONTENTS
from api.server import create_app
from game_sync_server.entralinked.model.player.player import new_player_data
from game_sync_server.entralinked.utility.db_manager import db
from utils import managers, save_data
from utils.account_manager import accounts
from utils.berries import to_item_id
from utils.constants import DreamPalStatus
from utils.decor import CATALOG, MASTER_IDS

app = create_app()
CHERI, CHESTO, MASTER_BALL = 149, 150, 1


class Player:
    """A tucked-in player with an account, logged in."""

    def __init__(self, name: str, gscd: str, savedata_id: int) -> None:
        self.name, self.gscd, self.id = name, gscd, savedata_id
        db.write_gscd(gscd)
        member = {"avator_id": 1, "pgl_name": name, "player_name": name, "rom_id": 21, "trial_flag": 0, "langcode": 2,
                  "player_badge_num": 0, "pokemon_no": 25, "form_no": 0, "member_savedata_id": savedata_id, "member_id": savedata_id, "world_id": 1,
                  "play_status": 2, "sleep_pokemon_count": 1, "dreamland_visits_left": 5, "experiment_point": 0, "point": 0,
                  "type1": 12, "type2": 12, "country_id": 1, "last_started_at": None}
        record = new_player_data(savedata_id)
        record["member"].update(member)
        db.update(gscd, "player_data", lambda data: data.update(record))
        db.update(gscd, "sleeping_pokemon", lambda s: s.update(
            pokemon_no=25, form_no=0, type1=12, type2=12, pokemon_nickname="Pika", oyaname=name, level=5, sex=0,
            personality=1, ball_name=4, is_shiny=False))
        db.update(gscd, "chest_data", lambda chest: chest.update(cnt=0, list=[]))
        db.update(gscd, "game_sync", lambda sync: sync.update(items=[], encounters=[], hours_played=1, minutes_played=2))
        db.update_rows("share_slots", gscd, lambda rows: rows.clear())
        assert accounts.create_account(name, generate_password_hash("pikachu123"), "", 1, 1, "token" + name)
        accounts.activate_account("token" + name)
        accounts.mark_registered(name)
        accounts.link_gscd(name, gscd)
        self.client: FlaskClient = app.test_client()
        answer = self.client.post("/api/?p=pgl.top.login", data={"username": name, "password": "pikachu123"})
        assert answer.get_json() == {}

    def get(self, name: str, **params: object) -> object:
        return self._answer(self.client.get("/api/", query_string={"p": name, **params}))

    def post(self, name: str, **params: object) -> object:
        return self._answer(self.client.post("/api/", data={"p": name, **params}))

    @staticmethod
    def _answer(response) -> object:
        assert response.status_code == 200, response.get_data(as_text=True)[:200]
        return response.get_json(force=True)

    def refused(self, method: str, name: str, **params: object) -> bool:
        response = (self.client.get("/api/", query_string={"p": name, **params}) if method == "get"
                    else self.client.post("/api/", data={"p": name, **params}))
        return response.status_code >= 400 or "error" in (response.get_json(force=True, silent=True) or {})

    def give(self, item_id: int, count: int) -> None:
        managers.get_chest(self.gscd).add_item(item_id, count)

    def has(self, item_id: int) -> int:
        stack = managers.get_chest(self.gscd).fetch_item_by_id(item_id)
        return stack["item_cnt"] if stack else 0

    def ripen(self, croft_id: int) -> None:
        def age(rows: list[dict]) -> None:
            for row in rows:
                if row["my_croft_id"] == croft_id:
                    for field in ("planted_at", "updated_at"):
                        row[field] -= 200 * 3600
                    row["watered_at"] = int(time.time())
        db.update_rows("garden_plots", self.gscd, age)


@pytest.fixture
def players() -> tuple[Player, Player]:
    with accounts._conn as conn:
        for table in ("accounts", "account_gscds", "login_tokens"):
            conn.execute(f"DELETE FROM {table}")
    pair = Player("Ash", "TWOPLAY001", 7001), Player("Gary", "TWOPLAY002", 7002)
    db.write_gscd("TWOPLAY001")
    if db.dream_pal_status(pair[0].gscd, pair[1].gscd):
        pair[0].post("pgl.member.profile.pdw_friend_delete", friend_member_savedata_id=pair[1].id)
    return pair


# ---- Share Shelf ----

def test_taking_an_item_from_another_players_shelf(players) -> None:
    ash, gary = players
    ash.give(CHERI, 2)
    gary.give(CHESTO, 1)
    [slot] = ash.get("pdw.item.item_exhibit_update", item_id=CHERI, x=1, y=1)
    assert ash.has(CHERI) == 1
    assert [s["item_id"] for s in gary.get("pdw.item.friend_trade_list", other_member_savedata_id=ash.id)] == [CHERI]

    [swapped] = gary.get("pdw.item.item_trade_update", other_member_id=ash.id, other_material_id=slot["material_id"],
                         item_id=CHESTO)
    assert (swapped["item_id"], swapped["old_item_id"], swapped["pgl_name"]) == (CHESTO, CHERI, "Gary")
    assert (gary.has(CHERI), gary.has(CHESTO)) == (1, 0)
    assert ash.has(CHERI) == 1 and ash.has(CHESTO) == 0
    [mine] = ash.post("pdw.item.item_trade_list")
    ash.get("pdw.item.item_return_update", material_id=mine["material_id"])
    assert ash.has(CHESTO) == 1


def test_a_shelf_item_can_be_taken_only_once_and_nothing_is_lost(players) -> None:
    ash, gary = players
    ash.give(CHERI, 1)
    gary.give(CHESTO, 2)
    [slot] = ash.get("pdw.item.item_exhibit_update", item_id=CHERI, x=1, y=1)
    take = dict(other_member_id=ash.id, other_material_id=slot["material_id"], item_id=CHESTO)
    gary.get("pdw.item.item_trade_update", **take)
    assert gary.refused("get", "pdw.item.item_trade_update", **take)
    assert (gary.has(CHERI), gary.has(CHESTO)) == (1, 1)
    assert gary.refused("get", "pdw.item.item_trade_update", **{**take, "item_id": MASTER_BALL})  # doesn't have one


def test_a_taken_shelf_slot_gives_the_item_back(players) -> None:
    ash, _ = players
    ash.give(CHERI, 2)
    ash.get("pdw.item.item_exhibit_update", item_id=CHERI, x=1, y=1)
    assert ash.refused("get", "pdw.item.item_exhibit_update", item_id=CHERI, x=1, y=1)
    assert ash.has(CHERI) == 1


# ---- sending items to the game ----

def test_items_sent_to_the_game_leave_the_chest_and_come_back(players) -> None:
    ash, _ = players
    ash.give(CHERI, 5)
    ash.post("pdw.item.item_delivery_update", **{"item_id[0]": f"{CHERI}_3"})
    assert ash.has(CHERI) == 2
    assert [(i["pokeitem_id"], i["item_cnt"]) for i in ash.get("pdw.item.item_list", status=2)["list"]] == [(CHERI, 3)]
    ash.post("pdw.item.item_delivery_update", **{"item_id[0]": f"{CHERI}_3"})  # the same again changes nothing
    assert ash.has(CHERI) == 2
    ash.post("pdw.item.item_delivery_update", **{"item_id[]": ""})
    assert ash.has(CHERI) == 5
    ash.post("pdw.item.item_delivery_update", **{"item_id[0]": f"{CHERI}_20"})  # never more than the chest has
    assert ash.get("pdw.item.item_list", status=2)["list"][0]["item_cnt"] == 5


def test_a_negative_count_creates_no_items(players) -> None:
    ash, _ = players
    assert ash.refused("post", "pdw.item.item_delivery_update", **{"item_id[0]": f"{MASTER_BALL}_-50"})
    assert ash.has(MASTER_BALL) == 0


# ---- garden ----

def test_planting_watering_and_harvesting(players) -> None:
    ash, _ = players
    ash.give(CHERI, 2)
    plots = ash.get("pdw.croft.my_croft_list")["croft_list"]
    assert len(plots) >= 6
    plot = plots[0]["my_croft_id"]
    db.update_rows("garden_plots", ash.gscd, lambda rows: [row.update(pokeitem_id=None) for row in rows] and None)
    planted = ash.post("pdw.croft.kinomi_sowing", my_croft_id=plot, pokeitem_id=CHERI)["croft_list"][0]
    assert (planted["pokeitem_id"], planted["dirt_hp"], planted["kinomi_state"]) == (CHERI, 100, 0)
    assert ash.has(CHERI) == 1
    ash.post("pdw.croft.kinomi_watering", my_croft_id=plot)

    assert ash.refused("post", "pdw.croft.kinomi_harvesting", my_croft_id=plot)  # not ripe
    ash.ripen(plot)
    got = ash.post("pdw.croft.kinomi_harvesting", my_croft_id=plot)
    assert got["pokeitem_id"] == CHERI and got["count"] >= 2
    assert ash.has(CHERI) == 1 + got["count"]
    assert ash.refused("post", "pdw.croft.kinomi_harvesting", my_croft_id=plot)


def test_a_bad_planting_costs_nothing_and_leaves_the_garden_working(players) -> None:
    ash, _ = players
    ash.give(CHERI, 2)
    ash.give(MASTER_BALL, 1)
    plot = ash.get("pdw.croft.my_croft_list")["croft_list"][0]["my_croft_id"]
    db.update_rows("garden_plots", ash.gscd, lambda rows: [row.update(pokeitem_id=None) for row in rows] and None)
    assert ash.refused("post", "pdw.croft.kinomi_sowing", my_croft_id=plot, pokeitem_id=MASTER_BALL)
    assert ash.refused("post", "pdw.croft.kinomi_sowing", my_croft_id=999999, pokeitem_id=CHERI)
    ash.post("pdw.croft.kinomi_sowing", my_croft_id=plot, pokeitem_id=CHERI)
    assert ash.refused("post", "pdw.croft.kinomi_sowing", my_croft_id=plot, pokeitem_id=CHERI)  # occupied
    assert (ash.has(CHERI), ash.has(MASTER_BALL)) == (1, 1)
    assert ash.get("pdw.croft.my_croft_list")["croft_list"]


def test_watering_a_friends_garden(players) -> None:
    ash, gary = players
    ash.give(CHERI, 1)
    db.update_rows("garden_plots", ash.gscd, lambda rows: [row.update(pokeitem_id=None) for row in rows] and None)
    plot = ash.get("pdw.croft.my_croft_list")["croft_list"][0]["my_croft_id"]
    ash.post("pdw.croft.kinomi_sowing", my_croft_id=plot, pokeitem_id=CHERI)
    gary.get("pdw.home.friend_island", friend_member_savedata_id=ash.id)
    before = gary.get("pdw.croft.friend_croft_list", member_savedata_id=ash.id)["remains_watering"]
    after = gary.post("pdw.croft.friend_kinomi_watering", member_savedata_id=ash.id, my_croft_id=plot)["remains_watering"]
    assert after == before - 1
    [print_] = [p for p in ash.get("pdw.home.footprint_list")["list"] if p["pgl_name"] == "Gary"]
    assert print_["water_flag"]


def test_a_growing_dry_plant_of_a_friend_can_be_watered_and_a_ripe_one_never_looks_dry(players) -> None:
    """pdw_farm.swf lets a visitor water a plant that still grows once its soil is at 70 or less, and shows such soil as dry."""
    ash, gary = players
    now, hour = int(time.time()), 3600

    def plant(rows: list[dict]) -> None:
        for row, hours in zip(rows, (10, 200), strict=False):  # a Cheri Berry grows for 18 hours
            row.update(pokeitem_id=CHERI, dirt_hp=100, kinomi_state=0, berry_hp=5, planted_at=now - hours * hour,
                       updated_at=now - hours * hour, watered_at=now - hours * hour)

    db.update_rows("garden_plots", ash.gscd, plant)
    growing, ripe = gary.get("pdw.croft.friend_croft_list", member_savedata_id=ash.id)["croft_list"][:2]
    assert growing["kinomi_state"] < 4 and growing["dirt_hp"] <= 70
    assert ripe["kinomi_state"] == 4 and ripe["dirt_hp"] == 100
    assert [row["dirt_hp"] for row in db.read_rows("garden_plots", ash.gscd)][1] < 70  # only shown, not watered

    answer = gary.post("pdw.croft.friend_kinomi_watering", member_savedata_id=ash.id, my_croft_id=growing["my_croft_id"])
    assert answer["croft_list"][0]["dirt_hp"] == 100
    assert ash.get("pdw.croft.my_croft_list")["croft_list"][0]["dirt_hp"] == 100  # the owner sees it too


# ---- Dream Pals ----

def test_dream_pal_request_accept_and_delete(players) -> None:
    ash, gary = players
    assert [f["pgl_name"] for f in ash.get("pdw.home.my_island_area")["friend_list"]] == ["Gary"]
    assert ash.post("pdw.home.friend_request", friend_member_savedata_id=gary.id) == {"joined": 0}
    assert gary.post("pdw.home.friend_request", friend_member_savedata_id=ash.id) == {"joined": 1}
    for me, other in ((ash, gary), (gary, ash)):
        assert [f["pgl_name"] for f in me.get("pdw.home.friend_list")["list"]] == [other.name]
        assert me.get("pdw.home.friend_island", friend_member_savedata_id=other.id)["friend_status"]


# 30 points for each new Dream Pal and at most 50, as in the original

def _points(gscd: str) -> int:
    return save_data.read_member(gscd).get("experiment_point") or 0


def test_both_get_30_points_once(players) -> None:
    ash, gary = players
    for player in players:  # an earlier test may have made them pals before
        db.update(player.gscd, "player_data", lambda data: data.pop("pal_bonus", None))
    before = (_points(ash.gscd), _points(gary.gscd))
    ash.post("pdw.home.friend_request", friend_member_savedata_id=gary.id)
    assert (_points(ash.gscd), _points(gary.gscd)) == before
    gary.post("pdw.home.friend_accept", visitor_member_savedata_id=ash.id)
    assert (_points(ash.gscd), _points(gary.gscd)) == (before[0] + 30, before[1] + 30)
    gary.post("pdw.home.friend_request", friend_member_savedata_id=ash.id)  # already pals
    db.remove_dream_pal(ash.gscd, gary.gscd)
    ash.post("pdw.home.friend_request", friend_member_savedata_id=gary.id)
    gary.post("pdw.home.friend_accept", visitor_member_savedata_id=ash.id)
    assert (_points(ash.gscd), _points(gary.gscd)) == (before[0] + 30, before[1] + 30)


def test_a_full_pal_list_takes_no_more_and_loses_none(players, monkeypatch) -> None:
    ash, gary = players
    monkeypatch.setattr(pdw_home, "MAX_DREAM_PALS", 1)
    db.write_gscd("PALFULL001")
    db.request_dream_pal(ash.gscd, "PALFULL001", save_data.now_jst_str())  # one open request of Ash's own
    refused = ash.post("pdw.home.friend_request", friend_member_savedata_id=gary.id)
    assert "1" in refused["error"]["details"]["friend_request"]
    assert db.dream_pal_status(ash.gscd, gary.gscd) == DreamPalStatus.NONE
    # Gary may still ask Ash, but Ash can't accept
    assert gary.post("pdw.home.friend_request", friend_member_savedata_id=ash.id) == {"joined": 0}
    assert "error" in ash.post("pdw.home.friend_accept", visitor_member_savedata_id=gary.id)
    assert db.dream_pal_status(ash.gscd, gary.gscd) == DreamPalStatus.REQUESTED
    assert db.dream_pals(ash.gscd, DreamPalStatus.REQUESTING) == ["PALFULL001"]
    db.remove_dream_pal(ash.gscd, gary.gscd)  # the other tests start without a request between them
    db.remove_dream_pal(ash.gscd, "PALFULL001")


def test_an_awake_pal_gets_no_level_for_the_next_dream(players) -> None:
    gscd = players[1].gscd
    save_data.update_member({"play_status": 0, "point": 495}, gscd)
    db.update(gscd, "game_sync", lambda data: data.update(levels_gained=0))
    save_data.award_points(30, gscd)
    assert db.read(gscd, "game_sync")["levels_gained"] == 0


def test_a_player_without_a_username_goes_by_their_trainer_name(players) -> None:
    ash, gary = players

    def names() -> list[str]:
        assert ash.get("pdw.home.friend_island", friend_member_savedata_id=gary.id)  # leaves a footprint
        return [ash.get("pdw.home.my_island_area")["friend_list"][0]["pgl_name"],
                ash.get("pgl.member.profile.friend_profile", friend_member_savedata_id=gary.id)["pgl_name"],
                gary.get("pgl.top.init")["member"]["pgl_name"]]

    save_data.update_member({"pgl_name": "dsdTWOPLAY0", "player_name": "Blue"}, gary.gscd)
    assert names() == ["Blue"] * 3
    save_data.update_member({"player_name": None}, gary.gscd)  # the bridge doesn't know the trainer yet
    assert names() == ["dsdTWOPLAY0"] * 3
    save_data.update_member({"pgl_name": "Gary", "player_name": "Blue"}, gary.gscd)  # a picked username stays
    assert names() == ["Gary"] * 3


def test_the_map_shows_the_most_recently_active_players_first(players) -> None:
    ash, gary = players
    misty = Player("Misty", "TWOPLAY003", 7003)
    brock = Player("Brock", "TWOPLAY004", 7004)

    def on_map() -> list[str]:
        return [f["pgl_name"] for f in ash.get("pdw.home.my_island_area")["friend_list"]]

    for player, active in ((gary, None), (misty, 100), (brock, 200)):
        save_data.update_member({"last_started_at_timezone": active}, player.gscd)
    assert on_map() == ["Brock", "Misty", "Gary"]
    save_data.record_session_start(300, gary.gscd)
    assert on_map() == ["Gary", "Brock", "Misty"]


def test_my_page_for_both_players(players) -> None:
    ash, gary = players
    assert ash.get("pgl.member.profile.friend_list") == {"list": [], "cnt": 0}  # not the player as their own friend
    assert ash.get("pgl.member.profile.friend_profile", friend_member_savedata_id=gary.id)["pgl_name"] == "Gary"
    avatars = [a["avator_id"] for a in ash.post("pgl.member.profile.avator_list")["avator_list"]]
    ash.post("pgl.member.profile.avator_select", avator_id=avatars[-1])
    assert gary.get("pgl.member.profile.friend_profile", friend_member_savedata_id=ash.id)["avator_id"] == avatars[-1]
    assert ash.refused("post", "pgl.member.profile.avator_select", avator_id=99999)


# ---- room and catalogue ----

def test_buying_decor_costs_and_can_be_placed(players) -> None:
    ash, gary = players
    decor = next(d for d in CATALOG.values() if d.catalog_id is not None and d.cost and d.id not in MASTER_IDS)
    listed = ash.get("pdw.interior.interior_list", interior_catalog_id=decor.catalog_id)
    assert decor.id in [int(entry["interior_id"]) for entry in listed]
    assert ash.refused("post", "pdw.interior.my_interior_insert", interior_id=decor.id)  # no Berries
    for berry_id, count in decor.cost:
        ash.give(to_item_id(berry_id), count + 1)
    [bought] = ash.post("pdw.interior.my_interior_insert", interior_id=decor.id)
    assert [ash.has(to_item_id(berry_id)) for berry_id, _ in decor.cost] == [1] * len(decor.cost)

    my_id = bought["my_interior_id"]
    ash.post("pdw.interior.interior_layout_update", **{"interior[0]": f"{my_id}_3_4_1"})
    for island in (ash.get("pdw.home.my_island"), gary.get("pdw.home.friend_island", friend_member_savedata_id=ash.id)):
        assert my_id in [entry["my_interior_id"] for entry in island["arranged_interior_list"]]
    assert gary.refused("post", "pdw.interior.interior_layout_update", **{"interior[0]": f"{my_id}_3_4_1"})
    ash.post("pdw.interior.interior_layout_update", **{"interior[0]": f"{my_id}_3_4_0"})
    assert ash.get("pdw.home.my_island")["arranged_interior_list"] == []


def test_decor_that_is_not_for_sale_cannot_be_bought(players) -> None:
    ash, _ = players
    assert ash.refused("post", "pdw.interior.my_interior_insert", interior_id=987654)
    for decor in CATALOG.values():
        if decor.catalog_id is None:
            assert ash.refused("post", "pdw.interior.my_interior_insert", interior_id=decor.id)


# ---- island ----

def test_an_island_item_is_given_once_and_only_when_it_was_there(players) -> None:
    ash, _ = players
    item = next(c for c in _CONTENTS.values() if "item_id" in c)
    result = hashlib.md5(b"x").hexdigest()
    grab = dict(object_id=1, object_pokemon_id=item["object_pokemon_id"], pokeitem_id=0, result=result)
    assert ash.refused("post", "pdw.dreamland.game_clear", **grab)
    assert ash.has(item["item_id"]) == 0

    for _ in range(40):
        db.update(ash.gscd, "player_data", lambda data: data["member"].update(dreamland_visits_left=5))
        offered = [o for o in ash.get("pdw.dreamland.top")["object_list"] if "pokemon" not in o]
        if offered:
            break
    grab = dict(object_id=offered[0]["object_id"], object_pokemon_id=offered[0]["object_pokemon_id"], pokeitem_id=0,
                result=result)
    reward = ash.post("pdw.dreamland.game_clear", **grab)["item"]
    assert ash.has(reward["pokeitem_id"]) == 1
    assert ash.refused("post", "pdw.dreamland.game_clear", **grab)
    assert ash.has(reward["pokeitem_id"]) == 1


def test_a_mini_game_gives_points_once(players) -> None:
    ash, _ = players
    game = next(o for o in ash.get("pdw.dreamland.top")["object_list"] if "pokemon" in o)
    key = f"1{game['otoken']}{game['object_pokemon_id']}".encode()
    won = dict(object_id=game["object_id"], object_pokemon_id=game["object_pokemon_id"], pokeitem_id=0,
               result=hashlib.md5(key).hexdigest())
    points = lambda: db.read(ash.gscd, "player_data")["member"]["experiment_point"]  # noqa: E731
    ash.post("pdw.dreamland.game_clear", **won)
    first = points()
    assert first > 0
    assert ash.refused("post", "pdw.dreamland.game_clear", **won)
    assert points() == first


def test_the_tree_shows_the_other_players_pokemon(players) -> None:
    ash, gary = players
    [bubble] = [b for b in ash.get("pdw.dreamland.tree_top")["pokemon_list"] if b["pgl_name"] == "Gary"]
    assert (bubble["member_savedata_id"], bubble["nickname"], bubble["oyaname"]) == (gary.id, "Pika", "Gary")
    assert (bubble["pokename"], bubble["level"], bubble["type1"], bubble["pokekaku"]) == ("Pikachu", 5, "Electric", "Lonely")


def test_the_tree_hides_players_who_hide_their_page(players) -> None:
    ash, _gary = players
    accounts.set_privacy("Gary", "pgl_privacy", "nobody")
    assert "Gary" not in [b["pgl_name"] for b in ash.get("pdw.dreamland.tree_top")["pokemon_list"]]


def test_favorite_battle_videos(players) -> None:
    ash, gary = players
    add = lambda code: ash.post("pgl.member.profile.video_regist", video_code=code)  # noqa: E731
    assert add("12-34567-89012") == add("12-34567-89012") == {"video_code": [{"video_code": "12-34567-89012"}]}
    assert ash.get("pgl.member.profile.my_gbu_profile")["video_code"] == [{"video_code": "12-34567-89012"}]
    assert gary.get("pgl.member.profile.friend_gbu_profile", friend_member_savedata_id=ash.id)["video_code"] == [
        {"video_code": "12-34567-89012"}]
    assert "error" in add("<b>") and "error" in add("12-34567-8901")
    for n in range(5):
        assert "error" not in add(f"00-00000-0000{n}")
    assert "error" in add("00-00000-00009")  # six are the limit
    left = ash.post("pgl.member.profile.video_delete", video_code="12-34567-89012")["video_code"]
    assert len(left) == 5 and {"video_code": "12-34567-89012"} not in left


def test_the_log_out_button_logs_out(players) -> None:
    ash, _gary = players
    assert ash.get("pgl.top.init")["username"] == "Ash"
    answer = ash.client.get("/?p=logout")
    assert (answer.status_code, answer.headers["Location"]) == (302, "/")
    assert ash.get("pgl.top.init") == {}


def test_a_pal_who_woke_up_is_not_offered_for_a_visit(players) -> None:
    ash, gary = players
    ash.post("pdw.home.friend_request", friend_member_savedata_id=gary.id)
    gary.post("pdw.home.friend_request", friend_member_savedata_id=ash.id)
    assert ash.get("pdw.home.friend_list")["cnt"] == 1
    db.update(gary.gscd, "sleeping_pokemon", lambda sleeper: sleeper.clear())
    assert ash.get("pdw.home.friend_list") == {"list": [], "cnt": 0}
