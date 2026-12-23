"""Stop a mini game's music when it closes (pdw_island.swf, all mini games).

The island closes every mini game with Loader.unloadAndStop() and relies on it to silence
the game. Ruffle only unloads, so the game's looping music played on under the island's.
The games' own sound channels can't be reached from the island, so
main.gamemanagerCloseGameWindowHandler now stops all sound and starts the other two again:

    SoundMixer.stopAll();
    PDWBridge.restartBGM();            // the site's music, still muted on the island
    _soundlib.playTrack("init");       // the island's music, the same two calls
    _soundlib.changeTrack("start");    // as when the island opens

Ruffle's unloadAndStop() only unloads: the game's classes and listeners stay in memory
(ruffle-rs/ruffle#24864, #24918, #24032), so the island gets slower with every game played.
Reloading the page frees them, but only after the reward is saved. So
main.gameclearCompleteHandler, which runs once the server has answered game_clear (or
right away for a game with nothing to save), gets in front:

    ExternalInterface.call("dsdGameSaved");  // the page no longer counts games, see pgl.js

It does not run when the request fails.
"""
from utils.patching.return_home import _Abc, _Pools, _Reader, _end_of_u30, _grown_pool, _u30, rewrite_abc

_HANDLER = ("main", "gamemanagerCloseGameWindowHandler")
_SAVED_HANDLER = ("main", "gameclearCompleteHandler")
_ENTRY = b"\xd0\x30"  # getlocal_0, pushscope


def _op(opcode: int, *operands: int) -> bytes:
    return bytes([opcode]) + b"".join(map(_u30, operands))


def _patch_abc(data: bytes) -> bytes | None:
    abc = _Abc(data)
    if _HANDLER not in abc.methods:
        return None
    pools = _Pools(abc)
    stack_start, stack_end, length_start, code_end = abc.bodies[abc.methods[_HANDLER][1]]
    start = _end_of_u30(data, length_start)
    code = data[start:code_end]
    entry = code.find(_ENTRY) + len(_ENTRY)  # debug opcodes precede it
    if entry < len(_ENTRY) or data[code_end] != 0:  # exception offsets would need moving
        raise ValueError(f"{'.'.join(_HANDLER)} doesn't look as expected")

    bridges = [i for i, (kind, _) in enumerate(abc.multinames) if kind == 0x07 and abc.name(i) == "PDWBridge"]
    if len(bridges) != 1:
        raise ValueError(f"expected one PDWBridge name, found {len(bridges)}")
    mixer = pools.qname("flash.media", "SoundMixer")
    soundlib = _op(0xD0) + _op(0x66, abc.traits["main", "_soundlib"])
    added = (_op(0x60, mixer) + _op(0x4F, pools.qname("", "stopAll"), 0)
             + _op(0x60, bridges[0]) + _op(0x4F, pools.qname("", "restartBGM"), 0)
             + soundlib + _op(0x2C, pools.string("init")) + _op(0x4F, pools.qname("", "playTrack"), 1)
             + soundlib + _op(0x2C, pools.string("start")) + _op(0x4F, pools.qname("", "changeTrack"), 1))
    if code[entry:].startswith(added):
        return data  # already patched
    code = code[:entry] + added + code[entry:]

    strings = pools.strings[len(abc.strings):]
    namespaces = pools.namespaces[len(abc.namespaces):]
    multinames = pools.multinames[len(abc.multinames):]
    edits = [
        (length_start, code_end, _u30(len(code)) + code),
        (stack_start, stack_end, _u30(max(_Reader(data, stack_start).u30(), 2))),
        (*abc.multiname_pool, _grown_pool(data, abc.multiname_pool, len(pools.multinames),
                                          [bytes([k]) + b"".join(map(_u30, p)) for k, p in multinames])),
        (*abc.namespace_pool, _grown_pool(data, abc.namespace_pool, len(pools.namespaces),
                                          [bytes([k]) + _u30(s) for k, s in namespaces])),
        (*abc.string_pool, _grown_pool(data, abc.string_pool, len(pools.strings),
                                       [_u30(len(s.encode())) + s.encode() for s in strings])),
    ]
    out = bytearray(data)
    for begin, end, new in sorted(edits, reverse=True):
        out[begin:end] = new
    return bytes(out)


def _patch_saved_abc(data: bytes) -> bytes | None:
    abc = _Abc(data)
    if _SAVED_HANDLER not in abc.methods:
        return None
    pools = _Pools(abc)
    stack_start, stack_end, length_start, code_end = abc.bodies[abc.methods[_SAVED_HANDLER][1]]
    code = data[_end_of_u30(data, length_start):code_end]
    entry = code.find(_ENTRY) + len(_ENTRY)
    if entry < len(_ENTRY) or data[code_end] != 0:
        raise ValueError(f"{'.'.join(_SAVED_HANDLER)} doesn't look as expected")

    hook = (_op(0x60, pools.qname("flash.external", "ExternalInterface")) + _op(0x2C, pools.string("dsdGameSaved"))
            + _op(0x4F, pools.qname("", "call"), 1))
    if code[entry:].startswith(hook):
        return data  # already patched
    code = code[:entry] + hook + code[entry:]

    strings = pools.strings[len(abc.strings):]
    namespaces = pools.namespaces[len(abc.namespaces):]
    multinames = pools.multinames[len(abc.multinames):]
    edits = [
        (length_start, code_end, _u30(len(code)) + code),
        (stack_start, stack_end, _u30(max(_Reader(data, stack_start).u30(), 2))),
        (*abc.multiname_pool, _grown_pool(data, abc.multiname_pool, len(pools.multinames),
                                          [bytes([k]) + b"".join(map(_u30, p)) for k, p in multinames])),
        (*abc.namespace_pool, _grown_pool(data, abc.namespace_pool, len(pools.namespaces),
                                          [bytes([k]) + _u30(s) for k, s in namespaces])),
        (*abc.string_pool, _grown_pool(data, abc.string_pool, len(pools.strings),
                                       [_u30(len(s.encode())) + s.encode() for s in strings])),
    ]
    out = bytearray(data)
    for begin, end, new in sorted(edits, reverse=True):
        out[begin:end] = new
    return bytes(out)


def stop_minigame_music(swf: bytes) -> bytes:
    """Return the island SWF that silences a mini game when it closes and reports its saved result."""
    return rewrite_abc(rewrite_abc(swf, _patch_abc), _patch_saved_abc)
