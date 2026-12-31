#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""The wire format between the compiler and antt-serve, made from functions.txt.

    generate.py list      functions.txt as compiler/antt/src/facade.rt has it now
    generate.py write     the encoder (Rattle) and the decoder (Rust)
    generate.py check     fails if a generated file differs from what `write` would make

A line of functions.txt is one function; its opcode is its place among them, from 0. The drop of each
opaque type comes after the functions, in the order of the types.
"""

import hashlib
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


# Functions whose result crosses whole: the client keeps it and answers the accessors itself, so they and the
# drops of these types are never sent.
WHOLE = ("Names", "Product", "Parsed", "Fingerprint", "Report", "Error")


def crosses(function):
    """Whether it is ever sent."""
    return not (function.arguments and opaque(function.arguments[0][1]) in WHOLE)


def version():
    """A sum of all that the two sides must agree on: the list and the sources of the server."""
    sources = [LIST, Path(__file__).resolve()]
    sources += sorted((COMPILER / "antt-facade" / "src").rglob("*.rs"))
    sources += [COMPILER / "antt-serve" / "src" / name for name in ("main.rs", "wire.rs")]
    sources += sorted((COMPILER.parent.parent / "antt" / "crates").rglob("*.rs"))
    total = hashlib.sha256()
    root = COMPILER.parent.parent
    for source in sources:
        data = source.read_bytes()
        total.update(f"{source.relative_to(root)} {len(data)}\n".encode())
        total.update(data)
    return total.hexdigest()


def encoder(types, functions):
    out = [HEADER, NOTE, "//!\n//! Each call: its opcode, its arguments, and the handle of an opaque result.\n"]
    out.append("//! Numbers are little-endian; a handle is 4 bytes; a text has its length in 4 bytes first.\n\n")
    out.append("ghost { from Rattle.antt.specs.Panics use AnttMayPanic };\n")
    out.append(f'\n/// The server must say the same.\npub const VERSION: &str = "{version()}";\n')
    out.append(RUNTIME)

    def one(name, opcode, arguments, result):
        parameters = ["out: &mut Out"]
        body, fixed = [], [f"{opcode}"]

        def number(value, width, local):
            names = [f"{local}{index}" for index in range(width)]
            body.append(f"    let [{', '.join(names)}] = {value}.to_le_bytes();")
            fixed.extend(names)

        def flush():
            if fixed:
                body.append(f"    out.put(&[{', '.join(fixed)}]);")
                fixed.clear()

        def data(value, local):
            number(f"length_of({value})", 4, local)
            flush()
            body.append(f"    out.put({value});")

        for index, (argument, kind) in enumerate(arguments):
            local = f"a{index}_"
            if kind == "&str":
                parameters.append(f"{argument}: &str")
                data(f"{argument}.as_bytes()", local)
            elif kind == "&[u8]":
                parameters.append(f"{argument}: &[u8]")
                data(argument, local)
            elif kind == "bool":
                parameters.append(f"{argument}: bool")
                fixed.append(f"u8::from({argument})")
            elif kind == "u32":
                parameters.append(f"{argument}: u32")
                number(argument, 4, local)
            elif kind == "u64":
                parameters.append(f"{argument}: u64")
                number(argument, 8, local)
            elif kind == "usize":
                parameters.append(f"{argument}: usize")
                number(f"({argument} as u64)", 8, local)
            elif opaque(kind) in types:
                parameters.append(f"{argument}: u32")
                number(argument, 4, local)
            else:
                raise SystemExit(f"{name}: no encoding of {kind}")
        if result and result in types and result not in WHOLE:
            parameters.append("result: u32")
            number("result", 4, "r")
        if name in ("add_parts", "drop_parts"):
            parameters.append("finished: u32")
            number("finished", 4, "f")
        flush()
        out.append(f"\npub fn {name}({', '.join(parameters)})\n    total_if {{ ⊤ }}\n    panics_only_if {{ AnttMayPanic }}\n{{\n")
        out.append("\n".join(body) + "\n}\n")

    for opcode, function in enumerate(functions):
        if crosses(function):
            one(function.name, opcode, function.arguments, function.result)
    for place, kind in enumerate(types):
        if kind not in WHOLE:
            one(f"drop_{kind.lower()}", len(functions) + place, [("handle", f"&mut {kind}")], None)
    return "".join(out)


RUNTIME = """
/// Calls as they will be sent. It writes only with `copy_from_slice`: `extend_from_slice` takes several times
/// as long in a build of the baseline.
#[derive(Drop)]
pub struct Out {
    bytes: Vec<u8>,
    at: usize,
}

impl Out {
    pub fn with_room(room: usize) -> Out
        total_if { ⊤ }
        panics_only_if { AnttMayPanic }
    {
        Out { bytes: vec![0; room], at: 0 }
    }

    pub fn len(&self) -> usize {
        self.at
    }

    pub fn clear(&mut self)
        total_if { ⊤ }
    {
        self.at = 0;
    }

    pub fn as_bytes(&self) -> &[u8]
        total_if { ⊤ }
        panics_only_if { AnttMayPanic }
    {
        &self.bytes[..self.at]
    }

    pub fn put(&mut self, more: &[u8])
        total_if { ⊤ }
        panics_only_if { AnttMayPanic }
    {
        let Some(end) = self.at.checked_add(more.len()) else {
            std::process::abort();
        };
        if end > self.bytes.len() {
            self.bytes.resize(end.saturating_mul(2), 0);
        }
        self.bytes[self.at..end].copy_from_slice(more);
        self.at = end;
    }
}

/// A text too long for its length aborts: the server must never read a part of it as the whole.
fn length_of(value: &[u8]) -> u32
    total_if { ⊤ }
    panics_only_if { AnttMayPanic }
{
    let Ok(length) = u32::try_from(value.len()) else {
        std::process::abort();
    };
    length
}
"""


def table(kind):
    return kind.lower() + "_table"


def decoder(types, functions):
    out = [HEADER, NOTE, "//!\n//! The bytes are untrusted: whatever doesn't read as a whole call is `Malformed`, and\n"]
    out.append("//! the server ends without an answer.\n\n")
    out.append("use super::antt_facade;\nuse super::wire::{Malformed, Reader, Shared, Table, Writer};\n\n")
    out.append("#[derive(Default)]\npub struct State {\n")
    for kind in types:
        if kind not in WHOLE and kind != "Parts":
            out.append(f"    {table(kind)}: Table<antt_facade::{kind}>,\n")
    out.append("}\n\n")
    out.append(f'pub const VERSION: &str = "{version()}";\n\n')
    out.append("/// Reads one call of one stream and makes it. Only `Parts` is shared between streams.\n")
    out.append("#[allow(clippy::too_many_lines)]\n")
    out.append("pub fn call(input: &mut Reader<'_>, state: &mut State, parts: &Shared, reply: &mut Writer) -> Result<(), Malformed> {\n")
    out.append("    match input.u8()? {\n")
    for opcode, function in enumerate(functions):
        if not crosses(function):
            continue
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
        silent = result in types and result not in WHOLE
        if function.name == "add_parts":
            body.append("let finished = input.u32()?;")
        if silent:
            body.append("let result = input.u32()?;")
        # What is taken is taken first, so that a borrow of the same table can follow.
        for index, (argument, kind) in enumerate(function.arguments):
            local = f"a{index}"
            if kind == "Parts":
                takes.append(f"let {local} = parts.take({local}, finished)?;")
            elif kind in types:
                takes.append(f"let {local} = state.{table(kind)}.take({local})?;")
        for index, (argument, kind) in enumerate(function.arguments):
            local = f"a{index}"
            if kind == "&Parts":
                takes.append(f"let shared{index} = parts.get({local})?;")
                values.append(f"&shared{index}")
            elif kind.startswith("&mut ") and opaque(kind) in types:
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
        elif result == "Parts":
            body.append(f"let made = {made};")
            body.append("parts.put(result, made)?;")
            body.append("// Answered, so that no other stream hears of it before it is there.")
            body.append("reply.bytes(&[]);")
        elif silent:
            body.append(f"let made = {made};")
            body.append(f"state.{table(result)}.put(result, made)?;")
        elif result in WHOLE:
            body.append(f"let made = {made};")
            body.append(f"reply.{result.lower()}(&made);")
        elif result == "&str":
            body.append(f"reply.bytes({made}.as_bytes());")
        elif result == "&[u8]":
            body.append(f"reply.bytes({made});")
        else:
            body.append(f"reply.{result}({made});")
        if function.name == "finish_part":
            body.append("drop(shared0);")
            body.append("parts.finished(a0_handle)?;")
            body = [line.replace("let a0 = input.u32()?;", "let a0_handle = input.u32()?;") for line in body]
            body = [line.replace("parts.get(a0)", "parts.get(a0_handle)") for line in body]
        out.append(f"        // {function.name}\n        {opcode} => {{\n")
        out.extend(f"            {line}\n" for line in body)
        out.append("        }\n")
    for place, kind in enumerate(types):
        if kind in WHOLE:
            continue
        out.append(f"        // drop_{kind.lower()}\n        {len(functions) + place} => {{\n")
        out.append("            let a0 = input.u32()?;\n")
        if kind == "Parts":
            out.append("            let finished = input.u32()?;\n")
            out.append("            drop(parts.take(a0, finished)?);\n        }\n")
        else:
            out.append(f"            drop(state.{table(kind)}.take(a0)?);\n        }}\n")
    out.append("        _ => return Err(Malformed),\n    }\n    Ok(())\n}\n")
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
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
