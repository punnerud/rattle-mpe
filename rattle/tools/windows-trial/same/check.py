#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""check.py --exe PROGRAM.exe --map MAP --windows OBJECT... --linux OBJECT... [--crate app]
         [--linker-sources compiler/backend/windows/src]

Holds a program for x86_64-windows against the objects that it was linked from and against the machine code for Linux.
A function of the .exe counts as the same code as Linux's if the file's bytes are Linux's but for the distances, each
distance leads to the same function, constant or variable, and each constant or variable that it refers to is the same
too. Everything else in the file is counted as not covered, or fails the check. MAP is what `link_windows` writes with
RATTLE_LINK_MAP; nothing in it is trusted, and each line is held against the file's bytes.

The --linux objects are a separate compile, one per crate. They are NOT the code that a verdict is given on: a verdict
compiles the whole program together, and many functions differ. So a match ties nothing to a verdict. This is no theorem about the .exe: that Windows loads it as its headers say, the runtime and the calls
into Windows are only tested. The imports are printed, and each DLL and name is held against the lists in the
linker's sources (known_imports.rt, and the runtime's in routines.rt); which call goes to which import is not checked. The idea of comparing the .exe with Linux's code is from qubitpage/rattle-windows
(Apache-2.0); no code of theirs is used.

Exit codes: 0 the file agrees with its objects and map, 1 it doesn't, 2 the check could not be made.
EXPERIMENTAL: nothing about Windows is verified."""
import argparse
import bisect
import pathlib
import re
import struct
import sys

from objects import Reader, read

CODE, CONSTANT, VARIABLE = "code", "constant", "variable"
EXECUTE, WRITE = 0x20000000, 0x80000000
FUNCTION, RUNTIME, MARKER, THUNK = 0, 3, 4, 6
NEAR, WORD_LOW, WORD_HIGH, ADDRESS, NEAR_WORD = 0, 3, 4, 5, 16
FIELDS = (NEAR, WORD_LOW, WORD_HIGH, ADDRESS, NEAR_WORD)  # the others are arm64's, or are in stubs
RELATIVE = 8  # the kind of each entry in .ptrs
PADDING = 0xCC
# the linker's sources, which list what a program and the runtime may import
LINKER_SOURCES = pathlib.Path(__file__).resolve().parents[3] / "compiler/backend/windows/src"


class Wrong(Exception):
    """The file is not one that the check can read."""


class Image:
    """A PE file as the loader lays it out."""

    def __init__(self, data):
        try:
            at = struct.unpack_from("<I", data, 0x3C)[0]
            if data[:2] != b"MZ" or data[at:at + 4] != b"PE\0\0":
                raise Wrong("not a PE file")
            count, optional = struct.unpack_from("<H", data, at + 6)[0], struct.unpack_from("<H", data, at + 20)[0]
            head = at + 24
            if struct.unpack_from("<H", data, head)[0] != 0x20B:
                raise Wrong("not a PE32+ file")
            self.entry = struct.unpack_from("<I", data, head + 16)[0]
            self.base = struct.unpack_from("<Q", data, head + 24)[0]
            self.size = struct.unpack_from("<I", data, head + 56)[0]
            self.directories = [struct.unpack_from("<II", data, head + 112 + 8 * i) for i in range(16)]
            if self.size > 1 << 31:
                raise Wrong("the image is too large")
            self.bytes = bytearray()
            self.sections = []
            self.backed = []  # (start, end) of the addresses whose bytes the file holds
            end = 0
            for i in range(count):
                row = head + optional + 40 * i
                name = data[row:row + 8].rstrip(b"\0").decode("ascii", "replace")
                memory, rva, raw, offset = struct.unpack_from("<IIII", data, row + 8)
                flags = struct.unpack_from("<I", data, row + 36)[0]
                if rva < end or rva + memory > self.size or offset + raw > len(data):
                    raise Wrong(f"section {name} overlaps another or ends outside the file")
                end = rva + memory
                used = min(raw, memory)
                self.backed.append((rva, rva + used))
                self.bytes.extend(bytes(rva - len(self.bytes)))  # beyond what is here, all is zero
                self.bytes[rva:rva + used] = data[offset:offset + used]
                self.sections.append((name, rva, memory, flags))
        except (struct.error, IndexError):
            raise Wrong("the headers end in the middle")

    def get(self, address, size):
        found = self.bytes[address:address + size]
        return found + bytes(size - len(found))

    def section(self, address, size):
        """The section that `address` is in, if the `size` bytes from there are too. An item of 0 bytes at a section's
        start is in that section, not in the one that ends there."""
        for name, rva, memory, flags in self.sections:
            if rva <= address < rva + memory and address + size <= rva + memory:
                return name, flags
        return None


class Entry:
    def __init__(self, line):
        address, size, symbol, self.name = line.split(" ", 3)
        self.address = int(address)
        self.size = None if size == "-" else int(size)
        reader = Reader(bytes.fromhex(symbol))
        self.symbol = reader.symbol()
        if reader.at != len(reader.data):
            raise Wrong("a symbol in the map has more bytes than a symbol")


def definitions(paths):
    """Symbol to contents. A symbol that two files give different contents has none."""
    found = {}
    for path in paths:
        for symbol, _, contents in read(path):
            if symbol in found and found[symbol] != contents:
                found[symbol] = None
            else:
                found[symbol] = contents
    return found


def value(field, place, target):
    """The four bytes that `object::Field::value` gives: a part of the distance from `place` to `target`."""
    distance = (target - place) % (1 << 64)
    if field == WORD_LOW:
        return distance % (1 << 32)
    if field == WORD_HIGH:  # it comes four bytes after its low half
        return (distance + 4) % (1 << 64) >> 32
    return (distance - (7 if field == ADDRESS else 4)) % (1 << 32)


class Check:
    def __init__(self, image, entries):
        self.image = image
        self.entries, self.faults = {}, []
        for entry in entries:
            if entry.symbol in self.entries:
                self.faults.append(f"the map places {entry.name} twice")
            self.entries[entry.symbol] = entry
        placed = sorted((e.address, e.address + e.size, e.name) for e in entries if e.size)
        for (_, end, name), (start, _, other) in zip(placed, placed[1:]):
            if start < end:
                self.faults.append(f"the map places {name} and {other} over each other")
        self.placed = placed
        self.pointers = self.read_pointers()

    def read_pointers(self):
        """address of the place -> address that the runtime writes there."""
        found = {}
        for name, rva, memory, _ in self.image.sections:
            if name != ".ptrs":
                continue
            end = self.entries.get((MARKER, 2, 0))
            stop = end.address if end is not None else rva
            if not (rva <= stop <= rva + memory) or (stop - rva) % 24:
                self.faults.append("the list of pointers ends at no whole entry")
                return found
            for at in range(rva, stop, 24):
                place, kind, target = struct.unpack_from("<QQQ", self.image.bytes, at)
                if kind != RELATIVE or place in found:
                    self.faults.append(f"the list of pointers has a wrong entry at {at:#x}")
                found[place] = target
            if any(byte not in (0, PADDING) for byte in self.image.bytes[stop:rva + memory]):
                self.faults.append("there are bytes after the list of pointers")
        return found

    def target(self, symbol):
        entry = self.entries.get(symbol)
        return None if entry is None else entry.address

    def differs(self, entry, contents):
        """Why the file's bytes at `entry` are not `contents` as linked, or None."""
        kind = contents[0]
        at, size = entry.address, entry.size
        section = self.image.section(at, size or 0)
        if section is None:
            return "it is outside the sections"
        executes, writes = bool(section[1] & EXECUTE), bool(section[1] & WRITE)
        if kind == CODE:
            _, code, references = contents
            if size != len(code):
                return "it has another size"
            if not executes or writes:
                return "it is not in a section of code"
            expected = bytearray(code)
            for offset, (field, _), target in references:
                address = self.target(target)
                if address is None or field not in FIELDS:
                    return "a reference in it can't be followed"
                start = offset + 3 if field == ADDRESS else offset
                if start + 4 > len(expected):
                    return "a reference in it can't be followed"
                expected[start:start + 4] = struct.pack("<I", value(field, at + offset, address))
            return None if self.image.get(at, size) == expected else "its bytes are others"
        if executes:
            return "data is in a section of code"
        if kind in (CONSTANT, VARIABLE):
            _, content, pointers, _ = contents
            if size != len(content):
                return "it has another size"
            if kind == VARIABLE and not writes:
                return "a variable can't be written"
            if self.image.get(at, size) != content:
                return "its bytes are others"
            expected = {}
            for offset, target, addend in pointers:
                address = self.target(target)
                if address is None:
                    return "a pointer in it can't be followed"
                expected[at + offset] = (address + addend) % (1 << 64)
            found = {place: self.pointers[place] for place in range(at, at + size) if place in self.pointers}
            return None if found == expected else "its pointers are others"
        if size != contents[1]:
            return "it has another size"
        held = self.image.bytes[at:at + size]
        return None if held.count(0) == len(held) else "its bytes are not zero"

    def loader_writes(self):
        """What Windows writes as it loads the file must not be in anything that the check holds against an object."""
        image, directories = self.image.bytes, self.image.directories
        for number, (address, size) in enumerate(directories):
            if (address or size) and number not in (1, 5, 6, 12):
                self.faults.append(f"the file has a directory of kind {number}, which the check does not know")
        covered = [(start, end) for start, end, _ in self.placed]
        starts = [start for start, _ in covered]

        def inside(address, size):
            i = bisect.bisect_right(starts, address + size - 1) - 1
            return i >= 0 and covered[i][1] > address

        try:
            at, size = directories[5]
            end = at + size
            while at < end:
                page, block = struct.unpack_from("<II", image, at)
                if block < 8:
                    break
                for row in range(at + 8, at + block, 2):
                    entry = struct.unpack_from("<H", image, row)[0]
                    if entry >> 12 and inside(page + (entry & 0xFFF), 8):
                        self.faults.append("a relocation of the loader's changes something that was placed")
                at += block
            at = directories[1][0]
            while at:
                thunks = struct.unpack_from("<I", image, at + 16)[0]
                if not thunks:
                    break
                while True:
                    where = self.image.section(thunks, 8)
                    if where is None or where[0] != ".idata" or inside(thunks, 8):
                        self.faults.append("an imported address is written outside the import tables")
                        break
                    if not struct.unpack_from("<Q", image, thunks)[0]:
                        break
                    thunks += 8
                at += 20
        except struct.error:
            self.faults.append("a directory of the file ends in the middle")

    def imports(self):
        """(DLL, function) for each import that the file's directory of imports asks Windows for."""
        image, found = self.image, []

        def name(address):
            end = image.bytes.find(0, address)
            if address >= len(image.bytes) or end < 0:
                raise Wrong("a name in the import tables has no end")
            return image.bytes[address:end].decode("ascii", "replace")

        try:
            at = image.directories[1][0]
            while at:
                lookup, _, _, dll, thunks = struct.unpack_from("<IIIII", image.bytes, at)
                if not thunks:
                    break
                entry = lookup or thunks
                while True:
                    value = struct.unpack_from("<Q", image.bytes, entry)[0]
                    if not value:
                        break
                    found.append((name(dll), "by number" if value >> 63 else name(value + 2)))
                    entry += 8
                at += 20
        except (struct.error, Wrong):
            self.faults.append("the import tables can't be read")
        return found

    def check_imports(self, known):
        found = self.imports()
        for pair in found:
            if pair not in known:
                self.faults.append(f"the file imports {pair[1]} from {pair[0]}, which is not in the list of imports")
        return found

    def unaccounted(self):
        """Bytes of the sections that no line of the map covers, and that aren't what fills the room between items."""
        for name, rva, memory, _ in self.image.sections:
            if name in (".ptrs", ".idata"):  # the pointers are read above; the import tables are the loader's
                continue
            count, done = 0, rva
            for start, end, _ in self.placed + [(rva + memory, rva + memory, "")]:
                if end < done or start > rva + memory:
                    continue
                if start > done:
                    gap = self.image.bytes[done:start]
                    count += len(gap) - gap.count(0) - gap.count(PADDING)
                done = max(done, end)
            if count:
                self.faults.append(f"{count} bytes of {name} belong to nothing in the map")

    def against_objects(self, windows):
        """Everything that doesn't depend on Linux: the file against its map and the objects that it was linked from."""
        for symbol, entry in self.entries.items():
            contents = windows.get(symbol)
            if contents is None:
                continue
            if entry.size is None:
                self.faults.append(f"the map gives no size for {entry.name}")
                continue
            why = self.differs(entry, contents)
            if why is not None:
                self.faults.append(f"{entry.name}: not as its object says: {why}")
        for symbol, entry in self.entries.items():
            if entry.size == 0 and is_label(windows.get(symbol)):
                function = self.entries.get((FUNCTION, symbol[1], symbol[2])) if symbol[0] == THUNK else None
                if function is None or function.address != entry.address:
                    self.faults.append(f"{entry.name}: code of 0 bytes that is not the entry of a function at its address")
        start = self.entries.get((RUNTIME, 0, 0))
        if start is None or start.address != self.image.entry:
            self.faults.append("the program does not start at the runtime's start")
        self.loader_writes()
        self.unaccounted()


def is_label(contents):
    """Code of 0 bytes: a second name for the address of what is placed next."""
    return contents is not None and contents[0] == CODE and not contents[1]


def is_data(contents):
    return contents[0] != CODE


def references(contents):
    if contents[0] == CODE:
        return [target for _, _, target in contents[2]]
    if contents[0] in (CONSTANT, VARIABLE):
        return [target for _, target, _ in contents[2]]
    return []


def same_as_linux(check, windows, linux):
    """The symbols whose bytes in the file are Linux's, and whose constants and variables are too."""
    found = set()
    for symbol, entry in check.entries.items():
        contents = linux.get(symbol)
        if entry.size is None or contents is None or symbol[0] == MARKER:
            continue
        if check.differs(entry, contents) is None:
            found.add(symbol)
    # A marker is an address that only the map gives, so what refers to one is not covered. Nor is what refers to data
    # that is not the same.
    while True:
        lost = {
            symbol for symbol in found
            if any(
                target[0] == MARKER
                or (target in windows and windows[target] is not None and is_data(windows[target]) and target not in found)
                for target in references(linux[symbol])
            )
        }
        if not lost:
            return found
        found -= lost


def declared_imports(folder):
    """The (DLL, function) pairs that a program may import, as the linker's sources list them: the closed list of
    `known_imports.rt`, and the runtime's two lists in `routines.rt`."""
    folder = pathlib.Path(folder)
    pairs = set(re.findall(r'^\s*\("([^"]+\.dll)", "(\w+)"\),', (folder / "known_imports.rt").read_text(encoding="utf-8"), re.M))
    routines = (folder / "routines.rt").read_text(encoding="utf-8")
    for dll, names in (("DLL", "IMPORTS"), ("SYNCH_DLL", "SYNCH_IMPORTS")):
        library = re.search(rf'pub const {dll}: &str = "([^"]+)";', routines)
        listed = re.search(rf'pub const {names}: \[&str; (\d+)\] = \[([^\]]*)\];', routines)
        functions = re.findall(r'"(\w+)"', listed.group(2)) if listed else []
        if not library or not functions or len(functions) != int(listed.group(1)):
            raise Wrong(f"the runtime's list {names} can't be read from routines.rt")
        pairs.update((library.group(1), function) for function in functions)
    if not pairs:
        raise Wrong(f"no list of imports in {folder}")
    return pairs


def report(check, windows, linux, crate, known, out=print):
    check.against_objects(windows)
    same = same_as_linux(check, windows, linux)

    # Each function in the file is in one group; nothing is left out of the counts.
    groups = {"program": [0, 0, 0, 0], "library": [0, 0, 0, 0], "runtime": [0, 0, 0, 0]}
    data = [0, 0, 0, 0]
    rest = []
    labels = sum(1 for symbol, entry in check.entries.items() if entry.size == 0 and is_label(windows.get(symbol)))
    executable = [(rva, rva + memory) for _, rva, memory, flags in check.image.sections if flags & EXECUTE]
    starts = [start for start, _ in executable]
    for symbol, entry in check.entries.items():
        if not entry.size:
            continue
        i = bisect.bisect_right(starts, entry.address) - 1
        is_code = i >= 0 and entry.address < executable[i][1]
        if not is_code:
            row = data
        elif symbol not in windows:
            row = groups["runtime"]
        else:
            row = groups["program" if entry.name.split("::")[0] == crate else "library"]
        row[1] += 1
        contents = windows.get(symbol)
        size = 0 if contents is not None and contents[0] == "zeroed" else entry.size
        row[3] += size
        if symbol in same:
            row[0] += 1
            row[2] += size
        else:
            rest.append((entry.name, "code" if is_code else "data", entry.size))
    what = "that a per-crate build for Linux has (not the code that a verdict is given on)"
    program, library, runtime = groups["program"], groups["library"], groups["runtime"]
    out(f"Of the program's own code, {program[2]} of {program[3]} bytes ({program[0]} of {program[1]} functions) are "
          f"the code {what}; of the library, {library[2]} of {library[3]} bytes ({library[0]} of {library[1]} functions). "
          "Nothing about Windows' own parts is proved, and the .exe as a whole is neither proved nor checked.")
    out(f"Not from any object (the runtime and what joins it to Windows): {runtime[1]} functions, {runtime[3]} bytes. "
          f"Constants and variables the same as Linux's: {data[0]} of {data[1]} ({data[2]} of {data[3]} bytes). "
          f"Entries of 0 bytes, each at its function's address: {labels}, counted nowhere above.")
    imports = check.check_imports(known)
    by_dll = {}
    for dll, function in imports:
        by_dll.setdefault(dll, []).append(function)
    out(f"Imported from Windows, each in the list of what may be imported ({len(imports)}; which call goes to which "
        "is not checked): " + "; ".join(f"{dll}: {', '.join(sorted(names))}" for dll, names in sorted(by_dll.items())))
    return rest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--map", required=True)
    parser.add_argument("--windows", nargs="+", required=True)
    parser.add_argument("--linux", nargs="+", required=True)
    parser.add_argument("--crate", default="app")
    parser.add_argument("--linker-sources", default=LINKER_SOURCES)
    parser.add_argument("--not-covered", help="write the name, kind and size of each thing not covered here")
    args = parser.parse_args()
    try:
        with open(args.exe, "rb") as file:
            image = Image(file.read())
        with open(args.map, encoding="utf-8") as file:
            entries = [Entry(line) for line in file.read().split("\n") if line]
        check = Check(image, entries)
        rest = report(check, definitions(args.windows), definitions(args.linux), args.crate, declared_imports(args.linker_sources))
    except (Wrong, ValueError, OSError) as error:
        print(f"error: the check could not be made: {error}", file=sys.stderr)
        return 2
    if args.not_covered:
        with open(args.not_covered, "w", encoding="utf-8") as file:
            file.writelines(f"{kind} {size} {name}\n" for name, kind, size in sorted(rest))
    for fault in check.faults[:20]:
        print(f"FAILED: {fault}")
    if check.faults:
        print(f"FAILED: {len(check.faults)} faults; the .exe does not agree with its objects and map.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
