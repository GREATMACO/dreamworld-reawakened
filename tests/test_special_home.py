"""The special home "Pokémon Café" and its island, the Pokémon Café Forest."""
import hashlib
import xml.etree.ElementTree as ET
from collections import Counter

import pytest

from api import pdw_dreamland as island
from api.server import create_app
from config import SUPPORTED_LANGUAGES
from game_sync_server.entralinked.model.player.player import new_player_data
from game_sync_server.entralinked.utility.db_manager import db
from utils import assets, managers, save_data

ASSETS = "/src/swf/pdw/assets"
GSCD = "CAFETESTAA"
# https://bulbapedia.bulbagarden.net/wiki/Pokémon_Café_Forest_(Dream_World); PKHeX Encounters5Dream.cs has the same moves
POKEMON = {61: [240, 114, 352], 133: [270, 204, 129], 235: [166, 445, 214], 412: [182, 450, 173]}
ITEMS = {157, 30, 31, 32, 33, 82, 83, 84, 221, 50, 134}

needs_archive = pytest.mark.skipif(not (assets.ASSETS_DIR / "ja.pokemon-gl.com").is_dir(), reason="dreamworld_assets is not here")


def new_client(rom: int = 22, visits: int = 99, points: int = 0):
    db.write_gscd(GSCD)
    data = new_player_data(77)
    data["member"].update(gscd=GSCD, rom_id=rom, langcode=2, pokemon_no=7, sleeping_flag=1, play_status=2, type1=10, type2=10,
                          sleep_pokemon_count=1, experiment_point=points, player_badge_num=0, dreamland_visits_left=visits)
    db.update(GSCD, "player_data", lambda d: (d.clear(), d.update(data)))
    db.update(GSCD, "sleeping_pokemon", lambda d: d.update(pokemon_no=7, form_no=0, type1=10, type2=10))
    client = create_app().test_client()
    with client.session_transaction() as session:
        session["gscd"] = GSCD
    return client


def call(client, name: str, **data):
    if data:
        return client.post("/api/", data={"p": name, **data}).get_json(force=True)
    return client.get("/api/", query_string={"p": name}).get_json(force=True)


def test_the_cafe_is_on_the_map_of_special_homes() -> None:
    assert call(new_client(), "pdw.home.campaign_island_list") == {
        "campaign_island_list": [{"campaign_island_id": 1, "campaign_island_name": "Pokémon Café"},
                                 {"campaign_island_id": 4, "campaign_island_name": "Pokémon Movie"}]}


def test_the_forest_has_the_documented_pokemon_and_items_only() -> None:
    contents = [c for slot in island._SPECIAL["objects"].values() for c in slot["contents"]]
    assert {c["pokemon_no"]: c["special_moves"] for c in contents if "pokemon_no" in c} == POKEMON
    assert {c["form_no"] for c in contents if "pokemon_no" in c} == {0}  # Burmy with the Plant Cloak
    assert {c["item_id"] for c in contents if "item_id" in c} == ITEMS


def test_the_ids_do_not_clash_with_the_islands() -> None:
    special = [c["object_pokemon_id"] for slot in island._SPECIAL["objects"].values() for c in slot["contents"]]
    usual = {c["object_pokemon_id"] for slot in island._DREAMLAND["objects"].values() for c in slot["contents"]}
    assert len(special) == len(set(special)) and not usual & set(special)
    assert not island._SPECIAL["objects"].keys() & island._DREAMLAND["objects"].keys()


@pytest.mark.parametrize("rom", [20, 21, 22, 23])
def test_a_visit(rom: int) -> None:
    client = new_client(rom, visits=2)
    answer = call(client, "pdw.dreamland.campaign_island_top")
    assert answer["dreamland_area_id"] == 50 and len(answer["object_list"]) == 17
    found = [o for o in answer["object_list"] if "pokemon" in o]
    assert found and {o["pokemon"]["pokemon_no"] for o in found} <= POKEMON.keys()
    assert {o["minigame_id"] for o in found} == {11}  # Pokémon Bistro
    assert call(client, "pdw.dreamland.campaign_island_top")["object_list"]
    assert call(client, "pdw.dreamland.campaign_island_top")["object_list"] == []  # it counts like any other visit


def test_all_four_come_up() -> None:
    seen: Counter = Counter()
    for _ in range(200):
        slot = island._SPECIAL["objects"]["9001"]
        seen[island._pick_content(slot)["pokemon_no"]] += 1
    assert seen.keys() == POKEMON.keys() and min(seen.values()) > 20


def test_the_usual_visit_never_leads_there() -> None:
    client = new_client(points=10_000)
    assert all(call(client, "pdw.dreamland.top")["dreamland_area_id"] in range(103, 110) for _ in range(40))


def test_rewards_are_kept_once() -> None:
    client = new_client()
    objects = call(client, "pdw.dreamland.campaign_island_top")["object_list"]
    mon = next(o for o in objects if "pokemon" in o)
    content = str(mon["object_pokemon_id"])
    result = hashlib.md5(f"1{mon['otoken']}{content}".encode()).hexdigest()
    reward = call(client, "pdw.dreamland.game_clear", object_pokemon_id=content, pokeitem_id="0", result=result)
    assert reward["pokemon"]["pokemon_no"] in POKEMON
    [candidate] = save_data.read_player_data(GSCD)["befriended"]["candidates"]
    assert candidate["pokemon_no"] == reward["pokemon"]["pokemon_no"]
    assert candidate["move_id"] in POKEMON[candidate["pokemon_no"]]
    item = next(o for o in objects if "pokemon" not in o)
    reward = call(client, "pdw.dreamland.game_clear", object_pokemon_id=str(item["object_pokemon_id"]), pokeitem_id="0", result="x")
    assert reward["item"]["pokeitem_id"] in ITEMS and reward["item"]["pokeitem"]
    assert any(i["pokeitem_id"] == reward["item"]["pokeitem_id"] for i in managers.get_chest(GSCD).data["list"])


@needs_archive
@pytest.mark.parametrize("lang", SUPPORTED_LANGUAGES)
def test_every_language_has_its_files(lang: str) -> None:
    client = create_app().test_client()
    strings = client.get(f"{ASSETS}/{lang}/xml/special_home_strings.xml")
    texts = {e.get("id"): e.text for e in ET.fromstring(strings.data)}
    home = ET.fromstring(client.get(f"{ASSETS}/{lang}/spxml/sp_1.xml").data)
    used = {e.get("textid") or e.get("comment") for e in home.iter() if e.get("textid") or e.get("comment")}
    for name in used | {"y_aa_9", "y_zd_4", "y_aa_8", "h_ca_20", "fr_aa_8", "h_da_7"}:
        assert texts.get(name), name
    assert ET.fromstring(client.get(f"{ASSETS}/{lang}/xml/special_home_format.xml").data).tag == "data"
    assert client.get(f"{ASSETS}/{lang}/spimg/campaign_image_1.jpg").data[:2] == b"\xff\xd8"
    assert strings.headers["Cache-Control"] == "no-cache"


@needs_archive
def test_other_files_are_left_alone() -> None:
    client = create_app().test_client()
    assert b"campaign" in client.get(f"{ASSETS}/ja/spxml/sp_2.xml").data
    assert b"sp_interior_0_mat" not in client.get(f"{ASSETS}/en/xml/campaign_strings.xml").data


def test_the_game_asks_for_the_new_texts() -> None:
    from tests.test_patches import swf_body
    assert b"/xml/special_home_strings.xml" in swf_body("pdw.swf")


@needs_archive
def test_the_drinks_game_starts() -> None:
    """Pokémon Bistro never got past "Loading... 0%", see _Bistro_start_patch. The patched file has to be the one that is sent."""
    from utils.patching.ffdec import _patched_path, prewarm
    prewarm()
    original = (assets.SHARED_DIR / "src/swf/pdw/assets/game/game11.swf").read_bytes()
    served = create_app().test_client().get(f"{ASSETS}/game/game11.swf").data
    assert served == _patched_path("game11.swf").read_bytes() != original


def test_two_visits_fit_into_the_cookie() -> None:
    client = new_client()
    for _ in range(3):
        cookie = client.get("/api/", query_string={"p": "pdw.dreamland.campaign_island_top"}).headers["Set-Cookie"]
        assert len(cookie) < 4000  # browsers drop a cookie of more than 4096 bytes
