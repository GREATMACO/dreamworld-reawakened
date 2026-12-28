"""pdw.dreamland.*: Dream Island visits (pdw_island.swf), their minigame rewards, and the Tree of Dreams."""
import hashlib
import logging
from collections.abc import Sequence
from random import choice, choices, sample
from typing import TypeVar

from flask import session

from api.routes import Query, endpoint, query_id, query_int
from utils import befriend, managers, pokemon, save_data, text, visits
from utils.berries import is_berry
from utils.constants import is_b2w2
from utils.data import load_json_data
from utils.messages import message
from utils.models import BefriendCandidate, Member

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Not post-processing any of the raw data for now.
_DREAMLAND = load_json_data("dream_islands")
# The Pokémon Café Forest. The Pokémon, their moves and the items are documented (Serebii, Bulbapedia, PKHeX). Our own are
# the odds, the ids and the places, which are those of Pleasant Forest: the two maps have the same ones.
_SPECIAL = load_json_data("special_islands")
# island area id (3-9) -> {"req_points": {"bw", "b2w2"}, "req_badges": {"bw", "b2w2"}}
# (type preferences: _AREA_BONUS)
_UNLOCKS: dict[str, dict[str, dict[str, int]]] = _DREAMLAND["unlocks"]
_SLOTS = {int(object_id): slot for object_id, slot in {**_DREAMLAND["objects"], **_SPECIAL["objects"]}.items()}
_CONTENTS = {c["object_pokemon_id"]: c for slot in _SLOTS.values() for c in slot["contents"]}
_GENDERLESS_SEX_ID = 9  # sex_id of genderless rows in dream_islands.json; pokemon.json gender_ratio says [2]

OBJECTS_PER_VISIT = 17
B2W2_AREA_OFFSET = 100  # B2W2 use areas 103-109
CAFE_FOREST = 50  # the same for all games
MINIGAME_POINTS = 20
TREE_BUBBLES = 10  # as many as pdw_dreamtree.swf draws
SPECIAL_MOVE_COUNT = 4  # waza_count: every live capture says 4

# Minigame rank (1 best - 5 worst) -> % chance of the Pokémon's special move A, B, or C.
# Ranks 2, 3, and 4's odds are estimated. Rank 0 is a failure.
MOVE_CHANCES = {
    0: (0, 0, 0),
    1: (0, 50, 50),
    2: (20, 40, 40),
    3: (40, 32, 28),
    4: (60, 25, 15),
    5: (70, 20, 10),
}
_VISIT_TOKENS = "dreamland_otokens"  # session key: [{object_pokemon_id: otoken}] of the last visits, newest last
_KEPT_VISITS = 2  # a second tab must not take the reward from the first; more would not fit into the cookie
_VISIT_DREAM = "dreamland_dream"  # session key: befriend.dream_id() of this visit

# Tucked-in Pokémon type id -> {area id: how much more often it comes up}. Since June 2012 the type makes some areas
# "very likely" and others "more likely than usual", and a dual type gets the bonus of both its types (Pokémon guidebook
# of 2012-08-11, quoted at https://w.atwiki.jp/pkmnbw2/pages/25.html). No source has numbers, so these are ours: an area
# has a weight of 1, plus these. They are kept low enough that every open area still turns up regularly.
_VERY_LIKELY, _MORE_LIKELY = 2, 1
_AREA_BONUS: dict[int, dict[str, int]] = {
    0:  {"9": _MORE_LIKELY},                      # Normal: Dream Park
    1:  {"6": _MORE_LIKELY},                      # Fighting: Rugged Mountain
    2:  {"5": _VERY_LIKELY},                      # Flying: Windswept Sky
    3:  {"3": _MORE_LIKELY},                      # Poison: Pleasant Forest
    4:  {"6": _VERY_LIKELY, "8": _MORE_LIKELY},   # Ground: Rugged Mountain, Icy Cave
    5:  {"6": _MORE_LIKELY, "8": _MORE_LIKELY},   # Rock: Rugged Mountain, Icy Cave
    6:  {"3": _MORE_LIKELY},                      # Bug: Pleasant Forest
    7:  {"7": _VERY_LIKELY},                      # Ghost: Spooky Manor
    8:  {"6": _MORE_LIKELY, "8": _MORE_LIKELY},   # Steel: Rugged Mountain, Icy Cave
    9:  {"6": _MORE_LIKELY},                      # Fire: Rugged Mountain
    10: {"4": _VERY_LIKELY},                      # Water: Sparkling Sea
    11: {"3": _VERY_LIKELY},                      # Grass: Pleasant Forest
    12: {"3": _MORE_LIKELY},                      # Electric: Pleasant Forest
    13: {"7": _MORE_LIKELY},                      # Psychic: Spooky Manor
    14: {"8": _VERY_LIKELY},                      # Ice: Icy Cave
    15: {},                                       # Dragon: no preference
    16: {"7": _MORE_LIKELY},                      # Dark: Spooky Manor
}


def _weighted_choice(options: Sequence[T], weights: Sequence[float]) -> T:
    return choices(options, weights=weights, k=1)[0]


def _pokemon_fields(content: dict) -> dict:
    """Pokémon-related fields which are sent by both pdw.dreamland.top and game_clear."""
    info = pokemon.info(content["pokemon_no"], content["form_no"])
    return {
        "pokemon_no": content["pokemon_no"],
        "form_no":    content["form_no"],
        "pokename":   text.lookup_str("pokemon", content["pokemon_no"]),
        "sex_id":     content["sex_id"],
        "type1":      text.lookup_str("type", info["type1"]),
        "type2":      text.lookup_str("type", info["type2"]),
        "speabi1":    text.lookup_str("ability", info["speabi1"]),
        "speabi2":    text.lookup_str("ability", info["speabi2"]),
        "speabi3":    text.lookup_str("ability", info["speabi3"]),
    }


def _open_areas(player: Member, game_key: str) -> list[str]:
    """Return the area IDs (3-9) the player has the Dream Points and Badges for."""
    points, badges = player["experiment_point"], player["player_badge_num"] or 0
    return [area_id for area_id, unlock in _UNLOCKS.items()
            if points >= unlock["req_points"][game_key] and badges >= unlock["req_badges"][game_key]]


def _area_weights(type_ids: Sequence[int | None], area_ids: Sequence[str]) -> dict[str, int]:
    """Weight of each of these areas for a tucked-in Pokémon of these types. See _AREA_BONUS."""
    types = {t for t in type_ids if t is not None}  # a mono-type has type1 == type2
    return {area_id: 1 + sum(_AREA_BONUS[t].get(area_id, 0) for t in types) for area_id in area_ids}


def _pick_area(player: Member, game_key: str) -> str:
    """Return a random area ID (3-9) from the ones accessible to the player.

    The pick is weighted by the tucked-in Pokémon's types.
    """
    weights = _area_weights([player["type1"], player["type2"]], _open_areas(player, game_key))
    return _weighted_choice(list(weights), list(weights.values()))


def _pick_content(slot: dict) -> dict:
    """Pick a slot's content so a Pokémon's gender follows its species' real gender ratio.

    dream_islands.json has one row per gender of a form, and their weights are not the species'
    ratio. So pick the form first (its weight is the sum over its gender rows, which keeps how often
    a species appears), then roll the gender from pokemon.json's gender_ratio (a list of sex codes
    0 male, 1 female, 2 genderless, picked uniformly like the GTS does). If the form has no row
    for the rolled gender, the row it has is used.
    """
    forms: dict[tuple, list[dict]] = {}
    for content in slot["contents"]:  # an item has no pokemon_no, so it is its own "form"
        key = (content["pokemon_no"], content["form_no"]) if "pokemon_no" in content else content["object_pokemon_id"]
        forms.setdefault(key, []).append(content)
    rows = _weighted_choice(list(forms.values()), [sum(c["weight"] for c in r) for r in forms.values()])
    if len(rows) == 1 or "pokemon_no" not in rows[0]:
        return _weighted_choice(rows, [c["weight"] for c in rows])
    sex = choice(pokemon.info(rows[0]["pokemon_no"], rows[0]["form_no"])["gender_ratio"])
    sex_id = _GENDERLESS_SEX_ID if sex == 2 else sex
    matching = [c for c in rows if c["sex_id"] == sex_id] or rows
    return _weighted_choice(matching, [c["weight"] for c in matching])


def _object_entry(object_id: int, slot: dict, world_id: int) -> dict:
    """Build an encounter object, which is either a Pokémon with a mini-game or an item."""
    content = _pick_content(slot)
    entry = {
        "object_id":         object_id,
        "otoken":            save_data.generate_otoken(world_id),
        "public_date_from":  None,
        "public_date_to":    None,
        "object_category":   slot["object_category"],
        "minigame_id":       slot["minigame_id"],
        "kinomi_id":         0,
        "kinomi_count":      0,
        "pokeitem_id":       0,
        "object_pokemon_id": content["object_pokemon_id"],
    }
    if "pokemon_no" in content:
        entry["pokemon"] = {**_pokemon_fields(content), "action_type": content["action_type"]}
    return entry


def _minigame_rank(otoken: str, object_pokemon_id: str, result: str) -> int | None:
    """Return the mini-game rank that `result` encodes, or None if it matches none.

    pdw_island.swf sends result = md5(str(rank) + otoken + object_pokemon_id).
    """
    for rank in MOVE_CHANCES:
        if hashlib.md5(f"{rank}{otoken}{object_pokemon_id}".encode()).hexdigest() == result:
            return rank
    return None


def _visits() -> list[dict[str, str]]:
    """The objects still to be cleared of the last visits."""
    visits = session.get(_VISIT_TOKENS, [])
    return [visits] if isinstance(visits, dict) else visits  # a session from before 2026-12-25 holds one visit


def _take_token(object_pokemon_id: str, result: str) -> str | None:
    """Use up the object's otoken: the one `result` was made with, else the newest. None if it was not on the island."""
    visits = _visits()
    having = [visit for visit in reversed(visits) if object_pokemon_id in visit]
    if not having:
        return None
    visit = next((v for v in having if _minigame_rank(v[object_pokemon_id], object_pokemon_id, result) is not None), having[0])
    otoken = visit.pop(object_pokemon_id)
    session[_VISIT_TOKENS] = visits  # assigned, or Flask does not notice the change
    return otoken


def _special_move(content: dict, rank: int | None) -> int | None:
    """Pick special move A, B, or C by MOVE_CHANCES for the rank.

    An unknown rank counts as rank 0. Return None if no move has a chance.
    """
    chances = MOVE_CHANCES[0 if rank is None else rank]
    possible = [(move, chance) for move, chance in zip(content["special_moves"], chances, strict=False)
                if move is not None and chance > 0]
    if not possible:
        return None
    moves, weights = zip(*possible, strict=True)
    return _weighted_choice(moves, weights)


@endpoint("pdw.dreamland.top")
def top(_query: Query) -> dict:
    """Build a Dream Island visit.

    The island is picked by the player's Dream Points, badges, and Pokémon types. Each island
    has a fixed set of object slots, unlocked by Dream Points (base pool plus expansions).
    A visit shows OBJECTS_PER_VISIT of the unlocked slots at random. Once the session's
    visits (dreamland_visits_left) are used up, the island is empty.
    """
    player = save_data.read_member()
    b2w2 = is_b2w2(player["rom_id"])

    area_id = _pick_area(player, "b2w2" if b2w2 else "bw")
    if b2w2:
        area_id = str(int(area_id) + B2W2_AREA_OFFSET)
    return _visit(player, int(area_id), _DREAMLAND["areas"][area_id])


@endpoint("pdw.dreamland.campaign_island_top")
def campaign_island_top(_query: Query) -> dict:
    """Build a visit to the Pokémon Café Forest, where the special home's bridge leads. It counts like any other visit."""
    return _visit(save_data.read_member(), CAFE_FOREST, _SPECIAL["areas"][str(CAFE_FOREST)])


def _visit(player: Member, area_id: int, area_objects: list[int]) -> dict:
    """Use up a visit and put objects on the island."""
    if not save_data.use_dreamland_visit():
        return {"dreamland_area_id": area_id, "object_list": []}

    unlocked = [object_id for object_id in area_objects
                if _SLOTS[object_id]["min_points"] <= player["experiment_point"]]
    visit = sample(unlocked, min(OBJECTS_PER_VISIT, len(unlocked)))

    object_list = [_object_entry(object_id, _SLOTS[object_id], player["world_id"]) for object_id in visit]
    # game_clear needs each object's otoken to read the minigame rank out of `result`
    earlier = _visits() if session.get(_VISIT_DREAM) == befriend.dream_id() else []
    session[_VISIT_TOKENS] = [*earlier, {str(o["object_pokemon_id"]): o["otoken"] for o in object_list}][-_KEPT_VISITS:]
    session[_VISIT_DREAM] = befriend.dream_id()

    return {
        "dreamland_area_id": area_id,
        "object_list":       object_list,
    }


def befriended_entry(candidate: BefriendCandidate) -> dict:
    """A befriended Pokémon as pdw_dreamtree.swf and pdw_board.swf list it. They need updated_at ("date time")."""
    return {
        **_pokemon_fields(dict(candidate)),
        "get_pokemon_id": candidate["get_pokemon_id"],
        "waza_name_disp": text.lookup_str("move", candidate["move_id"]) or "",
        "waza_count":     SPECIAL_MOVE_COUNT,
        "updated_at":     candidate["updated_at"],
    }


def _tree_visitor(gscd: str) -> dict:
    """Another player's tucked-in Pokémon, as a bubble at the Tree of Dreams shows it."""
    member, pkmn = save_data.read_member(gscd), pokemon.get_sleeper(gscd)
    return {
        "pokemon_no":         pkmn["pokemon_no"],
        "form_no":            pkmn.get("form_no", 0),
        "pgl_name":           member.get("pgl_name"),
        "member_savedata_id": member.get("member_savedata_id"),
        "nickname":           pkmn.get("pokemon_nickname"),
        "pokename":           text.lookup_str("pokemon", pkmn["pokemon_no"]),
        "oyaname":            pkmn.get("oyaname"),
        "level":              pkmn.get("level"),
        "type1":              text.lookup_str("type", pkmn.get("type1")),
        "type2":              text.lookup_str("type", pkmn.get("type2")),
        "sex_id":             pkmn.get("sex"),
        "pokekaku":           text.lookup_str("nature", pkmn.get("personality")),
        "ball_name":          text.lookup_str("ball", pkmn.get("ball_name")),
    }


@endpoint("pdw.dreamland.tree_top")
def tree_top(_query: Query) -> dict:
    """Return the player's befriended Pokémon (encount_list) and those of other players (pokemon_list).

    The bubbles show players the visitor can also see on the Dream Pal map. With none, the tree has no bubbles.
    """
    others = visits.visible_players() if save_data.get_current_gscd() else []
    return {
        "pokemon_list": [_tree_visitor(gscd) for gscd in sample(others, min(TREE_BUBBLES, len(others)))],
        "encount_list": [befriended_entry(c) for c in befriend.candidates()],
    }


@endpoint("pdw.dreamland.tree_offer", methods=("POST",))
def tree_offer(query: Query) -> dict:
    """Wish for a befriended Pokémon (get_pokemon_id) by offering a Berry (pokeitem_id)."""
    get_pokemon_id, berry_id = query_id(query, "get_pokemon_id"), query_id(query, "pokeitem_id")
    if (get_pokemon_id is None or berry_id is None or not is_berry(berry_id)
            or not befriend.wish(get_pokemon_id, berry_id)):
        # bfp.common.Connection shows the details of an "error" response
        return {"error": {"code": 400, "details": {"tree_offer": message("bad_wish")}}}
    return {}


@endpoint("pdw.dreamland.game_clear", methods=("POST",))
def game_clear(query: Query) -> dict:
    """Process item rewards now, otherwise send the Pokémon reward data forward.

    The query holds `object_pokemon_id` (which content slot it was), `pokeitem_id`, and
    `result`. `pokeitem_id` is always 0 unless minigame 2 (Ice Cream Scoop) was played.
    Then it is the item id of the Berry that was used up. `result` is an MD5 of the game
    result (0 failure/abort, 1-5 success), the token, and object_pokemon_id.

    The special move (waza_name_disp) depends on the minigame rank read from result (see
    _special_move and MOVE_CHANCES). Return the reward, which is a Pokémon or an item.
    """
    logger.debug("game_clear %s", query)

    content = _CONTENTS.get(int(query["object_pokemon_id"]))
    if content is None:
        raise ValueError(f"Unknown object_pokemon_id: {query['object_pokemon_id']}")

    otoken = _take_token(query["object_pokemon_id"], query.get("result", ""))  # each object pays once
    if otoken is None:
        raise ValueError(f"object_pokemon_id {query['object_pokemon_id']} is not on this island, or was cleared before")

    if "pokemon_no" in content:
        pokeitem_id = query_int(query, "pokeitem_id", 0)
        if pokeitem_id:
            managers.get_chest().remove_item(pokeitem_id, 1)

        save_data.award_points(MINIGAME_POINTS)

        rank = _minigame_rank(otoken, query["object_pokemon_id"], query.get("result", ""))
        move_id = _special_move(content, rank)
        # only a won minigame (rank 1-5) of an object offered in this dream befriends the Pokémon
        if rank and session.get(_VISIT_DREAM) == befriend.dream_id():
            befriend.add(content, move_id, otoken)
        reward = {
            "pokemon": {
                **_pokemon_fields(content),
                "waza_name_disp": text.lookup_str("move", move_id),
                "waza_count":     SPECIAL_MOVE_COUNT,
            },
            "item":     None,
            "interior": None,
            "present":  None,
        }

    else:
        item_id = content["item_id"]
        reward = {
            "pokemon": None,
            "item": {
                "pokeitem_id":   item_id,
                "pokeitem":      text.lookup_str("item", item_id),
                "poke_item_num": 1,
            },
            "interior": None,
            "present":  None,
        }

        managers.get_chest().add_item(item_id, 1)

    return reward
