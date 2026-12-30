# SPDX-License-Identifier: Apache-2.0
"""Reads the compiler's object files (compiler/backend/object): each definition's symbol, name, bytes and references.
EXPERIMENTAL."""
import struct


class Reader:
    def __init__(self, data):
        self.data, self.at = data, 0

    def raw(self, count):
        found = self.data[self.at:self.at + count]
        if len(found) != count:
            raise ValueError("the file ends in the middle of a value")
        self.at += count
        return found

    def u8(self):
        return self.raw(1)[0]

    def u32(self):
        return struct.unpack("<I", self.raw(4))[0]

    def u64(self):
        return struct.unpack("<Q", self.raw(8))[0]

    def length(self):
        first = self.u8()
        return self.u32() if first == 255 else first

    def long_bytes(self):
        return self.raw(self.u32())

    def list(self, one):
        return [one() for _ in range(self.length())]

    def symbol(self):
        """(kind, runtime or marker number, item id)."""
        kind = self.u8()
        if kind == 3:
            which = self.u8()
            return (kind, which, self.u64() if which == 9 else self.u8() if which == 10 else 0)
        if kind == 4:
            return (kind, self.u8(), 0)
        if kind > 8:
            raise ValueError("unknown kind of symbol")
        return (kind, 0, self.u64())

    def field(self):
        kind = self.u8()
        if kind == 5:
            return (kind, self.u8())
        if kind in (6, 7, 14, 15):
            return (kind, self.u32())
        return (kind, 0)

    def declaration(self):
        symbol = self.symbol()
        name = self.raw(self.length()).decode()
        self.long_bytes()  # the interface
        return symbol, name

    def data_(self):
        def run():
            found = self.raw(self.u64())
            return found + bytes(self.u64())
        content = b"".join(self.list(run))
        pointers = self.list(lambda: (self.u64(), self.symbol(), self.u64()))
        return content, pointers, self.u64()

    def definition(self):
        """(symbol, name, contents). Contents are ("code", bytes, relocations), ("constant" or "variable", bytes,
        pointers, align) or ("zeroed", size, align, kind)."""
        symbol, name = self.declaration()
        kind = self.u8()
        if kind == 0:
            code = self.long_bytes()
            references = self.list(lambda: (self.u32(), self.field(), self.symbol()))
            return symbol, name, ("code", code, tuple(references))
        if kind in (1, 2):
            content, pointers, align = self.data_()
            return symbol, name, ("constant" if kind == 1 else "variable", content, tuple(pointers), align)
        if kind > 5:
            raise ValueError("unknown kind of contents")
        return symbol, name, ("zeroed", self.u64(), self.u64(), kind)


def read(path):
    """The definitions of an object file: a prelude, blocks of definitions, their index, and then a listing."""
    with open(path, "rb") as file:
        data = file.read()
    data = data[data.index(b"\n") + 1:]
    data = data[:len(data) - 24 - struct.unpack("<I", data[-12:-8])[0]]  # without the listing and its footer
    size = struct.unpack("<I", data[-12:-8])[0]
    blocks, index = data[:-12 - size], Reader(data[-12 - size:-12])
    index.list(index.declaration)  # the imports
    lengths = index.long_bytes()
    sizes = [struct.unpack_from("<Q", lengths, i)[0] for i in range(0, len(lengths), 8)]
    blocks = blocks[len(blocks) - sum(sizes):]
    found, at = [], 0
    for size in sizes:
        block = Reader(blocks[at:at + size])
        at += size
        found += block.list(block.definition)
        if block.at != size - 8:  # a checksum ends each block
            raise ValueError(f"{path}: a block of another form")
    return found


def targets(contents):
    if contents[0] == "code":
        return [target for _, _, target in contents[2]]
    if contents[0] in ("constant", "variable"):
        return [target for _, target, _ in contents[2]]
    return []
