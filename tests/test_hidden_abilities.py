"""The Dream World shows each island Pokémon with the hidden ability the DS game gives it on arrival."""
import json
from pathlib import Path

from api import pdw_dreamland as island
from utils import pokemon, text

# "<pokemon.json key>": ability id, for every form on an island: the B2W2 personal table (PKHeX personal_b2w2)
EXPECTED: dict[str, int] = json.loads((Path(__file__).parent / "hidden_abilities.json").read_text("utf-8"))


def test_every_island_pokemon_has_its_hidden_ability():
    on_islands = {pokemon.FORM_KEYS[c["pokemon_no"]][c["form_no"]]
                  for slot in island._SLOTS.values() for c in slot["contents"] if "pokemon_no" in c}
    assert on_islands <= EXPECTED.keys()
    assert {key: pokemon.POKEMON_INFO[key]["speabi3"] for key in on_islands} == {key: EXPECTED[key] for key in on_islands}


def test_smeargle_in_the_cafe_forest_has_moody():
    assert text.lookup_str("ability", pokemon.info(235)["speabi3"]) == "Moody"
