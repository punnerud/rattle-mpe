#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""flips.py --exe PROGRAM.exe --map MAP --windows OBJECT... [--count N] [--seed N]

Flips one bit in each of N copies of the .exe for each kind of place, and counts the copies that check.py fails. A flip
in code, an address field, a constant or variable, the room between items or the list of pointers, of what has an
object, must fail: a copy that passes is a mistake of the check. Flips in the runtime, the import tables and the headers
are counted apart, since the check does not cover them. EXPERIMENTAL."""
import argparse
import random
import struct
import sys

import check


def places(image, checker, windows):
    """kind -> offsets in the image."""
    kinds = {"code": [], "address field": [], "constant or variable": [], "room between items": [],
             "list of pointers": [], "runtime (not covered)": [], "import tables (not covered)": []}
    covered = bytearray(len(image.bytes))

    def backed(start, end):
        """The addresses from `start` to `end` whose bytes the file holds: a change elsewhere changes no file."""
        return [at for low, high in image.backed for at in range(max(start, low), min(end, high))]

    for symbol, entry in checker.entries.items():
        if not entry.size:
            continue
        span = backed(entry.address, entry.address + entry.size)
        if span:
            covered[span[0]:span[-1] + 1] = b"\1" * (span[-1] + 1 - span[0])
        contents = windows.get(symbol)
        if contents is None:
            kinds["runtime (not covered)"] += span
        elif contents[0] == check.CODE:
            fields = set()
            for offset, (field, _), _ in contents[2]:
                start = offset + 3 if field == check.ADDRESS else offset
                fields.update(range(entry.address + start, entry.address + start + 4))
            kinds["address field"] += sorted(fields)
            kinds["code"] += [at for at in span if at not in fields]
        elif contents[0] != "zeroed":
            kinds["constant or variable"] += span
    for name, rva, memory, _ in image.sections:
        if name == ".ptrs":
            stop = max((place for place in checker.pointers), default=None)
            kinds["list of pointers"] += range(rva, rva + 24 * len(checker.pointers)) if stop is not None else []
        elif name == ".idata":
            kinds["import tables (not covered)"] += backed(rva, rva + memory)
        elif name in (".text", ".rdata"):
            kinds["room between items"] += [at for at in backed(rva, rva + memory) if not covered[at]]
    return kinds


def offset_in_file(data, image, address):
    at = struct.unpack_from("<I", data, 0x3C)[0]
    count, optional = struct.unpack_from("<H", data, at + 6)[0], struct.unpack_from("<H", data, at + 20)[0]
    for i in range(count):
        _, rva, raw, offset = struct.unpack_from("<IIII", data, at + 24 + optional + 40 * i + 8)
        if rva <= address < rva + raw:
            return offset + address - rva
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--map", required=True)
    parser.add_argument("--windows", nargs="+", required=True)
    parser.add_argument("--linux", nargs="+", help="not read: a change to the file is noticed against its own objects")
    parser.add_argument("--crate", help="not read")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    with open(args.exe, "rb") as file:
        data = file.read()
    with open(args.map, encoding="utf-8") as file:
        entries = [check.Entry(line) for line in file.read().split("\n") if line]
    windows = check.definitions(args.windows)
    known = check.declared_imports(check.LINKER_SOURCES)

    def faults(data):
        try:
            checker = check.Check(check.Image(data), entries)
            checker.against_objects(windows)
            checker.check_imports(known)
        except check.Wrong as error:
            return [str(error)]
        return checker.faults

    if faults(data):
        print("error: the unchanged file fails the check", file=sys.stderr)
        return 2
    image = check.Image(data)
    kinds = places(image, check.Check(image, entries), windows)
    head = struct.unpack_from("<I", data, 0x3C)[0]
    random_ = random.Random(args.seed)
    missed = 0
    for kind, found in list(kinds.items()) + [("headers", range(head, head + 24 + 240 + 40 * len(image.sections)))]:
        in_file = found if kind == "headers" else [offset_in_file(data, image, at) for at in found]
        in_file = [at for at in in_file if at is not None]
        failed = tried = 0
        for at in random_.sample(in_file, min(args.count, len(in_file))):
            changed = bytearray(data)
            changed[at] ^= 1 << random_.randrange(8)
            tried += 1
            failed += bool(faults(bytes(changed)))
        counts = "(not covered)" not in kind and kind != "headers"
        missed += (tried - failed) if counts else 0
        print(f"flips in {kind}: {failed} of {tried} noticed")
    if missed:
        print(f"FAILED: {missed} changes that the check should have noticed")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
