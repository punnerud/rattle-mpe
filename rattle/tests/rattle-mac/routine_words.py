# SPDX-License-Identifier: Apache-2.0
"""routine_words.py [--library] PROGRAM...: compares the routines that lemmas of arm64/darwin write out, as lists of words, with what
is in the built programs. A lemma about a routine's words says nothing of a program in which they aren't, and nothing
else notices: the lemma stays accepted.

Every list of three or more words in a file of darwin/lemmas has to be in one of the four tables below, so that a new one
can't go unnoticed. With --library, PROGRAM... are linked with a library for C, and only the lists of IN_A_LIBRARY are compared. An entry of a list that isn't a number or `move` (0, a name) matches any word: the linker or the
caller fills it in. A number that depends on the program has its bits in VARIES."""
import glob, os, re, struct, sys

LEMMAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../compiler/backend/arm64/darwin/lemmas")


def table(text):
    return {(file, name) for file, *names in (line.split() for line in text.strip().splitlines()) for name in names}


# In a built program, word for word.
BUILT = table("""
AdapterWords getpid_words narrow_words eight_words
BegunFromC handed_words rounding_words placing_words
CEntry c_entry_words
Entered entry_words goes_words again_words back_words
Framed open_words close_words
CallingBack back_words
Child child_words
Copying copying_words
EndedFromC ready_words
Invoking calls_words
Launching page_words measure_words
Library keep_words back_words
Mapping map_words
Named front
NamedReport report_front report_back
Pointing turn_words
Refusing signal_words number_words stack_words
Remapping remap_words
Setting name_words entry_words compare_words found_words digit_words
Sizing limit_words count_words choose_words cap_words
Sleeping wake_words wait_words
NewThread ending_words
SwitchedToC open_words close_words
SpawnFails failing_words
SpawnCode pieces
Spawning spawn_words
Stacking sum_words page_words ask_words guard_words above_words top_words last_words
Unmapping unmap_words
""")

# Words of which only some bits are compared, by the list and the place in it. The general `_call_c` has the program's
# reserve in a MOVZ of X9 (the lemma writes 4112, a program with 8 KiB has 8208), and a B to the panic, whose distance
# the linker fills in.
VARIES = {("Copying", "copying_words"): {21: 0xFFE0001F, 43: 0xFC000000}}

# The `_call_c` of the proved build's calls of declared C functions (`declared_call_c`, build/mac), which none of these
# programs has: they are ordinary builds, whose `_call_c` keeps a note. The proofs tie the list to the bytes that the
# proved build writes (`call_c_is_written`).
PROVED_BUILD = table("""
CallingOut out_words
""")

# The runtime of the programs that are made by hand in AnTT (Tabled, Correct, ...), which no compiler builds.
HAND_MADE = table("""
Failing telling_words
Routed table_words empty_table_words
LibraryPanicInstance linked_words
LibraryStartInstance linked_words
SpawnInline pieces
SpawnInstance stub_words
JoinedInstance back_words leaving_words clean_words sizing_words
ShortCode wake_front unmap_front wait_front map_front
Transferring front_words empty_front_words
""")


# What a library's panic.o writes, which no program built by build.sh has: library/check.sh compares it.
IN_A_LIBRARY = table("""
LibraryPanic explain_words
LibraryStart start_words finish_words park_words
""")


def split(body):
    out, depth, current = [], 0, ""
    for ch in body:
        depth += ch in "([{"
        depth -= ch in ")]}"
        if ch == "," and not depth:
            out.append(current)
            current = ""
        else:
            current += ch
    return [t for t in (t.strip() for t in out + [current]) if t]


def value(item):
    item = item.lstrip("(").rstrip(")").removeprefix("fixed ").strip()
    move = re.fullmatch(r"move (\d+) (\d+)", item)
    if move:
        return 0xAA0003E0 + 65536 * int(move[2]) + int(move[1])
    return int(item, 16) if re.fullmatch(r"0x[0-9A-Fa-f]{6,8}", item) else None


def lists():
    for path in sorted(glob.glob(os.path.join(LEMMAS, "*.antt"))):
        with open(path, encoding="utf-8") as file:
            text = re.sub(r"--[^\n]*", "", file.read())
        head = r"^[ \t]*(?:abbrev )?(?:pub )?(\w+)\s*:\s*List (?:ℕ|Piece)\s*\n[ \t]*\1\b[^=\n]*=\s*\["
        for start in re.finditer(head, text, re.M):
            depth, end = 1, start.end()
            while depth:
                depth += (text[end] == "[") - (text[end] == "]")
                end += 1
            known = [(k, v) for k, v in enumerate(map(value, split(text[start.end() : end - 1]))) if v]
            if len(known) >= 3:
                yield (os.path.basename(path)[:-5], start[1]), known


def found(known, programs, varies):
    """Whether some program has these words at these distances."""
    anchor, first = known[0]
    for words, places in programs:
        for at in places.get(first, []):
            start = at - anchor
            if start >= 0 and all(start + k < len(words) and not (words[start + k] ^ v) & varies.get(k, 0xFFFFFFFF)
                                  for k, v in known):
                return True
    return False


def main(paths):
    library = paths[:1] == ["--library"]
    paths = paths[library:]
    programs = []
    for path in paths:
        with open(path, "rb") as file:
            data = file.read()
        words = struct.unpack("<%dI" % (len(data) // 4), data[: len(data) // 4 * 4])
        places = {}
        for at, word in enumerate(words):
            places.setdefault(word, []).append(at)
        programs.append((words, places))
    wrong, seen = [], set()
    for key, known in lists():
        seen.add(key)
        label = "%s.%s" % key
        here = found(known, programs, VARIES.get(key, {}))
        if library and key not in IN_A_LIBRARY:
            continue
        if library or key in BUILT:
            print("same " if here else "DIFFERS ", label)
            if not here:
                wrong.append(f"{label}: the compiler doesn't write these words")
        elif key in PROVED_BUILD or key in HAND_MADE or key in IN_A_LIBRARY:
            print("proved-build" if key in PROVED_BUILD else "hand-made" if key in HAND_MADE else "in a library", label)
            if here:
                wrong.append(f"{label}: now in a built program. Move it to BUILT")
        else:
            wrong.append(f"{label}: a list of words that routine_words.py doesn't know. Add it to one of its tables")
    for a, b in sorted((BUILT | PROVED_BUILD | HAND_MADE | IN_A_LIBRARY) - seen):
        print(f"note: {a}.{b} is in a table, but there is no such list")
    for line in wrong:
        print("FAIL:", line, file=sys.stderr)
    print(f"routine words: {len(seen)} lists, {len(seen & BUILT)} as built, {len(seen & PROVED_BUILD)} of the proved build, {len(seen & HAND_MADE)} hand-made"
          + (": FAILED" if wrong else ""))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
