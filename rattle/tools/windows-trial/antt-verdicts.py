#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""antt-verdicts.py ANTT ROOT OUT: what this `antt` says of the same files on every system, to be compared between them.

ROOT has `antt/` and `rattle/`. OUT gets one file for each folder that is checked, and one for the kernel-format
fixtures, which are checked one by one: each run's exit status and all that it said, refusals too. Times are taken out
and `\\` is written `/`, so that two systems' files can be the same bytes. EXPERIMENTAL."""
import concurrent.futures, pathlib, re, subprocess, sys

FOLDERS = ["antt/lib", "antt/lib/native", "rattle/tools/arm64-model-cases", "antt/fixtures/surface/accept",
           "antt/fixtures/surface/reject"]
ONE_BY_ONE = ["antt/fixtures/accept", "antt/fixtures/reject"]

antt, root, out = (pathlib.Path(word).resolve() for word in sys.argv[1:4])
out.mkdir(parents=True, exist_ok=True)


def check(target):
    try:
        done = subprocess.run([str(antt), "check", "--no-cache", target], cwd=root, capture_output=True, timeout=900)
    except subprocess.TimeoutExpired:
        return "did not end\n", ""
    said = (done.stdout + done.stderr).decode(errors="replace").replace("\r\n", "\n").replace("\\", "/")
    said = re.sub(r"\bin \d+\.\d+ s\b", "in T s", said)
    last = said.rstrip("\n").rsplit("\n", 1)[-1][:300]
    return f"exit {done.returncode % 2**32:#x}\n{said}", f"exit {done.returncode % 2**32:#x}: {last}"


for folder in FOLDERS:
    text, last = check(folder)
    (out / (folder.replace("/", "-") + ".txt")).write_bytes(text.encode())
    print(f"{folder}: {last}", flush=True)

files = sorted(path.relative_to(root).as_posix() for folder in ONE_BY_ONE for path in (root / folder).rglob("*.antt"))
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    answers = list(pool.map(check, files))
(out / "fixtures.txt").write_bytes("".join(f"== {name}\n{text}" for name, (text, _) in zip(files, answers)).encode())
statuses = [text.split("\n", 1)[0] for text, _ in answers]
print(f"{len(files)} fixtures one by one: " + ", ".join(f"{statuses.count(s)} {s}" for s in sorted(set(statuses))))
