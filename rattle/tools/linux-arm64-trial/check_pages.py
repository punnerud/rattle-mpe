#!/usr/bin/env python3
# check_pages.py FILE...|FOLDER: whether each ELF file's loaded segments suit kernels with pages of 4, 16 and
# 64 KiB. In a folder, the files with a NAME.status are the programs. It reads the files only; it runs nothing.
import glob, os, struct, sys

names = sys.argv[1:]
if len(names) == 1 and os.path.isdir(names[0]):
    names = sorted(n[:-len(".status")] for n in glob.glob(names[0] + "/*.status"))
failed = not names
for name in names:
    data = open(name, "rb").read()
    at, = struct.unpack_from("<Q", data, 32)
    size, count = struct.unpack_from("<HH", data, 54)
    loads = []
    for i in range(count):
        kind, flags, offset, address, _, file_bytes, memory_bytes, align = struct.unpack_from("<IIQQQQQQ", data, at + i * size)
        if kind == 1: loads.append((flags, offset, address, file_bytes, memory_bytes, align))
    wrong = []
    for page in (4096, 16384, 65536):
        used = {}
        for flags, offset, address, _, memory_bytes, align in loads:
            if align < page: wrong.append(f"{page}: a segment is aligned to {align}")
            if offset % page != address % page: wrong.append(f"{page}: offset and address of a segment differ in their page")
            for number in range(address // page, (address + memory_bytes + page - 1) // page):
                if used.setdefault(number, flags) != flags: wrong.append(f"{page}: two segments with other rights share a page")
    failed |= bool(wrong) or not loads
    if wrong or not loads: print(name, f"{len(loads)} loaded segments:", "; ".join(sorted(set(wrong))))
print(f"{len(names)} files checked:", "not all fit" if failed else "all fit pages of 4, 16 and 64 KiB")
sys.exit(failed)
