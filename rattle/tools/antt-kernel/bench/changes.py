#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""Which lines of the original are changed, and by what kind of change. usage: changes.py [-v] [FILE...]

A refusal is a value here, where the original unwinds. That asks for four kinds of change which say nothing of what
the code does, and this script takes them out of both texts before it compares them:
  `?` after a value;  `May<X>` for `X` in a return type (`May` for none);  `Ok(..)` around a value, and `Ok(())`
  (with the semicolon that the value before it then takes);
  the imports of `May`.
What still differs is listed with -v: that is what a reader has to compare by hand. All of it is also counted by line:
a line of the original is "mechanical" if it differs only in those four kinds, else "other" (changed or gone).
"""
import difflib
import pathlib
import re
import sys

here = pathlib.Path(__file__).resolve().parent.parent
original = here.parents[2] / "antt" / "kernels" / "proved"
FOLDERS = {"kernel": "kernel/src", "store": "store/src", "driver": "src", "wide": "wide/src"}
TOKEN = re.compile(r'//[^\n]*|b?"(?:\\.|[^"\\])*"|b?\'(?:\\.|[^\'\\\n])\'|.', re.S)


def without_ok(text):
    """Takes `Ok(` and its `)` away, also over several lines."""
    tokens, out, stack, i = TOKEN.findall(text), [], [], 0
    while i < len(tokens):
        if tokens[i:i + 3] == ["O", "k", "("] and (i == 0 or not re.match(r"[\w:]", tokens[i - 1])):
            stack.append(True)
            i += 3
            continue
        t = tokens[i]
        i += 1
        if t == "(":
            stack.append(False)
        elif t == ")" and stack and stack.pop():
            continue
        out.append(t)
    return "".join(out)


def return_types(text):
    out, at = [], 0
    for m in re.finditer(r"(\s*)->\s*May\b(<)?", text):
        if m.start() < at:
            continue
        out.append(text[at:m.start()])
        at = m.end()
        if m.group(2):
            depth, j = 1, at
            while depth:
                depth += {"<": 1, ">": -1}.get(text[j], 0) if text[j - 1:j + 1] != "->" else 0
                j += 1
            out.append(m.group(1) + "-> " + text[at:j - 1])
            at = j
    return "".join(out) + text[at:]


def plain(text):
    """The text's lines, each with its number in `text`, with the four kinds taken out."""
    # (a refusal where the original panics: see `sure!` in kernel/lib.rs; counted apart, in the README)
    text = re.sub(r"(?<![\w_])sure!\(", "assert!(", text).replace("broken!()", "panic!()")
    text = re.sub(r"(?<=[\w)\]}])\?(?![\w'])", "", text)
    text = without_ok(return_types(text))
    text = re.sub(r"\breturn \(\);", "return;", text)
    out = []
    for n, line in enumerate(text.split("\n")):
        if re.fullmatch(r"\s*(\(\)|use (store|super)::May;)\s*", line):
            continue
        line = re.sub(r"\bMay, (Stop, )?|, May\b", "", line).rstrip()
        # (a unit value that now stands before `Ok(())` ends in a semicolon)
        out.append((n, line.rstrip(";")))
    return out


def differing(a, b):
    """Lines of `a` that are not in `b` as they stand, and the hunks."""
    hunks = [h for h in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if h[0] != "equal"]
    return sum(h[2] - h[1] for h in hunks), sum(h[4] - h[3] for h in hunks), hunks


def main():
    verbose = "-v" in sys.argv
    only = [a for a in sys.argv[1:] if a != "-v"]
    total = [0, 0, 0, 0]
    print(f"{'file':28}{'lines':>7}{'mechanical':>12}{'other':>7}{'added':>7}")
    for folder, source in FOLDERS.items():
        for path in sorted((here / folder).rglob("*.rs")):
            name = path.relative_to(here / folder)
            old = original / source / name
            label = f"{folder}/{name}"
            if not old.exists() or "tests" in name.stem or (only and label not in only):
                continue
            a, b = old.read_text().split("\n"), path.read_text().split("\n")
            changed = differing(a, b)[0]
            pa, pb = plain("\n".join(a)), plain("\n".join(b))
            ta, tb = [l for _, l in pa], [l for _, l in pb]
            other, added, hunks = differing(ta, tb)
            mechanical = max(changed - other, 0)
            row = [len(a) - 1, mechanical, other, added]
            total = [x + y for x, y in zip(total, row)]
            if mechanical or other or added:
                print(f"{label:28}" + "".join(f"{v:>{w}}" for v, w in zip(row, (7, 12, 7, 7))))
            if verbose:
                for _, i1, i2, j1, j2 in hunks:
                    print(f"  @@ {label} original {pa[i1][0] + 1 if i1 < len(pa) else len(a)}")
                    print("".join(f"  - {l}\n" for l in ta[i1:i2]) + "".join(f"  + {l}\n" for l in tb[j1:j2]), end="")
    print(f"{'all':28}" + "".join(f"{v:>{w}}" for v, w in zip(total, (7, 12, 7, 7))))


main()
