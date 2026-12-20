"""Clears the Dream World 20 hour wait for one Game Sync ID, so the player can enter again right away.

    python scripts/reset_cooldown.py JURSKF78KG

Use DW_SAVE_DIR to point at the save directory (default: save_data next to this repo).
Without a Game Sync ID it lists the players that are waiting.
"""
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))  # run as a script, so make the project importable

from game_sync_server.entralinked.utility.db_manager import db  # noqa: E402
from utils import save_data  # noqa: E402


def waiting_players() -> list[tuple[str, int]]:
    rows = db._conn.execute("SELECT gscd FROM player_saves").fetchall()
    result = [(row["gscd"], save_data.get_nextstart_remaintime(row["gscd"])) for row in rows]
    return [(gscd, remains) for gscd, remains in result if remains > 0]


def reset(gscd: str) -> None:
    if not db.read(gscd, "player_data"):
        raise SystemExit(f"No save found for {gscd}.")

    def change(data: dict) -> None:
        member = data.setdefault("member", {})
        member["last_started_at"] = None
        member["last_logined_at"] = None
        member["last_started_at_timezone"] = None
        member["nextstart_remaintime"] = 0

    db.update(gscd, "player_data", change)
    print(f"{gscd}: wait cleared, remaining {save_data.get_nextstart_remaintime(gscd)} s")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        reset(sys.argv[1].strip().upper())
    else:
        now = time.strftime("%H:%M:%S")
        for gscd, remains in waiting_players():
            print(f"{gscd}: {remains // 3600} h {remains % 3600 // 60} min left (at {now})")
