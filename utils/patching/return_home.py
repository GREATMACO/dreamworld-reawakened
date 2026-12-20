"""Ask before the Dream Island's home button leaves the island (pdw_island.swf).

Done on the bytecode, so it needs no decompiler. main.homeClickHandler gets this in front:

    if (event !== true && ExternalInterface.available) {
        ExternalInterface.addCallback("dsdReturnHome", this.homeClickHandler);
        if (ExternalInterface.call("dsdAskReturnHome") === true) return;
    }

The page's dsdAskReturnHome() shows the popup and returns true; "Yes" calls
dsdReturnHome(true), which runs the original handler. Without a page script (or without
ExternalInterface) the button works as before.
"""
import struct
import zlib
from collections.abc import Callable

_DO_ABC = 82
_MARKER = b"dsdAskReturnHome"
_PACKAGE_NAMESPACE = 0x16
_QNAME = 0x07


class _Reader:
    def __init__(self, data: bytes, pos: int = 0) -> None:
        self.data, self.pos = data, pos

    def u8(self) -> int:
        self.pos += 1
        return self.data[self.pos - 1]

    def u30(self) -> int:
        value = shift = 0
        while True:
            byte = self.u8()
            value |= (byte & 0x7F) << shift
            shift += 7
            if not byte & 0x80 or shift >= 35:
                return value

    def take(self, size: int) -> bytes:
        self.pos += size
        return self.data[self.pos - size:self.pos]

    def skip(self, count: int) -> None:
        for _ in range(count):
            self.u30()


def _u30(value: int) -> bytes:
    out = bytearray()
    while value > 0x7F:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _skip_traits(r: _Reader) -> list[tuple[int, int]]:
    """Skip a traits list, returning (name multiname, method index) of its methods."""
    traits = []
    for _ in range(r.u30()):
        name, kind = r.u30(), r.u8()
        r.u30()  # slot or disp id
        method = None
        if kind & 0x0F in (0, 6):  # slot, const
            r.u30()
            if r.u30():
                r.u8()
        elif kind & 0x0F == 4:  # class
            r.u30()
        else:  # method, getter, setter, function
            method = r.u30()
        traits.append((name, method))
        if kind & 0x40:  # metadata
            r.skip(r.u30())
    return traits


class _Abc:
    """The parts of one ABC block that the patch edits, with their byte offsets."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        r = _Reader(data, 4)
        for _ in range(2):  # int, uint pools
            r.skip(max(r.u30() - 1, 0))
        r.take(8 * max(r.u30() - 1, 0))  # doubles

        start = r.pos
        self.strings = [""] + [r.take(r.u30()).decode("utf-8", "replace") for _ in range(max(r.u30() - 1, 0))]
        self.string_pool = (start, r.pos)

        start = r.pos
        self.namespaces = [(0, 0)] + [(r.u8(), r.u30()) for _ in range(max(r.u30() - 1, 0))]
        self.namespace_pool = (start, r.pos)

        for _ in range(max(r.u30() - 1, 0)):  # namespace sets
            r.skip(r.u30())

        start = r.pos
        self.multinames: list[tuple[int, tuple[int, ...]]] = [(0, ())]
        for _ in range(max(r.u30() - 1, 0)):
            kind = r.u8()
            if kind == 0x1D:  # generic type name
                base = r.u30()
                params = [r.u30() for _ in range(r.u30())]
                self.multinames.append((kind, (base, *params)))
            else:
                size = {0x07: 2, 0x0D: 2, 0x09: 2, 0x0E: 2, 0x0F: 1, 0x10: 1, 0x11: 0, 0x12: 0,
                        0x1B: 1, 0x1C: 1}[kind]
                self.multinames.append((kind, tuple(r.u30() for _ in range(size))))
        self.multiname_pool = (start, r.pos)

        self.param_types: list[list[int]] = []  # per method: offsets of its parameter types
        for _ in range(r.u30()):
            count = r.u30()
            r.u30()  # return type
            offsets = []
            for _ in range(count):
                offsets.append(r.pos)
                r.u30()
            self.param_types.append(offsets)
            r.u30()  # name
            flags = r.u8()
            if flags & 0x08:  # optional values
                for _ in range(r.u30()):
                    r.u30()
                    r.u8()
            if flags & 0x80:  # parameter names
                r.skip(count)

        for _ in range(r.u30()):  # metadata
            r.u30()
            r.skip(2 * r.u30())

        self.methods: dict[tuple[str, str], tuple[int, int]] = {}  # (class, name) -> (name multiname, method)
        self.traits: dict[tuple[str, str], int] = {}  # (class, name) -> name multiname, static ones too
        self.classes: dict[str, int] = {}
        classes = []
        class_count = r.u30()
        for _ in range(class_count):
            class_name = r.u30()
            name = self.name(class_name)
            self.classes[name] = class_name
            r.u30()
            if r.u8() & 0x08:
                r.u30()
            r.skip(r.u30())  # interfaces
            r.u30()  # iinit
            for multiname, method in _skip_traits(r):
                self.traits[name, self.name(multiname)] = multiname
                if method is not None:
                    self.methods[name, self.name(multiname)] = (multiname, method)
            classes.append(name)
        for name in classes:
            r.u30()
            for multiname, _method in _skip_traits(r):
                self.traits[name, self.name(multiname)] = multiname
        for _ in range(r.u30()):  # scripts
            r.u30()
            _skip_traits(r)

        self.bodies: dict[int, tuple[int, int, int, int]] = {}  # method -> max_stack and code offsets
        for _ in range(r.u30()):
            method = r.u30()
            stack_start = r.pos
            r.u30()
            stack_end = r.pos
            r.skip(3)
            length_start = r.pos
            r.take(r.u30())
            self.bodies[method] = (stack_start, stack_end, length_start, r.pos)
            exceptions = r.u30()
            r.skip(5 * exceptions)
            _skip_traits(r)

    def name(self, multiname: int) -> str:
        kind, parts = self.multinames[multiname]
        return self.strings[parts[1]] if kind in (0x07, 0x0D) else ""


class _Pools:
    """New constant pool entries, appended behind the existing ones."""

    def __init__(self, abc: _Abc) -> None:
        self.strings = list(abc.strings)
        self.namespaces = list(abc.namespaces)
        self.multinames = list(abc.multinames)

    def string(self, value: str) -> int:
        if value not in self.strings:
            self.strings.append(value)
        return self.strings.index(value)

    def qname(self, package: str, name: str) -> int:
        namespace = (_PACKAGE_NAMESPACE, self.string(package))
        if namespace not in self.namespaces:
            self.namespaces.append(namespace)
        entry = (_QNAME, (self.namespaces.index(namespace), self.string(name)))
        if entry not in self.multinames:
            self.multinames.append(entry)
        return self.multinames.index(entry)


def _grown_pool(data: bytes, span: tuple[int, int], new_count: int, entries: list[bytes]) -> bytes:
    """Return the pool at `span` with `entries` appended."""
    r = _Reader(data, span[0])
    r.u30()  # old count
    return _u30(new_count) + data[r.pos:span[1]] + b"".join(entries)


def _patch_abc(data: bytes) -> bytes | None:
    """Return the ABC block with the popup check, or None if it has no home button handler."""
    abc = _Abc(data)
    if ("main", "homeClickHandler") not in abc.methods:
        return None
    handler_name, method = abc.methods["main", "homeClickHandler"]
    stack_start, stack_end, length_start, code_end = abc.bodies[method]
    r = _Reader(data, length_start)
    r.u30()  # code length
    code = data[r.pos:code_end]
    entry = code.find(b"\xd0\x30") + 2  # behind getlocal_0, pushscope (debug opcodes precede them)
    if entry < 2:
        raise ValueError("main.homeClickHandler doesn't start as expected")

    pools = _Pools(abc)
    external = pools.qname("flash.external", "ExternalInterface")
    available = pools.qname("", "available")
    add_callback = pools.qname("", "addCallback")
    call = pools.qname("", "call")

    def op(opcode: int, *operands: int) -> bytes:
        return bytes([opcode]) + b"".join(map(_u30, operands))

    get_external = op(0x60, external)  # getlex
    ask = (get_external + op(0x2C, pools.string("dsdReturnHome")) + op(0xD0) + op(0x66, handler_name)
           + op(0x4F, add_callback, 2)
           + get_external + op(0x2C, pools.string(_MARKER.decode())) + op(0x46, call, 1) + op(0x26))

    def jump(opcode: int, distance: int) -> bytes:
        return bytes([opcode]) + distance.to_bytes(3, "little", signed=True)

    # built back to front, so each jump knows how far the original code is
    tail = ask + jump(0x1A, 1) + op(0x47)  # ifstrictne over returnvoid
    check = get_external + op(0x66, available)
    check += jump(0x12, len(tail))  # iffalse
    guard = op(0xD1) + op(0x26) + jump(0x19, len(check) + len(tail))  # getlocal_1, pushtrue, ifstricteq
    new_code = code[:entry] + guard + check + tail + code[entry:]

    max_stack = max(_Reader(data, stack_start).u30(), 4)
    strings = pools.strings[len(abc.strings):]
    namespaces = pools.namespaces[len(abc.namespaces):]
    multinames = pools.multinames[len(abc.multinames):]
    # (start, end, new bytes), applied from the back so earlier offsets stay right
    edits = [
        (length_start, code_end, _u30(len(new_code)) + new_code),
        (stack_start, stack_end, _u30(max_stack)),
        # the event parameter becomes untyped: "Yes" passes true instead of a MouseEvent
        *((o, _end_of_u30(data, o), _u30(0)) for o in abc.param_types[method]),
        (*abc.multiname_pool, _grown_pool(data, abc.multiname_pool, len(pools.multinames),
                                          [bytes([k]) + b"".join(map(_u30, p)) for k, p in multinames])),
        (*abc.namespace_pool, _grown_pool(data, abc.namespace_pool, len(pools.namespaces),
                                          [bytes([k]) + _u30(s) for k, s in namespaces])),
        (*abc.string_pool, _grown_pool(data, abc.string_pool, len(pools.strings),
                                       [_u30(len(s.encode())) + s.encode() for s in strings])),
    ]
    out = bytearray(data)
    for start, end, new in sorted(edits, reverse=True):
        out[start:end] = new
    return bytes(out)


def _end_of_u30(data: bytes, pos: int) -> int:
    r = _Reader(data, pos)
    r.u30()
    return r.pos


def rewrite_abc(swf: bytes, patch: Callable[[bytes], bytes | None]) -> bytes:
    """Return the SWF with `patch` applied to the one ABC block it doesn't return None for."""
    signature, version = swf[:3], swf[3:4]
    body = zlib.decompress(swf[8:]) if signature == b"CWS" else swf[8:]

    pos = (5 + 4 * (body[0] >> 3) + 7) // 8 + 4  # frame rect, rate, count
    out = [body[:pos]]
    found = 0
    while pos < len(body):
        header = struct.unpack_from("<H", body, pos)[0]
        code, size, start = header >> 6, header & 0x3F, pos + 2
        if size == 0x3F:
            size, start = struct.unpack_from("<I", body, start)[0], start + 4
        tag, payload = body[pos:start + size], body[start:start + size]
        pos = start + size
        if code == _DO_ABC:
            abc_start = payload.index(0, 4) + 1  # flags, name
            patched = patch(payload[abc_start:])
            if patched is not None:
                payload = payload[:abc_start] + patched
                tag = struct.pack("<HI", _DO_ABC << 6 | 0x3F, len(payload)) + payload
                found += 1
        out.append(tag)

    if found != 1:
        raise ValueError(f"expected one ABC block to patch, found {found}")
    body = b"".join(out)
    packed = zlib.compress(body, 9) if signature == b"CWS" else body
    return signature + version + struct.pack("<I", len(body) + 8) + packed


def add_return_home_check(swf: bytes) -> bytes:
    """Return the island SWF with the popup check in main.homeClickHandler."""
    body = zlib.decompress(swf[8:]) if swf[:3] == b"CWS" else swf[8:]
    return swf if _MARKER in body else rewrite_abc(swf, _patch_abc)
