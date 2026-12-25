"""gotoAndStop() to the frame already shown is skipped (utils/patching/frame_guard.py)."""
import zlib
from pathlib import Path

import pytest

from config import ROOT_DIR
from utils import assets
from utils.patching.frame_guard import (
    _JUMPS,
    _guard_abc,
    _guard_body,
    _instructions,
    _read_s24,
    _s24,
    drop_bitmap_caches,
    guard_gotos,
)
from utils.patching.return_home import _Abc, _end_of_u30, rewrite_abc

NAMES = {"MovieClip": 1, "currentFrame": 2, "stop": 3}
GOTO = b"\x4f\x09\x01"  # callpropvoid gotoAndStop(1 argument)
SAMPLES = sorted((ROOT_DIR / "patches").glob("*.patched.swf"))


def run(code: bytes, clip: dict | None, frame: object) -> list[object]:
    """A tiny AVM2: run `code` with the clip and the frame on the stack and return what happened to the clip."""
    stack: list = [clip, frame]
    local: dict[int, object] = {}
    done: list[object] = []
    pos, spans = 0, dict(_instructions(code))
    while pos < len(code):
        op, arg, pos_next = code[pos], code[pos + 1] if pos + 1 < len(code) else 0, spans[pos]
        if op == 0x63:
            local[arg] = stack.pop()
        elif op == 0x62:
            stack.append(local[arg])
        elif op == 0x60:
            stack.append("MovieClip")
        elif op == 0xB3:
            stack.pop()
            stack.append(stack.pop() is not None)
        elif op == 0x66:
            stack.append(stack.pop()["currentFrame"])
        elif op == 0x12:
            pos_next += 0 if stack.pop() else _read_s24(code, pos + 1)
        elif op == 0x14:
            pos_next += _read_s24(code, pos + 1) if stack.pop() != stack.pop() else 0
        elif op == 0x10:
            pos_next += _read_s24(code, pos + 1)
        elif op == 0x4F and arg == NAMES["stop"]:
            stack.pop()
            done.append("stop")
        elif op == 0x4F:
            done.append(("goto", stack.pop()))
            stack.pop()
        else:
            raise AssertionError(hex(op))
        pos = pos_next
    assert not stack
    return done


def test_only_a_different_frame_is_gone_to() -> None:
    code, _ = _guard_body(GOTO, {9}, 1, NAMES)
    assert run(code, {"currentFrame": 5}, 5) == ["stop"]
    assert run(code, {"currentFrame": 5}, 6) == [("goto", 6)]
    assert run(code, {"currentFrame": 5}, "label") == [("goto", "label")]
    assert run(code, None, 5) == [("goto", 5)]  # not a clip: the original call decides


def test_jumps_and_switches_still_reach_their_instructions() -> None:
    # iffalse over the call; a switch (its offsets count from itself) to both nops; a jump back to the start
    body = b"\x12" + _s24(3) + GOTO
    switch_at = len(body)
    body += b"\x1b" + _s24(11) + b"\x01" + _s24(11) + _s24(12) + b"\x02\x02"
    body += b"\x10" + _s24(-(len(body) + 4))
    code, moved = _guard_body(body, {9}, 1, NAMES)
    starts = [start for start, _ in _instructions(code)]
    switch = moved[switch_at]
    assert code[switch] == 0x1B
    assert 4 + _read_s24(code, 1) == switch
    assert [code[switch + _read_s24(code, switch + p)] for p in (1, 5, 8)] == [2, 2, 2]
    assert starts[-1] + 4 + _read_s24(code, starts[-1] + 1) == 0


def stray_jumps(data: bytes) -> int:
    """Count the jumps that don't land on an instruction (a few SWFs come with some)."""
    abc, stray = _Abc(data), 0
    for _, _, length_start, end in abc.bodies.values():
        code = data[_end_of_u30(data, length_start):end]
        spans = _instructions(code)
        starts = {start for start, _ in spans} | {len(code)}
        stray += sum(stop + _read_s24(code, start + 1) not in starts for start, stop in spans if code[start] in _JUMPS)
    return stray


@pytest.mark.parametrize("path", SAMPLES, ids=lambda path: path.name)
def test_real_swfs_stay_readable(path: Path) -> None:
    checked = []

    def check(data: bytes) -> None:
        guarded = _guard_abc(data)
        assert stray_jumps(guarded) == stray_jumps(data)
        checked.append(len(guarded) - len(data))

    with pytest.raises(ValueError, match="found 0"):  # check() patches nothing
        rewrite_abc(path.read_bytes(), check)
    assert checked


def test_mini_games_are_served_patched_and_others_are_not(tmp_path: Path) -> None:
    swf = (ROOT_DIR / "patches" / "pdw_island.patched.swf").read_bytes()
    game = tmp_path / "src/swf/pdw/assets/game/game4.en.swf"
    other = tmp_path / "src/swf/pdw/assets/other.swf"
    for path in (game, other):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(swf)
    assert assets.read_and_patch(other) == swf
    assert assets.read_and_patch(game) == guard_gotos(swf) != swf


def test_an_unreadable_mini_game_is_served_as_it_is(tmp_path: Path) -> None:
    game = tmp_path / "src/swf/pdw/assets/game/broken.swf"
    game.parent.mkdir(parents=True)
    game.write_bytes(b"not a swf")
    assert assets.read_and_patch(game) == b"not a swf"


def test_the_island_stops_a_closed_game() -> None:
    body = zlib.decompress((ROOT_DIR / "patches" / "pdw_island.patched.swf").read_bytes()[8:])
    assert b"discardTree" in body
    assert b"stopImmediatePropagation" not in body  # in Ruffle it would silence every mini game opened later


GEM_GAME = ROOT_DIR / "dreamworld_assets" / "shared.pokemon-gl.com" / "src/swf/pdw/assets/game/game8.swf"


@pytest.mark.skipif(not GEM_GAME.exists(), reason="the assets are a submodule")
def test_the_gem_game_draws_no_bitmap_caches() -> None:
    """Ruffle drew every gem of the map into a picture of its own on every frame."""
    swf = GEM_GAME.read_bytes()
    before, after = (zlib.decompress(data[8:]) for data in (swf, drop_bitmap_caches(swf)))
    changed = [(old, new) for old, new in zip(before, after, strict=True) if old != new]
    assert changed == [(0x26, 0x27)] * 16  # pushtrue became pushfalse, nothing else moved
    served = assets.read_and_patch(GEM_GAME)
    assert drop_bitmap_caches(served) == served


def test_other_swfs_stay_as_they_are() -> None:
    plain = [swf for swf in (path.read_bytes() for path in SAMPLES) if b"cacheAsBitmap" not in zlib.decompress(swf[8:])]
    assert plain and all(drop_bitmap_caches(swf) == swf for swf in plain)
