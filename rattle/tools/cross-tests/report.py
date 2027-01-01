# SPDX-License-Identifier: Apache-2.0
"""Put the results of run.py side by side: report.py OUT FOLDER... reads every results.jsonl below the folders, and
writes OUT/results.tsv (one row per check) and OUT/summary.md."""
import collections
import csv
import json
from pathlib import Path
import re
import sys

SHARDS = 3
# What a compiler says of a name that its library or its dialect lacks.
LIBRARY = re.compile(r"cannot find|can't find|unresolved|no (method|field|function|item|associated|variant)|not found|"
                     r"unknown (name|target|attribute)|is private|no such|doesn't (support|have)|not a test crate or the standard|"
                     r"which is no rattle crate|isn't (in|a)|not in scope", re.I)
TITLES = {
    "run": "Differences: one side passes, the other fails when it runs",
    "both-differ": "Both fail when they run, but not alike",
    "compile": "Only one side compiles (not a library message)",
    "library": "Only one side compiles, with a message that suggests a library or dialect difference",
    "harness": "The runner itself failed on a side",
    "one-side": "Not run on one side",
    "missing": "No result on a side: its job did not finish",
    "both-fail": "Both fail alike",
    "neither": "Not run on either side",
    "agree": "Both pass",
}


def kind_of(ours, theirs):
    if not ours or not theirs:
        return "missing"
    pair = (ours["result"], theirs["result"])
    if pair == ("ok", "ok"):
        return "agree"
    if pair == ("skip", "skip"):
        return "neither"
    if "skip" in pair:
        other = theirs if ours["result"] == "skip" else ours
        skipped = ours if ours["result"] == "skip" else theirs
        return "library" if other["result"] == "ok" and LIBRARY.search(skipped["note"]) else "one-side"
    failed = [it for it in (ours, theirs) if it["result"] == "FAIL"]
    if any(it["stage"] == "harness" for it in failed):
        return "harness"
    if len(failed) == 1:
        if failed[0]["stage"] == "run":
            return "run"
        return "library" if LIBRARY.search(failed[0]["note"]) else "compile"
    if ours["stage"] != theirs["stage"] or ours["seen"] != theirs["seen"]:
        return "both-differ"
    return "both-fail"


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    rows, done = {}, set()
    for folder in sys.argv[2:]:
        for file in Path(folder).rglob("results.jsonl"):
            for line in file.read_text().splitlines():
                it = json.loads(line)
                if it.get("done"):
                    done.add((it["set"], it["side"], it["shard"]))
                else:
                    rows.setdefault((it["set"], it["name"]), {})[it["side"]] = it
    unfinished = [f"{s} tests, {c} compiler, part {n}/{SHARDS}" for s in ("ours", "theirs") for c in ("ours", "theirs")
                  for n in range(SHARDS) if (s, c, f"{n}/{SHARDS}") not in done]
    table = [(kind_of(sides.get("ours"), sides.get("theirs")), key, sides) for key, sides in sorted(rows.items())]
    with (out / "results.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["tests", "check", "verdict", "ours", "ours_stage", "theirs", "theirs_stage", "excuse", "ours_note", "theirs_note"])
        for kind, (tests, name), sides in table:
            ours, theirs = (sides.get(it) or {"result": "none", "stage": "", "note": "", "excuse": ""} for it in ("ours", "theirs"))
            flat = lambda text: " ".join(text.split())[:600]
            writer.writerow([tests, name, kind, ours["result"], ours["stage"], theirs["result"], theirs["stage"],
                             ours["excuse"] or theirs["excuse"], flat(ours["note"]), flat(theirs["note"])])
    said = ["# Cross tests", ""]
    if unfinished:
        said += ["**Unfinished:** " + "; ".join(unfinished), ""]
    counts = collections.Counter((kind, tests) for kind, (tests, _), _ in table)
    said += ["| Verdict | our tests | their tests |", "| --- | ---: | ---: |"]
    said += [f"| {title} | {counts[kind, 'ours']} | {counts[kind, 'theirs']} |" for kind, title in TITLES.items()]
    for kind, title in TITLES.items():
        found = [(key, sides) for k, key, sides in table if k == kind]
        if kind in ("agree", "neither") or not found:
            continue
        said += ["", f"## {title}: {len(found)}", ""]
        for (tests, name), sides in found[:150]:
            parts = []
            for side in ("ours", "theirs"):
                it = sides.get(side)
                if it and it["result"] != "ok":
                    excuse = f" (their exceptions.json: {it['excuse']})" if it["excuse"] and side == "theirs" else ""
                    parts.append(f"{side} {it['result']} at {it['stage']}: {' '.join(it['note'].split())[:200]}{excuse}")
                else:
                    parts.append(f"{side} {it['result'] if it else 'none'}")
            said.append(f"- `{name}` ({tests} tests): " + " / ".join(parts).replace("|", "\\|"))
        if len(found) > 150:
            said.append(f"- and {len(found) - 150} more, in results.tsv")
    (out / "summary.md").write_text("\n".join(said) + "\n")
    return int(bool(unfinished) or not rows)


if __name__ == "__main__":
    sys.exit(main())
