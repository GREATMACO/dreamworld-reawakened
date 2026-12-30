"""Game Pals: two games that each have the other's friend code on their Pal Pad.

The account page's bridge stores each game's Pal Pad from its last Game Sync in the pal_pad table, as profile numbers (the low
32 bits of a friend code), which is also the number inside a Game Sync ID. One side alone shows nothing.
"""
from game_sync_server.entralinked.utility.db_manager import db
from game_sync_server.entralinked.utility.gsid_utility import gscd_to_gsid, gsid_to_gscd


def are_game_pals(first: str | None, second: str | None) -> bool:
    """Return whether the two games registered each other."""
    if not first or not second or first == second:
        return False
    mine, theirs = db.read_pal_pad(first), db.read_pal_pad(second)
    return bool(mine and theirs) and gscd_to_gsid(second) in mine and gscd_to_gsid(first) in theirs


def game_pals(gscd: str) -> list[str]:
    """Return the Game Sync ID of every Game Pal of the game `gscd` that has a save here."""
    others = (gsid_to_gscd(number) for number in db.read_pal_pad(gscd))
    return [other for other in others if are_game_pals(gscd, other) and db.gscd_exists(other)]
