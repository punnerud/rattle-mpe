#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""compiler/antt/src/client.rt, the facade of a compiler whose antt is a process, made from functions.txt.

    generate_client.py write     writes it
    generate_client.py check     fails if it differs from what `write` would make

It is apart from generate.py, so that a change of the client alone doesn't make a built server another version.
"""

import sys

import generate

CLIENT = generate.COMPILER / "antt" / "src" / "client.rt"

# Kept in the client until a call uses them; they are calls that make them.
VALUES = ("Path", "Term", "Level", "Levels", "Signature")

HEAD = generate.HEADER + """//! Made by compiler/antt-wire/generate_client.py from functions.txt. Don't edit it.
//!
//! The facade of a compiler built with `--antt-process`: the signatures and contracts of `facade.rt`, which
//! here are claimed of code that isn't proved. In this build `facade.rt` is replaced by this file.
//!
//! A `Path`, `Term`, `Level`, `Levels` or `Signature` is the calls that make it; they go to the stream of the
//! value that uses it. The others are in the server, and here is their handle. An answered value is here whole.

ghost { from Rattle.antt.specs.Panics use AnttMayPanic };

use crate::conn::{self, Answer, Stream};
use crate::wire::{self, Out};
use std::sync::Arc;
use std::sync::atomic::AtomicU32;
use std::sync::atomic::Ordering::SeqCst;
"""

# What isn't the same for every function.
TYPES = """
pub struct Packer {
    handle: u32,
    out: Out,
    stream: Arc<Stream>,
}

/// A handle of 0 means that the server has used the value up.
pub struct Module {
    handle: u32,
    stream: Arc<Stream>,
}

pub struct Parts {
    handle: u32,
    finished: AtomicU32,
}

pub struct Files {
    handle: u32,
}

pub struct Project {
    handle: u32,
}

#[derive(Drop)]
pub struct Fingerprint {
    words: [u64; 4],
}

#[derive(Clone, Drop)]
pub struct Names {
    all: Vec<String>,
}

#[derive(Drop)]
struct Factor {
    head: String,
    start: usize,
    end: usize,
}

#[derive(Drop)]
pub struct Product {
    variable: String,
    factors: Vec<Factor>,
}

#[derive(Drop)]
struct Part {
    kind: u32,
    name: String,
    first: u32,
    count: u32,
}

#[derive(Drop)]
pub struct Parsed {
    parts: Vec<Part>,
}

#[derive(Clone, Drop)]
pub struct Error {
    location_id: u32,
    has_range: bool,
    start: u32,
    end: u32,
    is_undefined: bool,
    message: String,
}

#[derive(Drop)]
pub struct Report {
    is_accepted: bool,
    interface: Vec<u8>,
    axioms: Names,
    computed: Vec<Vec<u8>>,
    errors: Vec<Error>,
}

#[partial]
fn names_of(answer: &mut Answer<'_>) -> Names {
    let mut all = Vec::new();
    for _ in 0..answer.count() {
        all.push(answer.text());
    }
    Names { all }
}

#[partial]
fn product_of(bytes: &[u8]) -> Product {
    let mut answer = Answer::new(bytes);
    let variable = answer.text();
    let mut factors = Vec::new();
    for _ in 0..answer.count() {
        let head = answer.text();
        let start = answer.number() as usize;
        let end = answer.number() as usize;
        factors.push(Factor { head, start, end });
    }
    answer.end();
    Product { variable, factors }
}

#[partial]
fn parsed_of(bytes: &[u8]) -> Parsed {
    let mut answer = Answer::new(bytes);
    let mut parts = Vec::new();
    for _ in 0..answer.count() {
        let kind = answer.number();
        let name = answer.text();
        let first = answer.number();
        let count = answer.number();
        parts.push(Part { kind, name, first, count });
    }
    answer.end();
    Parsed { parts }
}

#[partial]
fn fingerprint_of(bytes: &[u8]) -> Fingerprint {
    let mut answer = Answer::new(bytes);
    let words = [answer.long(), answer.long(), answer.long(), answer.long()];
    answer.end();
    Fingerprint { words }
}

/// An accepted report has no errors, and a refused one nothing else.
#[partial]
fn report_of(bytes: &[u8]) -> Report {
    let mut answer = Answer::new(bytes);
    let is_accepted = answer.flag();
    let mut report = Report {
        is_accepted,
        interface: Vec::new(),
        axioms: Names { all: Vec::new() },
        computed: Vec::new(),
        errors: Vec::new(),
    };
    if is_accepted {
        report.interface = answer.data();
        report.axioms = names_of(&mut answer);
        for _ in 0..answer.count() {
            report.computed.push(answer.data());
        }
    } else {
        for _ in 0..answer.count() {
            let location_id = answer.number();
            let has_range = answer.flag();
            let start = answer.number();
            let end = answer.number();
            let is_undefined = answer.flag();
            let message = answer.text();
            report.errors.push(Error { location_id, has_range, start, end, is_undefined, message });
        }
    }
    answer.end();
    report
}
"""

# The functions that aren't made by rule: name -> body.
BODIES = {
    "new_module": """
    let stream = conn::main();
    let handle = conn::handle();
    {
        let mut out = stream.out.lock();
        wire::new_module(&mut out, handle);
        conn::sent(stream.number, &mut out);
    }
    Module { handle, stream }""",
    "new_files": """
    let stream = conn::main();
    let handle = conn::handle();
    let mut out = stream.out.lock();
    wire::new_files(&mut out, handle);
    conn::sent(stream.number, &mut out);
    Files { handle }""",
    "new_project": """
    let stream = conn::main();
    let handle = conn::handle();
    let mut out = stream.out.lock();
    wire::new_project(&mut out, handle);
    conn::sent(stream.number, &mut out);
    Project { handle }""",
    "packer_of": """
    let handle = conn::handle();
    {
        let mut out = module.stream.out.lock();
        wire::packer_of(&mut out, module.handle, handle);
        conn::sent(module.stream.number, &mut out);
    }
    Packer { handle, out: Out::with_room(64), stream: Arc::clone(&module.stream) }""",
    # The definition's calls and the packer's so far go to the module's stream as one.
    "define": """
    let mut out = module.stream.out.lock();
    if terms.stream.number != module.stream.number {
        conn::fault("a definition's terms are of another thread's module");
    }
    out.put(terms.out.as_bytes());
    terms.out.clear();
    wire::define(&mut out, module.handle, name, terms.handle, opaque, location_id);
    conn::sent(module.stream.number, &mut out);""",
    # Answered, so that no other stream names the parts before the server has them.
    "parts_of": """
    let handle = conn::handle();
    let mut out = module.stream.out.lock();
    wire::parts_of(&mut out, module.handle, total, handle);
    if !conn::ask(module.stream.number, &mut out).is_empty() {
        conn::fault("an answer doesn't read: it goes on");
    }
    Parts { handle, finished: AtomicU32::new(0) }""",
    "begin_part": """
    let stream = conn::part_stream();
    let handle = conn::handle();
    {
        let mut out = stream.out.lock();
        wire::begin_part(&mut out, parts.handle, handle);
        conn::sent(stream.number, &mut out);
    }
    Module { handle, stream }""",
    # Sent at once: the stream that adds the parts waits for as many as are counted here.
    "finish_part": """
    let mut part = part;
    {
        let mut out = part.stream.out.lock();
        wire::finish_part(&mut out, parts.handle, position, part.handle, location_count);
        conn::flush(part.stream.number, &mut out);
    }
    part.handle = 0;
    conn::free_stream(part.stream.number);
    parts.finished.fetch_add(1, SeqCst);""",
    "add_parts": """
    let mut parts = parts;
    let mut out = module.stream.out.lock();
    let finished = parts.finished.load(SeqCst);
    wire::add_parts(&mut out, parts.handle, module.handle, first_location_id, finished);
    parts.handle = 0;
    conn::sent(module.stream.number, &mut out);""",
    "fingerprint": """
    let mut out = module.stream.out.lock();
    wire::fingerprint(&mut out, module.handle);
    fingerprint_of(&conn::ask(module.stream.number, &mut out))""",
    "describe_axioms": """
    let stream = conn::main();
    let mut out = stream.out.lock();
    wire::describe_axioms(&mut out, project.handle, cache, threads);
    report_of(&conn::ask(stream.number, &mut out))""",
    "check": """
    let mut project = project;
    let stream = conn::main();
    let mut out = stream.out.lock();
    wire::check(&mut out, project.handle, cache, threads);
    project.handle = 0;
    report_of(&conn::ask(stream.number, &mut out))""",
    "fingerprint_word": """
    fingerprint.words[index]""",
    "name_count": """
    names.all.len()""",
    "name_at": """
    names.all[index].as_str()""",
    "product_variable": """
    product.variable.as_str()""",
    "factor_count": """
    product.factors.len()""",
    "factor_head": """
    product.factors[index].head.as_str()""",
    "factor_start": """
    product.factors[index].start""",
    "factor_end": """
    product.factors[index].end""",
    "part_count": """
    parsed.parts.len()""",
    "part_kind": """
    parsed.parts[part].kind""",
    "part_name": """
    parsed.parts[part].name.as_str()""",
    "first_child": """
    parsed.parts[part].first""",
    "child_count": """
    parsed.parts[part].count""",
    "is_accepted": """
    report.is_accepted""",
    "interface": """
    report.interface.as_slice()""",
    "described_axioms": """
    report.axioms.clone()""",
    "computed_count": """
    report.computed.len()""",
    "computed_at": """
    report.computed[index].as_slice()""",
    "error_count": """
    report.errors.len()""",
    "error_at": """
    report.errors[index].clone()""",
    "location_id": """
    error.location_id""",
    "has_range": """
    error.has_range""",
    "start": """
    error.start""",
    "end": """
    error.end""",
    "is_undefined": """
    error.is_undefined""",
    "message": """
    error.message.as_str()""",
}

# Questions about a text or some bytes: how the answer reads.
QUESTIONS = {
    "Names": "    let bytes = conn::ask(stream.number, &mut out);\n    let mut answer = Answer::new(&bytes);\n"
    "    let names = names_of(&mut answer);\n    answer.end();\n    names",
    "Product": "    product_of(&conn::ask(stream.number, &mut out))",
    "Parsed": "    parsed_of(&conn::ask(stream.number, &mut out))",
    "bool": "    let bytes = conn::ask(stream.number, &mut out);\n    let mut answer = Answer::new(&bytes);\n"
    "    let value = answer.flag();\n    answer.end();\n    value",
    "usize": "    let bytes = conn::ask(stream.number, &mut out);\n    let mut answer = Answer::new(&bytes);\n"
    "    let value = answer.long() as usize;\n    answer.end();\n    value",
}


def made_by_rule(function, types):
    arguments, result = function.arguments, function.result
    body = []
    first = arguments[0][1] if arguments else ""
    first_kind = generate.opaque(first)

    def wire_call(out, handles, result_handle=None):
        passed = [out]
        for argument, kind in arguments:
            passed.append(handles.get(argument, argument))
        if result_handle:
            passed.append(result_handle)
        return f"wire::{function.name}({', '.join(passed)});"

    by_value = [(a, k) for a, k in arguments if k in VALUES]

    if result in VALUES:
        # A new value: what it is made of, then the call that makes it.
        body.append(f"let mut made = {result} {{ handle: conn::handle(), out: Out::with_room(32) }};")
        for argument, _ in by_value:
            body.append(f"made.out.put({argument}.out.as_bytes());")
        handles = {a: f"{a}.handle" for a, k in arguments if generate.opaque(k) in types}
        body.append(wire_call("&mut made.out", handles, "made.handle"))
        body.append("made")
    elif first.startswith("&mut ") and first_kind in VALUES:
        target = arguments[0][0]
        for argument, _ in by_value:
            body.append(f"{target}.out.put({argument}.out.as_bytes());")
        handles = {a: f"{a}.handle" for a, k in arguments if generate.opaque(k) in types}
        body.append(wire_call(f"&mut {target}.out", handles))
    elif first_kind in ("Packer", "Module", "Files", "Project"):
        target = arguments[0][0]
        handles = {a: f"{a}.handle" for a, k in arguments if generate.opaque(k) in types}
        used_up = [a for a, k in arguments[1:] if k in ("Files", "Module")]
        lent = [(a, k) for a, k in arguments[1:] if generate.opaque(k) in VALUES and k.startswith("&")]
        sent = [a for a, k in arguments[1:] if generate.opaque(k) in VALUES]
        for argument in used_up:
            body.append(f"let mut {argument} = {argument};")
        if first_kind == "Packer":
            out = f"&mut {target}.out"
        else:
            if first_kind == "Module":
                body.append(f"let stream = &{target}.stream;")
            else:
                body.append("let stream = conn::main();")
            body.append("let mut out = stream.out.lock();")
            out = "&mut out"
        for argument, kind in arguments[1:]:
            if kind == "Module":
                body.append(f"if {argument}.stream.number != stream.number {{")
                body.append('    conn::fault("a module of another thread");')
                body.append("}")
        for argument in sent:
            body.append(f"{out.removeprefix('&mut ') if first_kind == 'Packer' else 'out'}.put({argument}.out.as_bytes());")
        body.append(wire_call(out, handles))
        for argument, kind in lent:
            body.append(f"wire::drop_{generate.opaque(kind).lower()}({out}, {argument}.handle);")
        for argument in used_up:
            body.append(f"{argument}.handle = 0;")
        if first_kind != "Packer":
            body.append("conn::sent(stream.number, &mut out);")
    elif not any(generate.opaque(k) in types for _, k in arguments) and (result in QUESTIONS):
        body.append("let stream = conn::main();")
        body.append("let mut out = stream.out.lock();")
        body.append(wire_call("&mut out", {}))
        return "".join(f"\n    {line}" for line in body) + "\n" + QUESTIONS[result]
    else:
        raise SystemExit(f"{function.name}: no rule makes it")
    return "".join(f"\n    {line}" for line in body)


def client(types, functions):
    out = [HEAD]
    for kind in VALUES:
        out.append(f"\n#[derive(Drop)]\npub struct {kind} {{\n    handle: u32,\n    out: Out,\n}}\n")
    out.append(TYPES)
    for kind, flush, extra in (
        ("Packer", True, ""),
        ("Module", True, ""),
        ("Parts", True, ", parts.finished.load(SeqCst)"),
        ("Files", False, ""),
        ("Project", False, ""),
    ):
        name = kind.lower()
        stream = "self.stream" if kind in ("Packer", "Module") else "stream"
        finished = ", self.finished.load(SeqCst)" if extra else ""
        lines = ["if self.handle == 0 {", "    return;", "}"]
        if kind not in ("Packer", "Module"):
            lines.append("let stream = conn::main();")
        lines.append(f"let mut out = {stream}.out.lock();")
        lines.append(f"wire::drop_{name}(&mut out, self.handle{finished});")
        lines.append(f"conn::sent({stream}.number, &mut out);")
        if kind == "Packer":
            # A part's packer is dropped after its stream's last call.
            lines[-1] = f"conn::flush({stream}.number, &mut out);"
        body = "".join(f"        {line}\n" for line in lines)
        out.append(
            f"\nimpl Drop for {kind} {{\n    #[unconfined]\n    fn drop(&mut self)\n"
            "        total_if { ⊤ }\n        panics_only_if { AnttMayPanic }\n"
            f"    {{\n{body}    }}\n}}\n"
        )

    for function in functions:
        arguments = ", ".join(f"{a}: {k}" for a, k in function.arguments)
        result = f" -> {function.result}" if function.result else ""
        body = BODIES.get(function.name)
        if body is None:
            body = made_by_rule(function, types)
        out.append(
            f"\n#[unconfined]\npub fn {function.name}({arguments}){result}\n"
            "    total_if { ⊤ }\n    panics_only_if { AnttMayPanic }\n"
            f"{{{body}\n}}\n"
        )
    return "".join(out)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    text = client(*generate.read_list(generate.LIST.read_text()))
    if what == "write":
        CLIENT.write_text(text)
    elif what == "check":
        if not CLIENT.exists() or CLIENT.read_text() != text:
            raise SystemExit("compiler/antt/src/client.rt isn't what generate_client.py write makes")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
