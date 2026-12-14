"""Befriended Pokémon of the current dream, and the wish made at the Tree of Dreams.

Stored in player_data["befriended"] as a BefriendRecord. A record of an earlier dream
counts as empty, so nothing has to be cleared at wake up.
"""
from collections.abc import Callable
from typing import cast

from game_sync_server.entralinked.utility.db_manager import db
from utils import managers, save_data
from utils.models import BefriendCandidate, BefriendRecord, PlayerData

MAX_CANDIDATES = 30  # oldest ones are dropped
_GENDERLESS_SEX_ID = 9  # sex_id in dream_islands.json
_GENDERLESS_WIRE = 2  # gender byte of an Entree Forest encounter


def _record(player_data: PlayerData) -> BefriendRecord:
    """Return the record of the current dream, starting an empty one if needed."""
    dream = player_data.get("member", {}).get("sleep_pokemon_count") or 0
    record = player_data.get("befriended")
    if not record or record["dream"] != dream:
        record = player_data["befriended"] = {"dream": dream, "wished": False, "candidates": []}
    return record


def _update_player_data(gscd: str, change: Callable[[PlayerData], None]) -> None:
    db.update(gscd, "player_data", cast(Callable[[dict], None], change))


def dream_id() -> int:
    """Return a number that changes with every tuck-in."""
    return save_data.read_member().get("sleep_pokemon_count") or 0


def candidates() -> list[BefriendCandidate]:
    """Return the Pokémon the logged-in player can wish for ([] once the wish is made)."""
    if not save_data.is_dreaming():
        return []
    record = _record(save_data.read_player_data())
    return [] if record["wished"] else record["candidates"]


def add(content: dict, move_id: int | None, otoken: str) -> None:
    """Store a Pokémon befriended on the island. One island object (`otoken`) counts once."""
    gscd = save_data.get_current_gscd()
    if not gscd or not save_data.is_dreaming(gscd):
        return
    [new_id] = db.next_id("get_pokemon_id")

    def change(player_data: PlayerData) -> None:
        record = _record(player_data)
        if record["wished"] or any(c["otoken"] == otoken for c in record["candidates"]):
            return
        candidate: BefriendCandidate = {
            "get_pokemon_id": new_id,
            "pokemon_no":     content["pokemon_no"],
            "form_no":        content["form_no"],
            "sex_id":         content["sex_id"],
            "action_type":    content["action_type"],
            "move_id":        move_id,
            "otoken":         otoken,
            "updated_at":     save_data.now_jst_str(),
        }
        record["candidates"] = [*record["candidates"], candidate][-MAX_CANDIDATES:]

    _update_player_data(gscd, change)


def wish(get_pokemon_id: int, berry_id: int) -> bool:
    """Send one of the player's candidates to the Entree Forest for one Berry.

    Return False, changing nothing, if the candidate isn't the player's, the wish of this
    dream is already made, or the Berry isn't in the chest.
    """
    gscd = save_data.get_current_gscd()
    if not gscd or not save_data.is_dreaming(gscd):
        return False
    chosen: BefriendCandidate | None = None

    def claim(player_data: PlayerData) -> None:
        nonlocal chosen
        record = _record(player_data)
        if not record["wished"]:
            chosen = next((c for c in record["candidates"] if c["get_pokemon_id"] == get_pokemon_id), None)
            record["wished"] = chosen is not None

    def release(player_data: PlayerData) -> None:
        _record(player_data)["wished"] = False

    _update_player_data(gscd, claim)  # claimed first, so parallel requests can't wish twice
    if chosen is None:
        return False
    try:
        managers.get_chest(gscd).remove_item(berry_id, 1)
    except ValueError:
        _update_player_data(gscd, release)
        return False

    # the keys of game_sync_server's DreamEncounter
    encounter = {
        "species":   chosen["pokemon_no"],
        "move":      chosen["move_id"] or 0,
        "form":      chosen["form_no"],
        "gender":    _GENDERLESS_WIRE if chosen["sex_id"] == _GENDERLESS_SEX_ID else chosen["sex_id"],
        "animation": chosen["action_type"],
    }

    def set_encounter(game_sync: dict) -> None:
        game_sync["encounters"] = [encounter]  # replaces what an earlier dream may have left behind

    db.update(gscd, "game_sync", set_encounter)
    return True
