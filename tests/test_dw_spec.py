"""Our data and rules against the original Dream World (see DW-ORIGINAL-SPEC.md for the sources).

tests/dw_original.json is made from PKHeX's Encounters5Dream.cs: per island area, species number -> special moves.
Areas 3-9 are Black and White, 103-109 Black 2 and White 2.
"""
import json
from pathlib import Path

import pytest

from api import pdw_croft, pdw_dreamland, pdw_home, pdw_item
from game_sync_server.entralinked.utility.db_manager import db
from utils import befriend, save_data
from utils.data import load_json_data

ORIGINAL = json.loads((Path(__file__).parent / "dw_original.json").read_text(encoding="utf-8"))
ISLANDS = load_json_data("dream_islands")


def _contents(area: str):
    for object_id in ISLANDS["areas"][area]:
        for content in ISLANDS["objects"][str(object_id)]["contents"]:
            if "pokemon_no" in content:
                yield ISLANDS["objects"][str(object_id)], content


@pytest.mark.parametrize("area", sorted(ORIGINAL, key=int))
def test_each_area_has_the_original_species_and_moves(area: str) -> None:
    ours: dict[str, list[set[int]]] = {}
    for _slot, content in _contents(area):
        ours.setdefault(str(content["pokemon_no"]), []).append({move for move in content["special_moves"] if move})
    assert sorted(ours) == sorted(ORIGINAL[area])
    for species, rows in ours.items():
        for moves in rows:  # every gender row
            assert sorted(moves) == ORIGINAL[area][species], (area, species)


def test_black_2_and_white_2_need_5000_points_where_black_and_white_need_7500() -> None:
    tiers = {slot["min_points"] for area in ISLANDS["areas"] if int(area) > 100 for slot, _ in _contents(area)}
    assert 5_000 in tiers and 7_500 not in tiers
    assert 7_500 in {slot["min_points"] for area in ISLANDS["areas"] if int(area) < 100 for slot, _ in _contents(area)}


def test_dream_point_awards() -> None:
    assert (pdw_croft.HARVEST_POINTS, pdw_croft.FRIEND_WATERING_POINTS, pdw_item.SWAP_POINTS) == (10, 10, 1)
    assert (befriend.WISH_POINTS, pdw_dreamland.MINIGAME_POINTS, pdw_home.DAILY_BONUS_POINTS) == (50, 20, 50)


def test_500_points_in_a_dream_give_one_level() -> None:
    gscd = "SPECLVL001"
    db.write_gscd(gscd)
    db.update(gscd, "player_data", lambda data: data.setdefault("member", {}).update(point=480, experiment_point=480, play_status=2))
    db.update(gscd, "game_sync", lambda data: data.update(items=[], encounters=[], levels_gained=0))
    save_data.award_points(10, gscd)
    assert db.read(gscd, "game_sync")["levels_gained"] == 0
    save_data.award_points(10, gscd)
    save_data.award_points(100, gscd)
    assert db.read(gscd, "game_sync")["levels_gained"] == 1
