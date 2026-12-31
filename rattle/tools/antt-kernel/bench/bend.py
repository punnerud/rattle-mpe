# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""bend.py LIST OUT COUNT [SEED]: COUNT record files (replay.rs) into OUT, each a file of LIST with one frame of an item
bent. Seeded (20261230 if not said), so the same words give the same files. The answers in them are stale: the Rust replay writes its own."""
import pathlib, random, struct, sys


def records(b):
    at = 0
    while at < len(b):
        door, floor, n = struct.unpack_from('<IQI', b, at)
        at += 16
        frame = b[at:at + n]
        at += n
        whole = b[at]
        m, = struct.unpack_from('<I', b, at + 1)
        at += 5
        yield [door, floor, frame, whole, b[at:at + m]]
        at += m


def pack(door, floor, frame, whole, answer):
    return (struct.pack('<IQI', door, floor, len(frame)) + frame + bytes([whole]) +
            struct.pack('<I', len(answer)) + answer)


def body(frame):
    """Where the parts begin: after the two limits."""
    at = 0
    for _ in range(2):
        while frame[at] >= 128:
            at += 1
        at += 1
    return at


def bend(frame, rng):
    b, start = bytearray(frame), body(frame)
    at = rng.randrange(start, len(b))
    how = rng.choice(['up', 'up', 'down', 'down', 'bit', 'byte', 'cut', 'swap', 'twice'])
    if how == 'up':
        b[at] = (b[at] + 1) % 256
    elif how == 'down':
        b[at] = (b[at] - 1) % 256
    elif how == 'bit':
        b[at] ^= 1 << rng.randrange(8)
    elif how == 'byte':
        b[at] = rng.randrange(64)
    elif how == 'cut':
        del b[len(b) - rng.randrange(1, min(9, len(b) - start + 1)):]
    elif how == 'swap':
        other = rng.randrange(start, len(b))
        b[at], b[other] = b[other], b[at]
    return how, bytes(b)


names = pathlib.Path(sys.argv[1]).read_text().split()
out, count = pathlib.Path(sys.argv[2]), int(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
rng, told = random.Random(int(sys.argv[4]) if len(sys.argv) > 4 else 20261230), []
for i in range(count):
    name = names[rng.randrange(len(names))]
    all_records = list(records(pathlib.Path(name).read_bytes()))
    # (the frames of items: not the ones that are told with no limit at all)
    items = [k for k, r in enumerate(all_records) if not r[2].startswith(b'\xff' * 9)]
    # (the last kernel's own items are the file's; earlier ones are the same in every run)
    last = max(r[0] >> 20 for r in all_records)
    items = [k for k in items if all_records[k][0] >> 20 == last] or items
    k = rng.choice(items)
    how, all_records[k][2] = bend(all_records[k][2], rng)
    if how == 'twice':
        all_records.insert(k, list(all_records[k]))
    (out / f'{i:05}.bin').write_bytes(b''.join(pack(*r) for r in all_records))
    told.append(f'{i:05}\t{pathlib.Path(name).name}\t{k}\t{how}\n')
(out / 'bent.tsv').write_text(''.join(told))
