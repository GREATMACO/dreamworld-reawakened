"""A closed mini game leaves no music playing (utils/patching/minigame_music.py)."""
import zlib

from config import ROOT_DIR
from utils.patching.minigame_music import stop_minigame_music
from utils.patching.return_home import _Abc, _end_of_u30, _Reader, rewrite_abc

ISLAND = ROOT_DIR / "patches" / "pdw_island.patched.swf"


def handler_calls(swf: bytes) -> list[str]:
    """Return the names called by the start of the island's close-mini-game handler."""
    found: list[str] = []

    def read(data: bytes) -> bytes | None:
        abc = _Abc(data)
        key = ("main", "gamemanagerCloseGameWindowHandler")
        if key not in abc.methods:
            return None
        _, _, length_start, end = abc.bodies[abc.methods[key][1]]
        code = data[_end_of_u30(data, length_start):end]
        r = _Reader(code, code.index(b"\xd0\x30") + 2)
        while len(found) < 4:
            opcode = r.u8()
            if opcode == 0x4F:  # callpropvoid
                found.append(abc.name(r.u30()))
                r.u30()
            elif opcode != 0xD0:  # getlex, getproperty, pushstring take one operand
                r.u30()
        return data

    rewrite_abc(swf, read)
    return found


def test_all_sound_stops_and_the_island_and_site_music_start_again() -> None:
    assert handler_calls(ISLAND.read_bytes()) == ["stopAll", "restartBGM", "playTrack", "changeTrack"]


def test_patching_twice_changes_nothing() -> None:
    swf = ISLAND.read_bytes()
    assert zlib.decompress(stop_minigame_music(swf)[8:]) == zlib.decompress(swf[8:])


def test_a_saved_game_result_tells_the_page() -> None:
    body = zlib.decompress(ISLAND.read_bytes()[8:])
    assert b"dsdGameSaved" in body and b"dsdGameClosed" not in body
