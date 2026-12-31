#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""measure.py FOLDER LABEL PROGRAM...: how much of what each program reaches is the same in its objects for Linux and for
Windows. FOLDER has linux/ and windows/, each with the library's CRATE.object and each PROGRAM.object. A definition is
the same if its bytes and its references (place, kind, target) are. This compares objects, not an .exe.
EXPERIMENTAL: nothing about Windows is verified."""
import collections
import sys

from objects import read, targets

LIBRARIES = ["core", "os", "access", "global", "alloc", "heap", "std"]
ITEM = (0, 5, 6, 7, 8)  # function, recipe, thunk, descriptors, shortcut: what belongs to one item


def program(folder, app):
    table = {}
    for crate in LIBRARIES + [app]:
        for symbol, name, contents in read(f"{folder}/{crate}.object"):
            table.setdefault(symbol, (name, crate if crate != app else "app", contents))
    return table


def reached(table):
    roots = [s for s, (name, crate, _) in table.items() if crate == "app" and name == "app::main" and s[0] == 0]
    if len(roots) != 1:
        raise SystemExit(f"error: {len(roots)} functions named app::main")
    seen, todo, missing = set(), roots, set()
    while todo:
        symbol = todo.pop()
        if symbol in seen:
            continue
        if symbol not in table:
            missing.add(symbol)
            continue
        seen.add(symbol)
        todo += targets(table[symbol][2])
        if symbol[0] in ITEM:
            todo += [other for other in ((kind, 0, symbol[2]) for kind in ITEM) if other in table]
    return seen, missing


def module(name):
    parts = name.split("::")
    return "::".join(parts[:3 if parts[:2] == ["std", "os"] else 2])


def main():
    folder, label, apps = sys.argv[1], sys.argv[2], sys.argv[3:]
    print(f"### {label}: functions reached from main in the Windows objects, the same as Linux's\n")
    print("| program | same, by bytes | functions | same | the program's own, by bytes (functions) | of Linux's, unchanged | constants and variables |")
    print("|---|---|---|---|---|---|---|")
    details = []
    for app in apps:
        linux, windows = program(f"{folder}/linux", app), program(f"{folder}/windows", app)
        in_windows, in_linux = reached(windows)[0], reached(linux)[0]

        def count(seen, mine, other, code, keep=lambda crate: True):
            found = [s for s in seen if (mine[s][2][0] == "code") == code and keep(mine[s][1])]
            same = [s for s in found if s in other and other[s][2] == mine[s][2]]
            size = lambda s: len(mine[s][2][1]) if mine[s][2][0] != "zeroed" else 0
            return len(same), len(found), sum(map(size, same)), sum(map(size, found))

        same, all_, same_bytes, all_bytes = count(in_windows, windows, linux, True)
        own = count(in_windows, windows, linux, True, lambda crate: crate == "app")
        back = count(in_linux, linux, windows, True)
        data = count(in_windows, windows, linux, False)
        print(f"| {app} | {same_bytes} of {all_bytes} ({100 * same_bytes / all_bytes:.1f} %) | {all_} | {same} ({100 * same / all_:.1f} %) "
              f"| {own[2]} of {own[3]} ({own[0]} of {own[1]}) | {back[0]} of {back[1]} | {data[0]} of {data[1]} |")

        differing = collections.Counter()
        sizes = collections.Counter()
        names = []
        for s in in_windows:
            name, crate, contents = windows[s]
            if contents[0] != "code" or (s in linux and linux[s][2] == contents):
                continue
            state = "differs" if s in linux else "Windows only"
            differing[state, module(name)] += 1
            sizes[state, module(name)] += len(contents[1])
            if state == "differs":
                names.append(f"{name} ({len(linux[s][2][1])} -> {len(contents[1])} bytes)")
        details.append(f"\n#### {app}: what is not the same, by module (functions, bytes)\n")
        details += [f"- {state} {name}: {n}, {sizes[state, name]}" for (state, name), n in differing.most_common(15)]
        mine = sorted((windows[s][0], "differs" if s in linux else "only in Windows", len(windows[s][2][1]))
                      for s in in_windows if windows[s][1] == "app" and windows[s][2][0] == "code"
                      and not (s in linux and linux[s][2] == windows[s][2]))
        names_of_linux = {linux[s][0] for s in in_linux}
        details.append(f"\nThe program's own functions that are not the same: {len(mine)}")
        details += [f"- {name}: {state}, {size} bytes" + ("" if state == "differs" or name not in names_of_linux
                    else " (Linux's has this name with other type arguments)") for name, state, size in mine]
        outside = sorted(n for n in names if not n.startswith(("std::os::", "std::path::")))
        details.append(f"\nDiffering functions outside std::os and std::path: {len(outside)}")
        details += [f"- {name}" for name in outside[:40]]
    print("\n".join(details))


main()
