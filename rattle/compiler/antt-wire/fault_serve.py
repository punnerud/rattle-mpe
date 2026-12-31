#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""antt-serve with one fault, to see what the compiler does with it. Give this as ANTT_SERVE, with

    ANTT_REAL   the real antt-serve
    ANTT_FAULT  what goes wrong, `name` or `name:n`, where n counts answers from 1
    ANTT_COUNT  a file that gets one line for each answer: its number and length

gone: ends without a greeting.      version: greets with another version.   deaf: stops reading calls.
kill:n: the server is killed after n KiB of calls.                          mute:n: ends in place of answer n.
cut:n: ends halfway through answer n.   mark:n: answer n has a wrong mark.  stray:n: prints before answer n.
long:n: answer n has a byte more.       short:n: a byte less.               flag:n: its first byte is 2.
"""

import os
import subprocess
import sys
import threading
import time

MARK = bytes([0xA7, 0x77, 0x1E, 0x01])


def read_exactly(pipe, count):
    data = b""
    while len(data) < count:
        more = os.read(pipe, count - len(data))
        if not more:
            return None
        data += more
    return data


def write_all(pipe, data):
    while data:
        data = data[os.write(pipe, data) :]


def main():
    name, _, number = os.environ.get("ANTT_FAULT", "").partition(":")
    number = int(number or 1)
    if name == "gone":
        sys.exit(1)
    server = subprocess.Popen([os.environ["ANTT_REAL"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    to_server, from_server = server.stdin.fileno(), server.stdout.fileno()

    def end():
        server.kill()
        server.wait()
        os._exit(1)

    def forward():
        sent = 0
        while True:
            data = os.read(0, 65536)
            if not data:
                server.stdin.close()
                return
            try:
                write_all(to_server, data)
            except OSError:
                return
            sent += len(data)
            if name == "kill" and sent >= number * 1024:
                end()
            if name == "deaf":
                os.close(0)
                time.sleep(20)
                end()

    greeting = os.read(0, 4096)
    write_all(to_server, greeting)
    answer = read_exactly(from_server, len(b"antt-wire 1 ") + 64)
    if answer is None:
        end()
    if name == "version":
        answer = answer[:-1] + (b"0" if answer[-1:] != b"0" else b"1")
    if name == "deaf":
        os.close(0)
        write_all(1, answer)
        time.sleep(20)
        end()
    write_all(1, answer)
    threading.Thread(target=forward, daemon=True).start()

    count = 0
    while True:
        head = read_exactly(from_server, 8)
        if head is None:
            break
        length = int.from_bytes(head[4:], "little")
        body = read_exactly(from_server, length)
        if body is None:
            break
        count += 1
        if "ANTT_COUNT" in os.environ:
            with open(os.environ["ANTT_COUNT"], "a") as log:
                log.write(f"{count} {length} {body[:1].hex()}\n")
        if count == number:
            if name == "mute":
                end()
            if name == "cut":
                write_all(1, head + body[: length // 2])
                end()
            if name == "mark":
                head = b"\0" + head[1:]
            if name == "stray":
                write_all(1, b"a stray line\n")
            if name == "long":
                body += b"\0"
            if name == "short":
                body = body[:-1]
            if name == "flag":
                body = b"\2" + body[1:]
            head = head[:4] + len(body).to_bytes(4, "little")
        try:
            write_all(1, head + body)
        except OSError:
            end()
    sys.exit(server.wait())


if __name__ == "__main__":
    main()
