# SPDX-License-Identifier: Apache-2.0
"""Put the shards' verdicts together and say what failed or never ran.

    merge.py OUT SHARD...

Each SHARD is a folder with a verdicts.tsv, a scripts.tsv or both. Writes OUT/verdicts.tsv and OUT/scripts.tsv,
prints a summary in Markdown, and exits 1 if a test failed or a selected one has no verdict, since a shard
that was cancelled or ran out of time must not look like a pass.
"""
import collections
import csv
from pathlib import Path
import sys

HEADER = ["suite", "label", "rule", "variant", "status", "detail"]


def read(path):
    if not path.exists():
        return []
    with path.open(newline="") as stream:
        return [r for r in csv.reader(stream, delimiter="\t") if r and r[0] != "suite"]


def main():
    out, shards = Path(sys.argv[1]), [Path(p) for p in sys.argv[2:]]
    out.mkdir(parents=True, exist_ok=True)
    found = {}
    for shard in shards:
        for r in read(shard / "verdicts.tsv"):
            if tuple(r[:4]) not in found or r[5] != "not selected":
                found[tuple(r[:4])] = r
    scripts = [r for shard in shards for r in read(shard / "scripts.tsv")]
    with (out / "verdicts.tsv").open("w", newline="") as stream:
        csv.writer(stream, delimiter="\t", lineterminator="\n").writerows([HEADER, *found.values()])
    with (out / "scripts.tsv").open("w", newline="") as stream:
        csv.writer(stream, delimiter="\t", lineterminator="\n").writerows(scripts)
    last = dict(found) | {tuple(r[:4]): r for r in scripts}
    counts = collections.defaultdict(collections.Counter)
    for r in last.values():
        counts[r[0]][r[4]] += 1
        counts["Total"][r[4]] += 1
    print("| Suite | Pass | Fail | Skip | Unrun |\n| --- | ---: | ---: | ---: | ---: |")
    for suite in sorted(counts, key=lambda s: (s == "Total", s)):
        print("|", suite, "|", " | ".join(str(counts[suite][s]) for s in ("pass", "fail", "skip", "unrun")), "|")
    failed = [r for r in last.values() if r[4] == "fail"]
    # A logic_test row stays "see scripts.py" until scripts.py has run it.
    missing = [r for r in last.values() if r[4] == "unrun" and r[5] in ("not selected", "see scripts.py")]
    for title, rows in (("Failed", failed), ("No verdict: the job that had it did not finish", missing)):
        if rows:
            print(f"\n## {title}: {len(rows)}\n")
            for r in sorted(rows)[:300]:
                print(f"- `{r[1]}` ({r[3]}): {r[5][:200]}")
    return int(bool(failed or missing) or not found)


if __name__ == "__main__":
    sys.exit(main())
