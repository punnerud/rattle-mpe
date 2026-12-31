#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""antt-serve, spoken to from here: ANTT_SERVE names the built program.

Everything that goes wrong has to end it with a status that isn't 0, and no answer that reads as a pass.
"""

import os
import struct
import subprocess
import tempfile
import time
import unittest

import generate

TYPES, FUNCTIONS = generate.read_list(generate.LIST.read_text())
OPCODE = {function.name: number for number, function in enumerate(FUNCTIONS)}
OPCODE |= {f"drop_{kind.lower()}": len(FUNCTIONS) + place for place, kind in enumerate(TYPES)}
GREETING = b"antt-wire 1 " + generate.version().encode()
MARK = bytes([0xA7, 0x77, 0x1E, 0x01])


def u32(value):
    return struct.pack("<I", value)


def u64(value):
    return struct.pack("<Q", value)


def data(value):
    value = value.encode() if isinstance(value, str) else value
    return u32(len(value)) + value


def call(name, *fields):
    return bytes([OPCODE[name]]) + b"".join(fields)


class Server:
    def __init__(self, greeting=GREETING):
        self.process = subprocess.Popen(
            [os.environ["ANTT_SERVE"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        self.send(greeting)

    def send(self, data_):
        self.process.stdin.write(data_)
        self.process.stdin.flush()

    def frame(self, stream, *calls):
        body = b"".join(calls)
        self.send(u32(stream) + u32(len(body)) + body)

    def answer(self):
        head = self.process.stdout.read(8)
        if len(head) < 8 or head[:4] != MARK:
            return None
        length = struct.unpack("<I", head[4:])[0]
        value = self.process.stdout.read(length)
        return value if len(value) == length else None

    def end(self):
        """Closes its input and gives its status and what else it wrote."""
        try:
            self.process.stdin.close()
        except BrokenPipeError:
            pass
        rest = self.process.stdout.read()
        status = self.process.wait(timeout=60)
        self.process.stdout.close()
        self.process.stderr.close()
        return status, rest


def check(server, text, cache):
    """A project of one library of one file, checked. Gives the report's bytes."""
    server.frame(
        0,
        call("new_project", u32(1)),
        call("new_files", u32(2)),
        call("add_file", u32(2), data("Lib.antt"), data(text), u32(7)),
        call("new_path", u32(3)),
        call("push_name", u32(3), data("Small")),
        call("add_files", u32(1), u32(3), u32(2)),
        call("check", u32(1), data(cache), u64(1)),
    )
    return server.answer()


class Serve(unittest.TestCase):
    def setUp(self):
        self.assertEqual(generate.LIST.read_text().count("\ntype "), 16)

    def greeted(self):
        server = Server()
        self.assertEqual(server.process.stdout.read(len(GREETING)), GREETING)
        return server

    def refused(self, server):
        status, rest = server.end()
        self.assertNotEqual(status, 0)
        self.assertEqual(rest, b"")
        return status

    def test_a_clean_end(self):
        server = self.greeted()
        self.assertEqual(server.end(), (0, b""))

    def test_another_version(self):
        server = Server(GREETING[:-1] + (b"0" if GREETING[-1:] != b"0" else b"1"))
        status, rest = server.end()
        self.assertEqual((status, rest), (73, GREETING))

    def test_a_sound_library_passes_and_a_wrong_one_is_refused(self):
        with tempfile.TemporaryDirectory() as cache:
            server = self.greeted()
            report = check(server, "pub from Prim.Native.Nat use ℕ\n", cache)
            self.assertEqual(report[0], 1, report[1:])
            self.assertEqual(server.end()[0], 0)
            server = self.greeted()
            report = check(server, "pub from Prim.Native.Nat use no_such_name\n", cache)
            self.assertEqual(report[0], 0)
            self.assertGreater(len(report), 5)
            self.assertEqual(server.end()[0], 0)

    def test_an_unknown_opcode(self):
        server = self.greeted()
        server.frame(0, bytes([255]))
        self.assertEqual(self.refused(server), 70)

    def test_a_handle_that_is_not_there(self):
        server = self.greeted()
        server.frame(0, call("push_name", u32(9), data("x")))
        self.assertEqual(self.refused(server), 70)

    def test_a_handle_given_twice(self):
        server = self.greeted()
        server.frame(0, call("new_path", u32(1)), call("new_path", u32(1)))
        self.assertEqual(self.refused(server), 70)

    def test_a_handle_of_another_stream(self):
        server = self.greeted()
        server.frame(0, call("new_path", u32(1)))
        server.frame(1, call("push_name", u32(1), data("x")))
        self.assertEqual(self.refused(server), 70)

    def test_a_call_cut_short(self):
        server = self.greeted()
        server.frame(0, call("new_path", u32(1))[:3])
        self.assertEqual(self.refused(server), 70)

    def test_a_text_that_is_not_utf8(self):
        server = self.greeted()
        server.frame(0, call("new_path", u32(1)), call("push_name", u32(1), data(b"\xff")))
        self.assertEqual(self.refused(server), 70)

    def test_a_frame_cut_short(self):
        server = self.greeted()
        server.send(u32(0) + u32(100) + call("new_path", u32(1)))
        self.assertEqual(self.refused(server), 71)

    def test_a_header_cut_short(self):
        server = self.greeted()
        server.send(u32(0))
        self.assertEqual(self.refused(server), 71)

    def test_the_server_dies_in_the_middle(self):
        with tempfile.TemporaryDirectory() as cache:
            server = self.greeted()
            server.frame(0, call("new_project", u32(1)))
            server.process.kill()
            server.process.wait()
            self.assertEqual(server.process.stdout.read(), b"")
            server.process.stdout.close()
            server.process.stderr.close()
            try:
                server.process.stdin.close()
            except BrokenPipeError:
                pass

    # Parts: the one handle that two streams use.
    def module_and_parts(self, server):
        server.frame(0, call("new_module", u32(1)), call("parts_of", u32(1), u64(1), u32(2)))
        self.assertEqual(server.answer(), b"")

    def test_parts_across_streams(self):
        server = self.greeted()
        self.module_and_parts(server)
        # Stream 0 adds the parts before stream 1 has sent its own: it waits for it.
        server.frame(0, call("add_parts", u32(2), u32(1), u32(0), u32(1)))
        time.sleep(0.2)
        server.frame(1, call("begin_part", u32(2), u32(3)))
        server.frame(1, call("finish_part", u32(2), u64(0), u32(3), u32(0)))
        server.frame(0, call("drop_module", u32(1)))
        self.assertEqual(server.end(), (0, b""))

    def test_parts_before_they_are_there(self):
        """The race that the answer to `parts_of` prevents: without it, either order can happen."""
        server = self.greeted()
        server.frame(1, call("begin_part", u32(2), u32(3)))
        server.frame(0, call("new_module", u32(1)), call("parts_of", u32(1), u64(1), u32(2)))
        status, rest = server.end()
        self.assertEqual(status, 70)

    def test_parts_raced_many_times(self):
        server = self.greeted()
        server.frame(0, call("new_module", u32(1)))
        for round_ in range(200):
            parts, first, second = 10 + 3 * round_, 11 + 3 * round_, 12 + 3 * round_
            server.frame(0, call("parts_of", u32(1), u64(2), u32(parts)))
            self.assertEqual(server.answer(), b"")
            for stream, part, position in ((1, first, 0), (2, second, 1)):
                server.frame(
                    stream,
                    call("begin_part", u32(parts), u32(part)),
                    call("finish_part", u32(parts), u64(position), u32(part), u32(0)),
                )
            server.frame(0, call("add_parts", u32(parts), u32(1), u32(0), u32(2)))
        self.assertEqual(server.end(), (0, b""))


if __name__ == "__main__":
    unittest.main()
