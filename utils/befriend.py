"""Befriended Pokémon: the Tree of Dreams candidates and the Friend Board.

A Pokémon befriended on the island is a candidate of the current dream
(player_data["befriended"]). Wishing for it at the Tree of Dreams, for one Berry, moves it to
the Friend Board at home (player_data["friend_board"]), which is kept across dreams. The
selected Pokémon of the board are queued in game_sync.encounters for the next wake up.

Both are tagged with member.sleep_pokemon_count, which changes with every tuck-in, so
nothing has to be done at wake up: candidates of an earlier dream are gone, and a board entry
selected in an earlier dream counts as sent.
"""
from collections.abc import Callable
from typing import cast

from game_sync_server.entralinked.utility.db_manager import db
from utils import managers, save_data
from utils.models import BefriendCandidate, BefriendRecord, BoardEntry, PlayerData

MAX_CANDIDATES = 30  # oldest ones are dropped
MAX_WAITING = 50  # board Pokémon not sent yet, as the game's tutorial says
MAX_SELECTED = 10  # the Entree Forest takes 10 per wake up
MAX_SENT = 100  # history of sent ones, oldest are dropped
_GENDERLESS_SEX_ID = 9  # sex_id in dream_islands.json
_GENDERLESS_WIRE = 2  # gender byte of an Entree Forest encounter
WISH_POINTS = 50


def _dream(player_data: PlayerData) -> int:
    return player_data.get("member", {}).get("sleep_pokemon_count") or 0


def _record(player_data: PlayerData) -> BefriendRecord:
    """Return the candidates of the current dream, starting an empty record if needed."""
    dream = _dream(player_data)
    record = player_data.get("befriended")
    if not record or record["dream"] != dream:
        record = player_data["befriended"] = {"dream": dream, "candidates": []}
    return record


def _is_sent(entry: BoardEntry, dream: int) -> bool:
    return entry["selected_dream"] is not None and entry["selected_dream"] < dream


def _waiting(player_data: PlayerData) -> list[BoardEntry]:
    """The board entries that haven't been sent to the game."""
    dream = _dream(player_data)
    return [e for e in player_data.get("friend_board", []) if not _is_sent(e, dream)]


def _update(gscd: str, change: Callable[[PlayerData], None]) -> PlayerData:
    return cast(PlayerData, db.update(gscd, "player_data", cast(Callable[[dict], None], change)))


def _queue_selected(gscd: str, player_data: PlayerData) -> None:
    """Write this dream's selected board Pokémon to game_sync.encounters."""
    dream = _dream(player_data)
    # the keys of game_sync_server's DreamEncounter
    encounters = [{
        "species":   entry["pokemon_no"],
        "move":      entry["move_id"] or 0,
        "form":      entry["form_no"],
        "gender":    _GENDERLESS_WIRE if entry["sex_id"] == _GENDERLESS_SEX_ID else entry["sex_id"],
        "animation": entry["action_type"],
    } for entry in player_data.get("friend_board", []) if entry["selected_dream"] == dream][:MAX_SELECTED]

    def change(game_sync: dict) -> None:
        game_sync["encounters"] = encounters  # replaces what an earlier dream may have left behind

    db.update(gscd, "game_sync", change)


def _migrate_wish(gscd: str) -> None:
    """Put the wish of the first version (queued, but on no board) onto the board."""
    if not save_data.read_player_data(gscd).get("befriended", {}).get("wished"):
        return
    queued = [(e["species"], e["move"], e["form"])
              for e in (db.read(gscd, "game_sync") or {}).get("encounters", [])]

    def change(player_data: PlayerData) -> None:
        record = player_data["befriended"]
        if not record.pop("wished", False):
            return
        for candidate in list(record["candidates"]):
            if (candidate["pokemon_no"], candidate["move_id"] or 0, candidate["form_no"]) in queued:
                record["candidates"].remove(candidate)
                player_data.setdefault("friend_board", []).append({**candidate, "selected_dream": record["dream"]})

    _update(gscd, change)


def dream_id() -> int:
    """Return a number that changes with every tuck-in."""
    return save_data.read_member().get("sleep_pokemon_count") or 0


def candidates() -> list[BefriendCandidate]:
    """Return the Pokémon the logged-in player can wish for."""
    gscd = save_data.get_current_gscd()
    if not gscd or not save_data.is_dreaming(gscd):
        return []
    _migrate_wish(gscd)
    return _record(save_data.read_player_data(gscd))["candidates"]


def add(content: dict, move_id: int | None, otoken: str) -> None:
    """Store a Pokémon befriended on the island. One island object (`otoken`) counts once."""
    gscd = save_data.get_current_gscd()
    if not gscd or not save_data.is_dreaming(gscd):
        return
    _migrate_wish(gscd)
    [new_id] = db.next_id("get_pokemon_id")

    def change(player_data: PlayerData) -> None:
        record = _record(player_data)
        if any(c["otoken"] == otoken for c in [*record["candidates"], *player_data.get("friend_board", [])]):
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

    _update(gscd, change)


def wish(get_pokemon_id: int, berry_id: int) -> bool:
    """Move one of the player's candidates to the Friend Board for one Berry.

    It is selected for the next wake up unless MAX_SELECTED already are. Return False,
    changing nothing, if the candidate isn't the player's, the board is full, or the Berry
    isn't in the chest.
    """
    gscd = save_data.get_current_gscd()
    if not gscd or not save_data.is_dreaming(gscd):
        return False
    _migrate_wish(gscd)
    chosen: BefriendCandidate | None = None

    def claim(player_data: PlayerData) -> None:
        nonlocal chosen
        record = _record(player_data)
        if len(_waiting(player_data)) >= MAX_WAITING:
            return
        chosen = next((c for c in record["candidates"] if c["get_pokemon_id"] == get_pokemon_id), None)
        if chosen:
            record["candidates"].remove(chosen)
            player_data.setdefault("friend_board", []).append({**chosen, "selected_dream": None})

    def release(player_data: PlayerData) -> None:
        player_data["friend_board"] = [e for e in player_data["friend_board"]
                                       if e["get_pokemon_id"] != get_pokemon_id]
        _record(player_data)["candidates"].append(cast(BefriendCandidate, chosen))

    def select_new(player_data: PlayerData) -> None:
        dream = _dream(player_data)
        board = player_data["friend_board"]
        if sum(e["selected_dream"] == dream for e in board) < MAX_SELECTED:
            for entry in board:
                if entry["get_pokemon_id"] == get_pokemon_id:
                    entry["selected_dream"] = dream
        sent = [e["get_pokemon_id"] for e in board if _is_sent(e, dream)]
        dropped = set(sent[:-MAX_SENT])
        player_data["friend_board"] = [e for e in board if e["get_pokemon_id"] not in dropped]

    _update(gscd, claim)  # claimed first, so parallel requests can't use one candidate twice
    if chosen is None:
        return False
    try:
        managers.get_chest(gscd).remove_item(berry_id, 1)
    except ValueError:
        _update(gscd, release)
        return False
    _queue_selected(gscd, _update(gscd, select_new))
    _award_wish_points(gscd)
    return True


def _award_wish_points(gscd: str) -> None:
    """Sending a Pokémon to the Entree Forest gives points, once per dream."""
    first = False

    def mark(player_data: PlayerData) -> None:
        nonlocal first
        first = player_data.get("wish_points_dream") != _dream(player_data)
        player_data["wish_points_dream"] = _dream(player_data)

    _update(gscd, mark)
    if first:
        save_data.award_points(WISH_POINTS, gscd)


def is_board_full() -> bool:
    """Whether the Friend Board has no room for another Pokémon."""
    return len(_waiting(save_data.read_player_data())) >= MAX_WAITING


def receive(content: dict, otoken: str) -> None:
    """Put a Pokémon from a promotion on the Friend Board. It goes to the game with the next wake up if there is room."""
    gscd = save_data.require_gscd()
    [new_id] = db.next_id("get_pokemon_id")
    entry: BoardEntry = {
        "get_pokemon_id": new_id,
        "pokemon_no":     content["pokemon_no"],
        "form_no":        content["form_no"],
        "sex_id":         content["sex_id"],
        "action_type":    content["action_type"],
        "move_id":        content["move_id"],
        "otoken":         otoken,
        "updated_at":     save_data.now_jst_str(),
        "selected_dream": None,
    }
    _update(gscd, lambda player_data: player_data.setdefault("friend_board", []).append(entry))
    send_waiting()


def send_waiting() -> None:
    """While a Pokémon dreams, choose what waits on the board for the next wake up, unless the player has to choose."""
    gscd = save_data.get_current_gscd()
    if gscd and save_data.is_dreaming(gscd):
        _select_all_if_they_fit(gscd)


def _select_all_if_they_fit(gscd: str) -> None:
    """Select every waiting Pokémon when all fit.

    With MAX_SELECTED or fewer on the board, pdw_board.swf offers no choice: all are taken.
    """
    player_data = save_data.read_player_data(gscd)
    dream, waiting = _dream(player_data), _waiting(player_data)
    if len(waiting) > MAX_SELECTED or all(e["selected_dream"] == dream for e in waiting):
        return

    def change(data: PlayerData) -> None:
        for entry in _waiting(data):
            entry["selected_dream"] = _dream(data)

    _queue_selected(gscd, _update(gscd, change))


def board(sent: bool) -> list[tuple[BoardEntry, bool]]:
    """Return the Friend Board as (entry, selected) pairs: waiting ones, or sent ones newest first."""
    gscd = save_data.get_current_gscd()
    if not gscd:
        return []
    _migrate_wish(gscd)
    if save_data.is_dreaming(gscd):
        _select_all_if_they_fit(gscd)
    player_data = save_data.read_player_data(gscd)
    dream = _dream(player_data)
    if sent:
        entries = [e for e in player_data.get("friend_board", []) if _is_sent(e, dream)][::-1]
    else:
        entries = _waiting(player_data)
    return [(e, e["selected_dream"] == dream) for e in entries]


def select(get_pokemon_ids: list[int]) -> bool:
    """Make these waiting board Pokémon the ones sent at the next wake up.

    Return False, changing nothing, if there are too many or one isn't waiting on the
    player's board.
    """
    gscd = save_data.get_current_gscd()
    wanted = set(get_pokemon_ids)
    if not gscd or not save_data.is_dreaming(gscd) or len(wanted) > MAX_SELECTED:
        return False
    _migrate_wish(gscd)
    accepted = False

    def change(player_data: PlayerData) -> None:
        nonlocal accepted
        waiting = _waiting(player_data)
        accepted = wanted <= {e["get_pokemon_id"] for e in waiting}
        if accepted:
            for entry in waiting:
                entry["selected_dream"] = _dream(player_data) if entry["get_pokemon_id"] in wanted else None

    player_data = _update(gscd, change)
    if accepted:
        _queue_selected(gscd, player_data)
    return accepted
