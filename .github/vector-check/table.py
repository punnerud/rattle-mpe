"""table.py LINUX WITHOUT WITH: the probe's answers side by side.

Fails unless every line has an answer in all three, every `claim` line is Linux's with the change, and some `claim`
line is not without it, and no line that was Linux's without the change has stopped being so. Other lines that differ
from Linux are listed, and don't fail.
"""

import sys


def read(path):
    return dict(line.split(": ", 1) for line in open(path).read().splitlines() if ": " in line)


linux, without, changed = (read(path) for path in sys.argv[1:4])
failed = not linux or set(linux) != set(without) or set(linux) != set(changed)
print("| call | Linux | without | with |\n|---|---|---|---|")
for name, answer in linux.items():
    print(f"| {name} | {answer} | {without.get(name)} | {changed.get(name)} |")
claims = [name for name in linux if name.startswith("claim")]
wrong = [name for name in claims if changed.get(name) != linux[name]]
worse = [name for name in linux if without.get(name) == linux[name] != changed.get(name)]
print(f"\nclaims: {len(claims)}; not Linux's with the change: {wrong}")
print(f"claims that were wrong without it: {[name for name in claims if without.get(name) != linux[name]]}")
print(f"Linux's without the change and not with it: {worse}")
print(f"still not Linux's with it: {[name for name in linux if changed.get(name) != linux[name]]}")
sys.exit(bool(failed or wrong or worse or all(without.get(name) == linux[name] for name in claims)))
