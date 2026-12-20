"""Dream Island encounters: gender follows the species' real ratio, species frequency is unchanged."""
import random
from collections import Counter

from api import pdw_dreamland
from utils import pokemon

N = 20000
SLOT = {"contents": [
    {"object_pokemon_id": 1, "weight": 100, "pokemon_no": 25, "form_no": 0, "sex_id": 0},       # 50/50
    {"object_pokemon_id": 2, "weight": 20, "pokemon_no": 25, "form_no": 0, "sex_id": 1},
    {"object_pokemon_id": 3, "weight": 60, "pokemon_no": 1, "form_no": 0, "sex_id": 0},         # 87.5 % male
    {"object_pokemon_id": 4, "weight": 30, "pokemon_no": 1, "form_no": 0, "sex_id": 1},
    {"object_pokemon_id": 5, "weight": 40, "pokemon_no": 113, "form_no": 0, "sex_id": 1},       # female only
    {"object_pokemon_id": 6, "weight": 50, "pokemon_no": 81, "form_no": 0, "sex_id": 9},        # genderless
    {"object_pokemon_id": 7, "weight": 25, "pokemon_no": 29, "form_no": 0, "sex_id": 1},        # 50/50, only a female row
    {"object_pokemon_id": 8, "weight": 10},                                                      # item
]}


def _rolls() -> list[dict]:
    random.seed(1234)
    return [pdw_dreamland._pick_content(SLOT) for _ in range(N)]


def _male_share(rolls: list[dict], species: int) -> float:
    rows = [r for r in rolls if r.get("pokemon_no") == species]
    return 100 * sum(r["sex_id"] == 0 for r in rows) / len(rows)


def test_ratios_in_data_match_expectation() -> None:
    assert pokemon.info(25)["gender_ratio"] == [0, 1]
    assert pokemon.info(1)["gender_ratio"] == [0, 0, 0, 0, 0, 0, 0, 1]
    assert pokemon.info(113)["gender_ratio"] == [1]
    assert pokemon.info(81)["gender_ratio"] == [2]


def test_even_species_is_half_male() -> None:
    assert abs(_male_share(_rolls(), 25) - 50) <= 2


def test_starter_is_87_5_percent_male() -> None:
    assert abs(_male_share(_rolls(), 1) - 87.5) <= 2


def test_female_only_and_genderless() -> None:
    rolls = _rolls()
    assert {r["sex_id"] for r in rolls if r.get("pokemon_no") == 113} == {1}
    assert {r["sex_id"] for r in rolls if r.get("pokemon_no") == 81} == {9}


def test_missing_gender_row_falls_back_to_existing_row() -> None:
    assert {r["sex_id"] for r in _rolls() if r.get("pokemon_no") == 29} == {1}


def test_species_frequency_unchanged() -> None:
    rolls = _rolls()
    total = sum(c["weight"] for c in SLOT["contents"])
    counts = Counter(r.get("pokemon_no", "item") for r in rolls)
    expected = Counter()
    for c in SLOT["contents"]:
        expected[c.get("pokemon_no", "item")] += c["weight"]
    for key, weight in expected.items():
        assert abs(100 * counts[key] / N - 100 * weight / total) <= 1.5, key


def test_real_table_keeps_species_frequency_and_real_ratios() -> None:
    """Over the whole real table, species shares equal the old (male+female row sum) shares and genders follow pokemon.json."""
    random.seed(99)
    data = pdw_dreamland._DREAMLAND
    male = female = 0
    for slot in data["objects"].values():
        pokes = [c for c in slot["contents"] if "pokemon_no" in c]
        if not pokes:
            continue
        total = sum(c["weight"] for c in slot["contents"])
        counts = Counter()
        for _ in range(3000):
            c = pdw_dreamland._pick_content(slot)
            counts[(c.get("pokemon_no"), c.get("form_no"))] += 1
        expected = Counter()
        for c in slot["contents"]:
            expected[(c.get("pokemon_no"), c.get("form_no"))] += c["weight"]
        for key, weight in expected.items():
            assert abs(counts[key] / 3000 - weight / total) < 0.07
    for slot in data["objects"].values():
        for _ in range(50):
            c = pdw_dreamland._pick_content(slot)
            if "pokemon_no" in c and c["sex_id"] != 9:
                male += c["sex_id"] == 0
                female += c["sex_id"] == 1
    assert 0.35 < male / (male + female) < 0.65  # old table: about 71 % male
