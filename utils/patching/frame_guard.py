"""Skip gotoAndStop() calls that go to the frame a clip already shows (every mini game SWF).

Ruffle runs the frame phases of every object in the player, on stage or not, on each gotoAndStop(), even one to the
current frame. The mini games set every digit of their counters that way on every frame, so Wailord and its results
screen spent about 80% of their time there. Each frame then takes longer than 1/30 s and the game itself runs slow.

On the bytecode, for every SWF and language alike, `clip.gotoAndStop(frame)` becomes

    if (clip is MovieClip && clip.currentFrame == frame) clip.stop(); else clip.gotoAndStop(frame);

Wailord also never ends its frame loop. Flash stopped it with unloadAndStop(), Ruffle doesn't, and the closed game went on
working behind the island, more with each round played. So game.removed_all, which runs when it leaves the stage, gets

    removeEventListener("enterFrame", this.loop);
"""
import struct
import zlib
from collections.abc import Callable
from itertools import pairwise

from utils.patching.return_home import _Abc, _end_of_u30, _grown_pool, _Pools, _Reader, _u30

_DO_ABC_TAGS = {72, 82}
_CALL_PROPERTY, _CALL_PROP_VOID = 0x46, 0x4F
_LOOKUP_SWITCH = 0x1B
_PUSH_TRUE, _PUSH_FALSE = 0x26, 0x27
_SET_PROPERTY = {0x61, 0x68}  # setproperty, initproperty
_ENTRY = b"\xd0\x30"  # getlocal_0, pushscope
_JUMPS = {0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A}

# opcode -> number of u30 operands; opcodes not listed here have none
_OPERANDS = {
    **dict.fromkeys((
        0x04, 0x05, 0x06, 0x08, 0x25, 0x2C, 0x2D, 0x2E, 0x2F, 0x31, 0x40, 0x41, 0x42, 0x49, 0x53, 0x55, 0x56, 0x58,
        0x59, 0x5A, 0x5D, 0x5E, 0x5F, 0x60, 0x61, 0x62, 0x63, 0x65, 0x66, 0x67, 0x68, 0x6A, 0x6C, 0x6D, 0x6E, 0x6F, 0x80, 0x86,
        0x92, 0x94, 0xB2, 0xC2, 0xC3, 0xF0, 0xF1, 0xF2), 1),
    **dict.fromkeys((0x32, 0x43, 0x44, 0x45, 0x46, 0x4A, 0x4B, 0x4C, 0x4E, 0x4F), 2),
}
_KNOWN_BARE = {
    0x01, 0x02, 0x03, 0x07, 0x09, 0x1C, 0x1D, 0x1E, 0x1F, 0x20, 0x21, 0x23, 0x26, 0x27, 0x28, 0x29, 0x2A, 0x2B, 0x30,
    0x35, 0x36, 0x37, 0x38, 0x39, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x47, 0x48, 0x50, 0x51, 0x52, 0x57, 0x64, 0x70, 0x71,
    0x72, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x81, 0x82, 0x83, 0x84, 0x85, 0x87, 0x88, 0x89, 0x90, 0x91, 0x93, 0x95,
    0x96, 0x97, *range(0xA0, 0xB2), 0xB3, 0xB4, 0xC0, 0xC1, *range(0xC4, 0xC8), *range(0xD0, 0xD8), 0xF3,
}


def _op(opcode: int, *operands: int) -> bytes:
    return bytes([opcode]) + b"".join(map(_u30, operands))


def _s24(value: int) -> bytes:
    return value.to_bytes(3, "little", signed=True)


def _read_s24(code: bytes, pos: int) -> int:
    return int.from_bytes(code[pos:pos + 3], "little", signed=True)


def _instructions(code: bytes) -> list[tuple[int, int]]:
    """Return the (start, end) of each instruction. Raise ValueError at one this module doesn't know."""
    spans = []
    r = _Reader(code)
    while r.pos < len(code):
        start = r.pos
        opcode = r.u8()
        if opcode in _JUMPS:
            r.take(3)
        elif opcode == _LOOKUP_SWITCH:
            r.take(3)
            r.take(3 * (r.u30() + 1))
        elif opcode == 0x24:  # pushbyte
            r.take(1)
        elif opcode == 0xEF:  # debug
            r.take(1)
            r.u30()
            r.take(1)
            r.u30()
        elif opcode in _OPERANDS:
            r.skip(_OPERANDS[opcode])
        elif opcode not in _KNOWN_BARE:
            raise ValueError(f"unknown opcode {opcode:#x}")
        spans.append((start, r.pos))
    return spans


def _guarded(call: bytes, returns: bool, local: int, names: dict[str, int]) -> bytes:
    """Return the guarded form of a gotoAndStop call, which finds the clip and the frame on the stack."""
    clip, frame = _op(0x62, local), _op(0x62, local + 1)
    original = clip + frame + call
    same = clip + _op(_CALL_PROP_VOID, names["stop"], 0) + (_op(0x21) if returns else b"")  # pushundefined
    same += _op(0x10) + _s24(len(original))  # jump over the original call
    compare = clip + _op(0x66, names["currentFrame"]) + frame + _op(0x14) + _s24(len(same))  # ifne
    is_clip = clip + _op(0x60, names["MovieClip"]) + _op(0xB3) + _op(0x12) + _s24(len(compare) + len(same))  # iffalse
    return _op(0x63, local + 1) + _op(0x63, local) + is_clip + compare + same + original


def _guard_body(code: bytes, gotos: set[int], local: int, names: dict[str, int]) -> tuple[bytes, dict[int, int]] | None:
    """Return the method's code with its calls guarded and old -> new offsets, or None if it has none."""
    pieces: list[tuple[int, int, bytes]] = []
    found = False
    for start, end in _instructions(code):
        piece = code[start:end]
        if piece[0] in (_CALL_PROPERTY, _CALL_PROP_VOID):
            r = _Reader(piece, 1)
            if r.u30() in gotos and r.u30() == 1:
                piece = _guarded(piece, piece[0] == _CALL_PROPERTY, local, names)
                found = True
        pieces.append((start, end, piece))
    if not found:
        return None

    moved, size = {}, 0
    for start, _end, piece in pieces:
        moved[start] = size
        size += len(piece)
    moved[len(code)] = size

    out = bytearray()
    for start, end, piece in pieces:
        if code[start] in _JUMPS:
            target = moved[end + _read_s24(code, start + 1)]
            piece = piece[:1] + _s24(target - (len(out) + 4))
        elif code[start] == _LOOKUP_SWITCH:  # its offsets count from the instruction itself
            count_end = _end_of_u30(code, start + 4)
            offsets = [_read_s24(code, pos) for pos in (start + 1, *range(count_end, end, 3))]
            default, *cases = [_s24(moved[start + offset] - len(out)) for offset in offsets]
            piece = piece[:1] + default + code[start + 4:count_end] + b"".join(cases)
        out += piece
    return bytes(out), moved


def _end_of_loop(abc: _Abc, pools: _Pools) -> tuple[int, bytes] | None:
    """Return Wailord's removed_all method and the code to put in front of it, or None in another SWF."""
    if ("game", "removed_all") not in abc.methods or ("game", "loop") not in abc.methods:
        return None
    return abc.methods["game", "removed_all"][1], (
        _op(0xD0) + _op(0x2C, pools.string("enterFrame")) + _op(0xD0) + _op(0x66, abc.methods["game", "loop"][0])
        + _op(_CALL_PROP_VOID, pools.qname("", "removeEventListener"), 2))


def _guard_abc(data: bytes) -> bytes:
    abc = _Abc(data)
    gotos = {i for i in range(1, len(abc.multinames)) if _local_name(abc, i) == "gotoAndStop"}
    if not gotos:
        return data
    pools = _Pools(abc)
    names = {"MovieClip": pools.qname("flash.display", "MovieClip"),
             "currentFrame": pools.qname("", "currentFrame"), "stop": pools.qname("", "stop")}

    edits = []
    end_of_loop = _end_of_loop(abc, pools)
    for method, (stack_start, stack_end, length_start, code_end) in abc.bodies.items():
        if end_of_loop and method == end_of_loop[0]:
            code = data[_end_of_u30(data, length_start):code_end]
            entry = code.find(_ENTRY) + len(_ENTRY)  # debug opcodes precede it
            if entry < len(_ENTRY) or data[code_end] != 0:  # exception offsets would need moving
                raise ValueError("game.removed_all doesn't look as expected")
            code = code[:entry] + end_of_loop[1] + code[entry:]
            edits += [(stack_start, stack_end, _u30(max(_Reader(data, stack_start).u30(), 3))),
                      (length_start, code_end, _u30(len(code)) + code)]
            continue
        code = data[_end_of_u30(data, length_start):code_end]
        local_count = _Reader(data, stack_end).u30()
        result = _guard_body(code, gotos, local_count, names)
        if result is None:
            continue
        new_code, moved = result
        r = _Reader(data, code_end)
        exceptions = [r.u30()]
        for _ in range(exceptions[0]):
            exceptions += [moved[r.u30()], moved[r.u30()], moved[r.u30()], r.u30(), r.u30()]
        edits += [
            (stack_start, stack_end, _u30(_Reader(data, stack_start).u30() + 1)),
            (stack_end, _end_of_u30(data, stack_end), _u30(local_count + 2)),
            (length_start, r.pos, _u30(len(new_code)) + new_code + b"".join(map(_u30, exceptions))),
        ]
    if not edits:
        return data

    strings = pools.strings[len(abc.strings):]
    namespaces = pools.namespaces[len(abc.namespaces):]
    multinames = pools.multinames[len(abc.multinames):]
    edits += [
        (*abc.multiname_pool, _grown_pool(data, abc.multiname_pool, len(pools.multinames),
                                          [bytes([k]) + b"".join(map(_u30, p)) for k, p in multinames])),
        (*abc.namespace_pool, _grown_pool(data, abc.namespace_pool, len(pools.namespaces),
                                          [bytes([k]) + _u30(s) for k, s in namespaces])),
        (*abc.string_pool, _grown_pool(data, abc.string_pool, len(pools.strings),
                                       [_u30(len(s.encode())) + s.encode() for s in strings])),
    ]
    # joined front to back: bytearray edits from the back would copy the whole block each time
    out, pos = [], 0
    for start, end, new in sorted(edits):
        out += [data[pos:start], new]
        pos = end
    return b"".join([*out, data[pos:]])


def _local_name(abc: _Abc, multiname: int) -> str:
    kind, parts = abc.multinames[multiname]
    if kind in (0x07, 0x0D):  # QName: namespace, name
        return abc.strings[parts[1]]
    return abc.strings[parts[0]] if kind in (0x09, 0x0E) else ""  # Multiname: name, namespace set


def _uncached_abc(data: bytes) -> bytes:
    """Turn every `object.cacheAsBitmap = true` into `= false`."""
    abc = _Abc(data)
    caches = {i for i in range(1, len(abc.multinames)) if _local_name(abc, i) == "cacheAsBitmap"}
    out = bytearray(data)
    for _stack_start, _stack_end, length_start, code_end in abc.bodies.values() if caches else ():
        code_start = _end_of_u30(data, length_start)
        code = data[code_start:code_end]
        spans = _instructions(code)
        for (value, _), (start, _end) in pairwise(spans):
            if code[value] == _PUSH_TRUE and code[start] in _SET_PROPERTY and _Reader(code, start + 1).u30() in caches:
                out[code_start + value] = _PUSH_FALSE
    return bytes(out)


def drop_bitmap_caches(swf: bytes) -> bytes:
    """Return the SWF without cacheAsBitmap. Raise ValueError if it can't be read.

    It made Flash draw a still object once. Ruffle draws such an object into a picture of its own again whenever anything in
    it changes, also far outside the screen. The gem game does that for each of its twinkling gems, on every frame.
    """
    return _patch_abc(swf, _uncached_abc)


def guard_gotos(swf: bytes) -> bytes:
    """Return the SWF with every gotoAndStop() call guarded. Raise ValueError if it can't be read."""
    return _patch_abc(swf, _guard_abc)


def _patch_abc(swf: bytes, patch: Callable[[bytes], bytes]) -> bytes:
    """Return the SWF with `patch` applied to each of its ABC blocks."""
    signature, version = swf[:3], swf[3:4]
    if signature not in (b"CWS", b"FWS"):
        raise ValueError(f"unsupported SWF signature {signature!r}")
    body = zlib.decompress(swf[8:]) if signature == b"CWS" else swf[8:]

    pos = (5 + 4 * (body[0] >> 3) + 7) // 8 + 4  # frame rect, rate, count
    out = [body[:pos]]
    changed = False
    while pos < len(body):
        header = struct.unpack_from("<H", body, pos)[0]
        code, size, start = header >> 6, header & 0x3F, pos + 2
        if size == 0x3F:
            size, start = struct.unpack_from("<I", body, start)[0], start + 4
        tag = body[pos:start + size]
        if code in _DO_ABC_TAGS:
            payload = body[start:start + size]
            abc_start = payload.index(0, 4) + 1 if code == 82 else 0  # flags, name
            guarded = payload[:abc_start] + patch(payload[abc_start:])
            if guarded != payload:
                changed = True
                tag = struct.pack("<HI", code << 6 | 0x3F, len(guarded)) + guarded
        out.append(tag)
        pos = start + size

    if not changed:
        return swf
    body = b"".join(out)
    packed = zlib.compress(body) if signature == b"CWS" else body
    return signature + version + struct.pack("<I", len(body) + 8) + packed
