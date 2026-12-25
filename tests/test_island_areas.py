"""Which Dream Island area a visit leads to: the original unlock rules, and a type preference that still leaves variety."""
import time
from collections import Counter
from itertools import groupby
from urllib.parse import urlencode

import pytest

from api import pdw_dreamland as island
from api.server import create_app
from game_sync_server.entralinked.utility.db_manager import db
from utils import save_data

FOREST, SEA, SKY, MOUNTAIN, MANOR, CAVE, PARK = "3", "4", "5", "6", "7", "8", "9"
NORMAL, GROUND, GHOST, WATER, ICE, DRAGON, DARK = 0, 4, 7, 10, 14, 15, 16
RUNS = 40_000

app = create_app()


def player(points: int, badges: int = 8, types: tuple[int, int] = (DRAGON, DRAGON)) -> dict:
    return {"experiment_point": points, "player_badge_num": badges, "type1": types[0], "type2": types[1]}


def shares(who: dict, game: str = "b2w2") -> dict[str, float]:
    return {area: n / RUNS for area, n in Counter(island._pick_area(who, game) for _ in range(RUNS)).items()}


# https://bulbapedia.bulbagarden.net/wiki/Pokémon_Dream_World#Areas and https://w.atwiki.jp/pkmnbw2/pages/25.html
@pytest.mark.parametrize(("game", "points", "badges", "areas"), [
    ("bw", 0, 0, {FOREST, MANOR, MOUNTAIN, CAVE, PARK}),
    ("bw", 2499, 8, {FOREST, MANOR, MOUNTAIN, CAVE, PARK}),
    ("bw", 2500, 3, {FOREST, MANOR, MOUNTAIN, CAVE, PARK}),
    ("bw", 2500, 4, {FOREST, MANOR, MOUNTAIN, CAVE, PARK, SKY}),
    ("bw", 4999, 8, {FOREST, MANOR, MOUNTAIN, CAVE, PARK, SKY}),
    ("bw", 5000, 7, {FOREST, MANOR, MOUNTAIN, CAVE, PARK, SKY}),
    ("bw", 5000, 8, {FOREST, MANOR, MOUNTAIN, CAVE, PARK, SKY, SEA}),
    ("b2w2", 0, 0, {SEA, CAVE, PARK}),
    ("b2w2", 1499, 8, {SEA, CAVE, PARK}),
    ("b2w2", 1500, 3, {SEA, CAVE, PARK}),
    ("b2w2", 1500, 4, {SEA, CAVE, PARK, SKY, MANOR}),  # 2500 is the Black and White number
    ("b2w2", 2999, 8, {SEA, CAVE, PARK, SKY, MANOR}),
    ("b2w2", 3000, 7, {SEA, CAVE, PARK, SKY, MANOR}),
    ("b2w2", 3000, 8, {SEA, CAVE, PARK, SKY, MANOR, FOREST, MOUNTAIN}),
])
def test_areas_open_at_the_original_points_and_badges(game: str, points: int, badges: int, areas: set[str]) -> None:
    assert set(island._open_areas(player(points, badges), game)) == areas
    assert set(shares(player(points, badges), game)) == areas  # and each of them really comes up


@pytest.mark.parametrize(("types", "points", "expected"), [
    ((DRAGON, DRAGON), 1500, {SEA: 1/5, CAVE: 1/5, PARK: 1/5, SKY: 1/5, MANOR: 1/5}),
    ((DARK, ICE), 1500, {CAVE: 3/8, MANOR: 2/8, SEA: 1/8, SKY: 1/8, PARK: 1/8}),  # Sneasel
    ((GHOST, GHOST), 1500, {MANOR: 3/7, CAVE: 1/7, SEA: 1/7, SKY: 1/7, PARK: 1/7}),
    ((GHOST, GHOST), 0, {CAVE: 1/3, SEA: 1/3, PARK: 1/3}),  # its area is not open yet
    ((ICE, ICE), 0, {CAVE: 3/5, SEA: 1/5, PARK: 1/5}),
    ((GROUND, GROUND), 3000, {MOUNTAIN: 3/10, CAVE: 2/10, SEA: 1/10, PARK: 1/10, SKY: 1/10, MANOR: 1/10, FOREST: 1/10}),
])
def test_distribution(types: tuple[int, int], points: int, expected: dict[str, float]) -> None:
    measured = shares(player(points, types=types))
    assert set(measured) == set(expected)
    for area, share in expected.items():
        assert measured[area] == pytest.approx(share, abs=0.015), area


@pytest.mark.parametrize("type_id", island._AREA_BONUS)
@pytest.mark.parametrize(("game", "points"), [("bw", 0), ("bw", 5000), ("b2w2", 0), ("b2w2", 1500), ("b2w2", 3000)])
def test_no_area_takes_over(type_id: int, game: str, points: int) -> None:
    """With the old shares a Ghost type at 1500 points came to Spooky Manor in 78 % of the visits."""
    weights = island._area_weights([type_id, type_id], island._open_areas(player(points), game))
    assert max(weights.values()) / sum(weights.values()) <= 0.6
    assert min(weights.values()) / sum(weights.values()) >= 0.09


def _longest_streak(areas: list[int]) -> int:
    return max(len(list(run)) for _, run in groupby(areas))


def test_reloading_the_page_does_not_change_the_draw() -> None:
    """The testers' guess: the reload on the way home resets something. Same calls as the page makes, with and without it."""
    def visit(reload: bool, gscd: str) -> list[int]:
        db.write_gscd(gscd)
        db.update(gscd, "player_data", lambda data: data.setdefault("member", {}).update(
            play_status=1, sleep_pokemon_count=1, rom_id=23, point=0, pokemon_no=215, world_id=1,
            last_started_at=int(time.time()), **player(1500, types=(DARK, ICE))))
        db.update(gscd, "sleeping_pokemon", lambda sleeper: sleeper.update(pokemon_no=215, form_no=0))
        client = app.test_client()
        with client.session_transaction() as session:
            session["gscd"] = gscd
        areas = []
        for _ in range(150):
            if reload:
                for call in ("pdw.home.dsd_keep", "pdw.home.pdw_start"):
                    body = urlencode({"p": call})
                    assert client.post("/api/", data=body, content_type="application/x-www-form-urlencoded").status_code == 200
            save_data.update_member({"dreamland_visits_left": 0}, gscd)  # an empty island is drawn the same way, only faster
            areas.append(client.get("/api/?p=pdw.dreamland.top").get_json()["dreamland_area_id"])
        return areas

    for reload, gscd in ((False, "AREAS00001"), (True, "AREAS00002")):
        areas = visit(reload, gscd)
        measured = {area: n / len(areas) for area, n in Counter(areas).items()}
        for area, share in {108: 3/8, 107: 2/8, 104: 1/8, 105: 1/8, 109: 1/8}.items():
            assert measured[area] == pytest.approx(share, abs=0.17), (reload, area)
        assert _longest_streak(areas) < 16
