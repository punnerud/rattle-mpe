#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""The wire format between the compiler and antt-serve, made from functions.txt.

    generate.py list      functions.txt as compiler/antt/src/facade.rt has it now
    generate.py write     the encoder (Rattle) and the decoder (Rust)
    generate.py check     fails if a generated file differs from what `write` would make
    generate.py dummy OUT a facade of the same names that does nothing, to time the decoder

A line of functions.txt is one function; its opcode is its place among them, from 0. The drop of each
opaque type comes after the functions, in the order of the types.
"""

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMPILER = HERE.parent
FACADE = COMPILER / "antt" / "src" / "facade.rt"
LIST = HERE / "functions.txt"
ENCODER = COMPILER / "antt" / "src" / "wire.rt"
DECODER = COMPILER / "antt-serve" / "src" / "decode.rs"

SCALARS = {"u32": 4, "u64": 8, "usize": 8, "bool": 1}


class Function:
    def __init__(self, name, rust, arguments, result):
        self.name = name  # in facade.rt
        self.rust = rust  # in antt_facade
        self.arguments = arguments  # [(name, type)]
        self.result = result  # a type or None

    def line(self):
        arguments = ", ".join(f"{name}: {kind}" for name, kind in self.arguments)
        result = f" -> {self.result}" if self.result else ""
        reply = "answers" if answers(self.result) else "silent"
        return f"{reply} {self.name} = {self.rust}({arguments}){result}"


def answers(result):
    """An opaque result needs no reply: the client numbers the handles."""
    return result is not None and (result in SCALARS or result.startswith("&"))


def split_arguments(text):
    return [part.strip() for part in text.split(",") if part.strip()]


def read_facade(source):
    """The types and functions that facade.rt imports."""
    source = re.sub(r"//[^\n]*", "", source)
    start = source.index("unsafe extern \"Rust\" {")
    end = source.index("\n}", start)
    block = source[start:end]
    types = re.findall(r"pub type (\w+)\b", block)
    functions = []
    pattern = re.compile(
        r"(?:#\[rust_name = \"([^\"]+)\"\]\s*)?pub safe fn (\w+)\s*\((.*?)\)\s*(?:->\s*([^\n{]+?))?\s*(?=total_if)",
        re.S,
    )
    for rust, name, arguments, result in pattern.findall(block):
        pairs = []
        for argument in split_arguments(arguments):
            left, kind = argument.split(":", 1)
            pairs.append((left.strip(), kind.strip()))
        functions.append(Function(name, rust or name, pairs, result.strip() or None))
    declared = len(re.findall(r"\bfn\s", block))
    if declared != len(functions):
        raise SystemExit(f"facade.rt declares {declared} functions, {len(functions)} were read")
    drops = re.findall(r"unsafe impl Drop for (\w+)", source)
    if drops != types:
        raise SystemExit("facade.rt: each type has one `unsafe impl Drop`, in the order of the types")
    return types, functions


def listed(types, functions):
    lines = [f"type {name}" for name in types]
    lines += [function.line() for function in functions]
    return "\n".join(lines) + "\n"


def read_list(text):
    types, functions = [], []
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        if line.startswith("type "):
            types.append(line.split()[1])
            continue
        match = re.fullmatch(r"(answers|silent) (\w+) = ([\w:]+)\((.*)\)(?: -> (.+))?", line)
        if not match:
            raise SystemExit(f"functions.txt: {line!r}")
        reply, name, rust, arguments, result = match.groups()
        pairs = [tuple(part.split(": ", 1)) for part in split_arguments(arguments)]
        function = Function(name, rust, pairs, result)
        if answers(result) != (reply == "answers"):
            raise SystemExit(f"functions.txt: {name} is marked {reply}")
        functions.append(function)
    if len(types) + len(functions) > 256:
        raise SystemExit("more opcodes than a byte holds")
    return types, functions


def opaque(kind):
    return kind.removeprefix("&mut ").removeprefix("&")


HEADER = "// Copyright 2026 Anthropic PBC\n// SPDX-License-Identifier: Apache-2.0\n\n"
NOTE = "//! Made by compiler/antt-wire/generate.py from functions.txt. Don't edit it.\n"


def encoder(types, functions):
    out = [HEADER, NOTE, "//!\n//! Each call: its opcode, its arguments, and the handle of an opaque result.\n"]
    out.append("//! Numbers are little-endian; a handle is 4 bytes; a text has its length in 4 bytes first.\n\n")
    out.append("ghost { from Rattle.antt.specs.Panics use AnttMayPanic };\n")
    out.append("""
fn put_u8(out: &mut Vec<u8>, value: u8)
    total_if { ⊤ }
    panics_only_if { AnttMayPanic }
{
    out.push(value);
}

fn put_u32(out: &mut Vec<u8>, value: u32)
    total_if { ⊤ }
    panics_only_if { AnttMayPanic }
{
    out.extend_from_slice(&value.to_le_bytes());
}

fn put_u64(out: &mut Vec<u8>, value: u64)
    total_if { ⊤ }
    panics_only_if { AnttMayPanic }
{
    out.extend_from_slice(&value.to_le_bytes());
}

/// A text too long for its length aborts: the server must never read a part of it as the whole.
fn put_bytes(out: &mut Vec<u8>, value: &[u8])
    total_if { ⊤ }
    panics_only_if { AnttMayPanic }
{
    let Ok(length) = u32::try_from(value.len()) else {
        std::process::abort();
    };
    put_u32(out, length);
    out.extend_from_slice(value);
}
""")

    def one(name, opcode, arguments, result):
        parameters = ["out: &mut Vec<u8>"]
        body = [f"    put_u8(out, {opcode});"]
        for argument, kind in arguments:
            if kind == "&str":
                parameters.append(f"{argument}: &str")
                body.append(f"    put_bytes(out, {argument}.as_bytes());")
            elif kind == "&[u8]":
                parameters.append(f"{argument}: &[u8]")
                body.append(f"    put_bytes(out, {argument});")
            elif kind == "bool":
                parameters.append(f"{argument}: bool")
                body.append(f"    put_u8(out, u8::from({argument}));")
            elif kind == "u32":
                parameters.append(f"{argument}: u32")
                body.append(f"    put_u32(out, {argument});")
            elif kind == "u64":
                parameters.append(f"{argument}: u64")
                body.append(f"    put_u64(out, {argument});")
            elif kind == "usize":
                parameters.append(f"{argument}: usize")
                body.append(f"    put_u64(out, {argument} as u64);")
            elif opaque(kind) in types:
                parameters.append(f"{argument}: u32")
                body.append(f"    put_u32(out, {argument});")
            else:
                raise SystemExit(f"{name}: no encoding of {kind}")
        if result and not answers(result):
            if result not in types:
                raise SystemExit(f"{name}: no encoding of the result {result}")
            parameters.append("result: u32")
            body.append("    put_u32(out, result);")
        out.append(f"\npub fn {name}({', '.join(parameters)})\n    total_if {{ ⊤ }}\n    panics_only_if {{ AnttMayPanic }}\n{{\n")
        out.append("\n".join(body) + "\n}\n")

    for opcode, function in enumerate(functions):
        one(function.name, opcode, function.arguments, function.result)
    for place, kind in enumerate(types):
        one(f"drop_{kind.lower()}", len(functions) + place, [("handle", f"&mut {kind}")], None)
    return "".join(out)


def table(kind):
    return kind.lower() + "_table"


def decoder(types, functions):
    out = [HEADER, NOTE, "//!\n//! The bytes are untrusted: whatever doesn't read as a whole call is `Malformed`, and\n"]
    out.append("//! the server ends without an answer.\n\n")
    out.append("use super::antt_facade;\nuse super::wire::{Malformed, Reader, Table, Writer};\n\n")
    out.append("#[derive(Default)]\npub struct State {\n")
    for kind in types:
        out.append(f"    {table(kind)}: Table<antt_facade::{kind}>,\n")
    out.append("}\n\n")
    out.append("/// Reads one call and makes it.\n")
    out.append("#[allow(clippy::too_many_lines)]\n")
    out.append("pub fn call(input: &mut Reader<'_>, state: &mut State, reply: &mut Writer) -> Result<(), Malformed> {\n")
    out.append("    match input.u8()? {\n")
    for opcode, function in enumerate(functions):
        body, values, takes = [], [], []
        for index, (argument, kind) in enumerate(function.arguments):
            local = f"a{index}"
            if kind == "&str":
                body.append(f"let {local} = input.text()?;")
            elif kind == "&[u8]":
                body.append(f"let {local} = input.bytes()?;")
            elif kind in SCALARS:
                body.append(f"let {local} = input.{kind}()?;")
            else:
                body.append(f"let {local} = input.u32()?;")
        result = function.result
        silent = result is not None and not answers(result)
        if silent:
            body.append("let result = input.u32()?;")
        # What is taken is taken first, so that a borrow of the same table can follow.
        for index, (argument, kind) in enumerate(function.arguments):
            local = f"a{index}"
            if kind in types:
                takes.append(f"let {local} = state.{table(kind)}.take({local})?;")
        for index, (argument, kind) in enumerate(function.arguments):
            local = f"a{index}"
            if kind.startswith("&mut ") and opaque(kind) in types:
                values.append(f"state.{table(opaque(kind))}.get_mut({local})?")
            elif kind.startswith("&") and opaque(kind) in types:
                values.append(f"state.{table(opaque(kind))}.get({local})?")
            else:
                values.append(local)
        body += takes
        rust = "antt_facade::" + function.rust
        made = f"{rust}({', '.join(values)})"
        if result is None:
            body.append(f"{made};")
        elif silent:
            body.append(f"let made = {made};")
            body.append(f"state.{table(result)}.put(result, made)?;")
        elif result == "&str":
            body.append(f"reply.bytes({made}.as_bytes());")
        elif result == "&[u8]":
            body.append(f"reply.bytes({made});")
        else:
            body.append(f"reply.{result}({made});")
        out.append(f"        // {function.name}\n        {opcode} => {{\n")
        out.extend(f"            {line}\n" for line in body)
        out.append("        }\n")
    for place, kind in enumerate(types):
        out.append(f"        // drop_{kind.lower()}\n        {len(functions) + place} => {{\n")
        out.append("            let a0 = input.u32()?;\n")
        out.append(f"            drop(state.{table(kind)}.take(a0)?);\n        }}\n")
    out.append("        _ => return Err(Malformed),\n    }\n    Ok(())\n}\n")
    return "".join(out)


def dummy(types, functions):
    """The facade's names with bodies that do nothing."""
    out = [HEADER, NOTE, "#![allow(non_snake_case, unused_variables, clippy::all)]\n", "use std::hint::black_box;\n\n"]
    out.append("".join(f"pub struct {kind};\n" for kind in types))
    methods, free = {}, []
    for function in functions:
        owner, _, name = function.rust.rpartition("::")
        parameters = [f"{argument}: {kind}" for argument, kind in function.arguments]
        result, body = function.result, []
        body.append("black_box((" + "".join(f"&{a}, " for a, _ in function.arguments) + "));")
        if result in types:
            body.append(result)
        elif result == "&str":
            result, _ = "&'static str", body.append('""')
        elif result == "&[u8]":
            result, _ = "&'static [u8]", body.append("&[]")
        elif result == "bool":
            body.append("false")
        elif result:
            body.append("0")
        arrow = f" -> {result}" if result else ""
        text = f"pub fn {name}({', '.join(parameters)}){arrow} {{ {' '.join(body)} }}\n"
        if owner:
            methods.setdefault(owner, []).append(text)
        else:
            free.append(text)
    for owner, texts in methods.items():
        out.append(f"impl {owner} {{\n" + "".join("    " + t for t in texts) + "}\n")
    out += free
    return "".join(out)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "list":
        sys.stdout.write(listed(*read_facade(FACADE.read_text())))
        return
    types, functions = read_list(LIST.read_text())
    made = {ENCODER: encoder(types, functions), DECODER: decoder(types, functions)}
    if what == "write":
        for path, text in made.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
    elif what == "check":
        stale = [str(p.relative_to(COMPILER)) for p, text in made.items() if not p.exists() or p.read_text() != text]
        if stale:
            raise SystemExit("not what generate.py write makes: " + ", ".join(stale))
    elif what == "dummy":
        Path(sys.argv[2]).write_text(dummy(types, functions))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
