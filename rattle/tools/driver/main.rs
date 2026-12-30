// Copyright 2026 Open Rattle contributors
// SPDX-License-Identifier: Apache-2.0

//! `rattle`, the command that people type, where there is no `cli/rattle`: x86-64 Windows, and arm64 Linux. It builds a
//! file or the crates of a `.crates` file by running the bootstrap compiler's steps and the linker as programs of their
//! own, with the standard library's ready-made objects. It checks no contract and no proof itself. On Windows `--prove`
//! has the Linux package's `rattle-linux` under WSL check the same sources first, and then builds as without it: what
//! is checked is the Linux build, never the Windows executable. Experimental: nothing about these systems is verified.
//!
//! The installation holds `VERSION`, `libexec/rattle-compiler`, `libexec/rattle-link` and `lib/`, beside this program
//! or one folder up.

use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{self, Command, ExitCode};
use std::thread;
use std::time::{SystemTime, UNIX_EPOCH};

/// The standard library's crates, dependencies first, each with those that it names.
const LIBRARIES: [(&str, &[&str]); 7] = [
    ("core", &[]),
    ("os", &["core"]),
    ("access", &["core", "os"]),
    ("global", &["core"]),
    ("alloc", &["core", "global"]),
    ("heap", &["core", "os", "access"]),
    ("std", &["core", "os", "access", "global", "alloc", "heap"]),
];

const USAGE: &str = "usage: rattle FILE.rt [-o PROGRAM]
       rattle build FILE.rt [-o PROGRAM]
       rattle build APP.crates [-o PROGRAM]
       rattle --version

A .crates file has a line for each crate, dependencies first: NAME ROOT DEPENDENCIES...
ROOT is a root file or a crate's folder (with src/), relative to the .crates file. The last line is the program.
Lines that are empty or begin with # are skipped. The standard library's crates aren't listed.

Experimental, not verified: no contract and no proof is checked, and even safe code can corrupt memory.
On Windows, --prove has the Linux package in WSL check the contracts and proofs of the same sources first. Nothing is
proved about the Windows executable.
";

/// The one command that installs the Linux package in WSL. It is said, never run.
const INSTALL_IN_WSL: &str = "wsl -- sh -c \"curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh\"";

/// What is said after a program is built whose sources the Linux build has checked.
const CHECKED: &str = "contracts and proofs checked by the Linux build; nothing is proved about the Windows executable";

/// Run in WSL with three words for each crate: its name, its folder or root file as Windows writes it, and the names it
/// depends on. It writes a list of its own, so that no path's spaces and no `\r` of Windows' reach `rattle-linux`.
const PROVE_IN_WSL: &str = r#"set -eu
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
i=0
while [ $# -gt 0 ]; do
  place=$(wslpath -a "$2")
  if [ -d "$place" ]; then ln -s "$place" "$d/c$i"; root=c$i
  else ln -s "$(dirname "$place")" "$d/c$i"; root=c$i/$(basename "$place"); fi
  printf '%s %s %s\n' "$1" "$root" "$3" >> "$d/app.crates"
  i=$((i+1)); shift 3
done
"$HOME/.local/bin/rattle-linux" "$d/app.crates" --prove -o "$d/program"
"#;

/// What differs from one system to the next.
struct System {
    name: &'static str,
    target: &'static str,
    /// What the name of a program ends with.
    suffix: &'static str,
}

fn system() -> System {
    // The macOS arm is only for trying the driver on a Mac; nothing ships it.
    if cfg!(windows) {
        System { name: "x86-64 Windows", target: "x86_64-windows", suffix: ".exe" }
    } else if cfg!(target_os = "macos") {
        System { name: "Apple silicon", target: "aarch64-macos", suffix: "" }
    } else {
        System { name: "arm64 Linux", target: "aarch64-linux", suffix: "" }
    }
}

struct Crate {
    name: String,
    root: PathBuf,
    /// The folder or root file as it is named, and the crates it names.
    place: PathBuf,
    direct: Vec<String>,
    /// Every crate below it, the standard library's first.
    below: Vec<String>,
}

struct Install {
    folder: PathBuf,
    system: System,
}

impl Install {
    fn find() -> Result<Install, String> {
        let program = env::current_exe().map_err(|error| format!("can't tell where rattle is: {error}"))?;
        let beside = program.parent().unwrap_or(Path::new("."));
        let folder = if beside.join("libexec").is_dir() { beside } else { beside.parent().unwrap_or(beside) };
        if !folder.join("libexec").is_dir() {
            return Err(format!("the installation is incomplete: there is no libexec at {}", folder.display()));
        }
        Ok(Install { folder: folder.to_path_buf(), system: system() })
    }

    fn version(&self) -> String {
        match fs::read_to_string(self.folder.join("VERSION")) {
            Ok(text) => text.trim().to_string(),
            Err(_) => "of no known version".to_string(),
        }
    }

    fn tool(&self, name: &str) -> PathBuf {
        self.folder.join("libexec").join(format!("{name}{}", self.system.suffix))
    }

    /// Runs one step. What it says is its own: a step that fails has said why.
    fn step(&self, tool: &str, words: &[String]) -> Result<(), String> {
        let status = Command::new(self.tool(tool))
            .args(words)
            .status()
            .map_err(|error| format!("can't start {}: {error}", self.tool(tool).display()))?;
        match status.code() {
            Some(0) => Ok(()),
            Some(1) => Err(String::new()),
            _ => Err(format!("{tool} did not end as it should: {status}")),
        }
    }

    /// The interface and the object of a crate, into `work`.
    fn compile(&self, one: &Crate, work: &Path) -> Result<(), String> {
        let mut common = vec![
            "--library-crates".to_string(),
            LIBRARIES.map(|library| library.0).join(","),
            "--crate-name".to_string(),
            one.name.clone(),
            "--target".to_string(),
            self.system.target.to_string(),
            "--threads".to_string(),
            thread::available_parallelism().map(|count| count.get()).unwrap_or(1).to_string(),
        ];
        for name in &one.below {
            let from = if is_library(name) { self.folder.join("lib") } else { work.to_path_buf() };
            common.push("--interface".to_string());
            common.push(text(&from.join(format!("{name}.interface")))?);
            common.push("--codegen-interface".to_string());
            common.push(text(&from.join(format!("{name}.rtc")))?);
        }
        let output = |ending: &str| text(&work.join(format!("{}.{ending}", one.name)));
        let root = text(&one.root)?;

        let mut words = vec!["interface".to_string()];
        words.extend(common.iter().cloned());
        words.extend(["--output".to_string(), output("interface")?]);
        words.extend(["--codegen-output".to_string(), output("rtc")?, root.clone()]);
        self.step("rattle-compiler", &words)?;

        let mut words = vec!["object".to_string()];
        words.extend(common);
        words.extend(["--baseline".to_string(), "--output".to_string(), output("object")?, root]);
        self.step("rattle-compiler", &words)
    }

    /// Links the last crate, which has the `main`, with all the others.
    fn link(&self, crates: &[Crate], work: &Path, program: &str) -> Result<(), String> {
        let mut words = vec![
            "link".to_string(),
            "--unproved".to_string(),
            "--target".to_string(),
            self.system.target.to_string(),
            "--library-crates".to_string(),
            LIBRARIES.map(|library| library.0).join(","),
            "--crate-name".to_string(),
            crates[crates.len() - 1].name.clone(),
            "--output".to_string(),
            program.to_string(),
        ];
        for (name, _) in LIBRARIES {
            words.push(text(&self.folder.join("lib").join(format!("{name}.object")))?);
        }
        for one in crates {
            words.push(text(&work.join(format!("{}.object", one.name)))?);
        }
        self.step("rattle-link", &words)
    }
}

fn is_library(name: &str) -> bool {
    LIBRARIES.iter().any(|library| library.0 == name)
}

fn text(path: &Path) -> Result<String, String> {
    match path.to_str() {
        Some(text) => Ok(text.to_string()),
        None => Err(format!("a path that isn't text: {}", path.display())),
    }
}

/// `direct` and all below them, the standard library's first, then the others in the order of `crates`.
fn all_below(direct: &[String], crates: &[Crate]) -> Result<Vec<String>, String> {
    let mut wanted = vec!["core".to_string()];
    for name in direct {
        if is_library(name) {
            wanted.push(name.clone());
        } else {
            let Some(one) = crates.iter().find(|one| one.name == *name) else {
                return Err(format!("`{name}` is neither an earlier crate of the list nor of the standard library"));
            };
            wanted.extend(one.below.iter().cloned());
            wanted.push(name.clone());
        }
    }
    for (name, names) in LIBRARIES.iter().rev() {
        if wanted.iter().any(|it| it == name) {
            wanted.extend(names.iter().map(|it| it.to_string()));
        }
    }
    let names = LIBRARIES.iter().map(|library| library.0).chain(crates.iter().map(|one| one.name.as_str()));
    Ok(names.filter(|name| wanted.iter().any(|it| it == name)).map(|name| name.to_string()).collect())
}

/// A crate's root file: `place`, or `src/main.rt` or `src/lib.rt` in it.
fn root_of(name: &str, place: &Path) -> Result<PathBuf, String> {
    let file = if place.is_dir() {
        let main = place.join("src").join("main.rt");
        if main.is_file() { main } else { place.join("src").join("lib.rt") }
    } else {
        place.to_path_buf()
    };
    if file.is_file() { Ok(file) } else { Err(format!("no root file for {name}: {}", place.display())) }
}

/// The name of a program's one crate: the file's, with `_` for what a name can't hold.
fn crate_name(file: &Path) -> String {
    let stem = file.file_stem().and_then(|stem| stem.to_str()).unwrap_or("app");
    let name: String = stem.chars().map(|c| if c.is_ascii_alphanumeric() { c } else { '_' }).collect();
    if name.starts_with(|c: char| c.is_ascii_digit()) || is_library(&name) { format!("_{name}") } else { name }
}

fn crates_of(input: &Path) -> Result<Vec<Crate>, String> {
    let mut crates: Vec<Crate> = Vec::new();
    if input.extension().and_then(|it| it.to_str()) != Some("crates") {
        let name = crate_name(input);
        let root = root_of(&name, input)?;
        let below = all_below(&["std".to_string()], &crates)?;
        let direct = vec!["std".to_string()];
        crates.push(Crate { name, root, place: input.to_path_buf(), direct, below });
        return Ok(crates);
    }
    let list = fs::read_to_string(input).map_err(|error| format!("can't read {}: {error}", input.display()))?;
    let base = input.parent().unwrap_or(Path::new(""));
    for line in list.lines() {
        let mut words = line.split_whitespace();
        let Some(name) = words.next() else { continue };
        if name.starts_with('#') {
            continue;
        }
        let Some(place) = words.next() else {
            return Err(format!("{}: {name} has no root", input.display()));
        };
        if is_library(name) || crates.iter().any(|one| one.name == name) {
            return Err(format!("{}: there is a crate `{name}` already", input.display()));
        }
        let place = base.join(place);
        let root = root_of(name, &place)?;
        let direct: Vec<String> = words.map(|word| word.to_string()).collect();
        let below = all_below(&direct, &crates)?;
        crates.push(Crate { name: name.to_string(), root, place, direct, below });
    }
    if crates.is_empty() {
        return Err(format!("{} lists no crate", input.display()));
    }
    Ok(crates)
}

/// The words of a `cfg` that tell Windows from Linux.
const SYSTEM_WORDS: [&str; 7] =
    ["windows", "unix", "target_os", "target_family", "target_env", "target_vendor", "target_abi"];

/// The source without comments, with every line where it was. Strings and characters stay.
fn without_comments(text: &str) -> Vec<u8> {
    let bytes = text.as_bytes();
    let mut out = bytes.to_vec();
    let mut at = 0;
    while at < bytes.len() {
        let next = bytes.get(at + 1).copied().unwrap_or(0);
        if bytes[at] == b'/' && next == b'/' {
            while at < bytes.len() && bytes[at] != b'\n' {
                out[at] = b' ';
                at += 1;
            }
        } else if bytes[at] == b'/' && next == b'*' {
            let mut depth = 0;
            while at < bytes.len() {
                let pair = (bytes[at], bytes.get(at + 1).copied().unwrap_or(0));
                let step = if pair == (b'/', b'*') {
                    depth += 1;
                    2
                } else if pair == (b'*', b'/') {
                    depth -= 1;
                    2
                } else {
                    1
                };
                for _ in 0..step {
                    if at < bytes.len() && bytes[at] != b'\n' {
                        out[at] = b' ';
                    }
                    at += 1;
                }
                if depth == 0 {
                    break;
                }
            }
        } else {
            at = after_token(bytes, at);
        }
    }
    out
}

fn is_word(byte: u8) -> bool {
    byte == b'_' || byte.is_ascii_alphanumeric()
}

/// Where the string, character or single byte that begins at `at` ends.
fn after_token(bytes: &[u8], at: usize) -> usize {
    let byte = |it: usize| bytes.get(it).copied().unwrap_or(0);
    // A raw string: `r`, any number of `#`, a quote; it ends at a quote and as many `#`.
    if byte(at) == b'r' && (at == 0 || !is_word(byte(at - 1)) || byte(at - 1) == b'b' || byte(at - 1) == b'c') {
        let mut hashes = 0;
        while byte(at + 1 + hashes) == b'#' {
            hashes += 1;
        }
        if byte(at + 1 + hashes) == b'"' {
            let mut end = at + 2 + hashes;
            while end < bytes.len() {
                if bytes[end] == b'"' && (1..=hashes).all(|it| byte(end + it) == b'#') {
                    return end + 1 + hashes;
                }
                end += 1;
            }
            return end;
        }
    }
    if byte(at) == b'"' {
        let mut end = at + 1;
        while end < bytes.len() && bytes[end] != b'"' {
            end += if bytes[end] == b'\\' { 2 } else { 1 };
        }
        return end + 1;
    }
    // A character, as against a lifetime or a label.
    if byte(at) == b'\'' {
        if byte(at + 1) == b'\\' {
            let mut end = at + 3;
            while end < bytes.len() && bytes[end] != b'\'' && bytes[end] != b'\n' {
                end += 1;
            }
            return end + 1;
        }
        let width = match byte(at + 1) {
            0..=0x7f => 1,
            0xc0..=0xdf => 2,
            0xe0..=0xef => 3,
            _ => 4,
        };
        if byte(at + 1 + width) == b'\'' {
            return at + 2 + width;
        }
    }
    at + 1
}

/// The lines, from 1, where a `cfg` of any kind asks which system it is compiled for.
fn system_lines(source: &[u8]) -> Vec<usize> {
    let mut lines = Vec::new();
    let (mut at, mut line, mut counted) = (0, 1, 0);
    while at < source.len() {
        if !is_word(source[at]) {
            at = after_token(source, at);
            continue;
        }
        let start = at;
        while at < source.len() && is_word(source[at]) {
            at += 1;
        }
        let word = &source[start..at];
        if ![&b"cfg"[..], b"cfg_attr", b"cfg_if", b"cfg_select"].contains(&word) {
            // (a raw string begins with what reads as a word)
            if word.ends_with(b"r") && word.len() <= 2 && matches!(source.get(at), Some(&b'"') | Some(&b'#')) {
                at = after_token(source, at - 1);
            }
            continue;
        }
        let mut open = at;
        while open < source.len() && (source[open] == b'!' || source[open].is_ascii_whitespace()) {
            open += 1;
        }
        if !matches!(source.get(open), Some(&b'(') | Some(&b'{')) {
            continue;
        }
        let (mut depth, mut end, mut asks) = (0, open, false);
        while end < source.len() {
            match source[end] {
                b'(' | b'[' | b'{' => depth += 1,
                b')' | b']' | b'}' => depth -= 1,
                byte if is_word(byte) => {
                    let from = end;
                    while end < source.len() && is_word(source[end]) {
                        end += 1;
                    }
                    asks |= SYSTEM_WORDS.iter().any(|it| it.as_bytes() == &source[from..end]);
                    continue;
                }
                _ => {
                    end = after_token(source, end);
                    continue;
                }
            }
            end += 1;
            if depth == 0 {
                break;
            }
        }
        if asks {
            line += source[counted..start].iter().filter(|&&it| it == b'\n').count();
            counted = start;
            lines.push(line);
        }
        at = end;
    }
    lines
}

/// The files that `mod` lines and `#[path]` of `source`, at `file`, name, of those that are there.
fn modules_of(file: &Path, is_root: bool, source: &[u8]) -> Vec<PathBuf> {
    let folder = file.parent().unwrap_or(Path::new(""));
    let stem = file.file_stem().and_then(|it| it.to_str()).unwrap_or("");
    let below = if is_root || stem == "mod" || stem == "lib" || stem == "main" {
        folder.to_path_buf()
    } else {
        folder.join(stem)
    };
    let text = String::from_utf8_lossy(source);
    let mut found = Vec::new();
    // `#[path = "..."]` and `include!("...")` name a file beside this one.
    for mark in ["path", "include!"] {
        for after in text.split(mark).skip(1) {
            let after = after.trim_start_matches(|c: char| c == '=' || c == '(' || c.is_whitespace());
            if let Some(name) = after.strip_prefix('"').and_then(|it| it.split('"').next()) {
                found.push(folder.join(name));
                found.push(below.join(name));
            }
        }
    }
    let words: Vec<&str> = text.split(|c: char| !(c == '_' || c == ';' || c == '#' || c.is_alphanumeric())).collect();
    let words: Vec<&str> = words.into_iter().filter(|it| !it.is_empty()).collect();
    for pair in words.windows(2) {
        let (Some(name), "mod") = (pair[1].strip_suffix(';'), pair[0]) else { continue };
        let name = name.trim_start_matches("r#");
        for place in [format!("{name}.rt"), format!("{name}.rs"), format!("{name}/mod.rt"), format!("{name}/mod.rs")] {
            found.push(below.join(place));
        }
    }
    found.retain(|it| it.is_file());
    found
}

/// The sources under a crate's folder.
fn sources_under(folder: &Path, found: &mut Vec<PathBuf>) -> Result<(), String> {
    let entries = fs::read_dir(folder).map_err(|error| format!("can't read {}: {error}", folder.display()))?;
    for entry in entries {
        let path = entry.map_err(|error| format!("can't read {}: {error}", folder.display()))?.path();
        let ending = path.extension().and_then(|it| it.to_str());
        if path.is_dir() {
            sources_under(&path, found)?;
        } else if ending == Some("rt") || ending == Some("rs") {
            found.push(path);
        }
    }
    Ok(())
}

/// Where the sources differ from one system to the next: what the Linux build checks there is not what Windows runs.
fn system_parts(crates: &[Crate]) -> Result<Vec<String>, String> {
    let mut found = Vec::new();
    for one in crates {
        // Each file, and whether it is a crate's root.
        let mut files = vec![(one.root.clone(), true)];
        if one.place.is_dir() {
            let mut under = Vec::new();
            sources_under(&one.place, &mut under)?;
            files.extend(under.into_iter().filter(|it| *it != one.root).map(|it| (it, false)));
        }
        let mut at = 0;
        while at < files.len() {
            let (file, is_root) = files[at].clone();
            at += 1;
            let text = fs::read_to_string(&file).map_err(|error| format!("can't read {}: {error}", file.display()))?;
            let source = without_comments(&text);
            for line in system_lines(&source) {
                found.push(format!("{}:{line}", file.display()));
            }
            // A file that stands in for this one on one system.
            let name = file.file_name().and_then(|it| it.to_str()).unwrap_or("");
            if let Some((stem, ending)) = name.rsplit_once('.') {
                if stem.ends_with(".windows") || stem.ends_with(".linux") {
                    found.push(format!("{} (a file of one system)", file.display()));
                }
                for system in ["windows", "linux"] {
                    let other = file.with_file_name(format!("{stem}.{system}.{ending}"));
                    if other.is_file() {
                        found.push(format!("{} (a file of one system)", other.display()));
                    }
                }
            }
            for module in modules_of(&file, is_root, &source) {
                if !files.iter().any(|it| it.0 == module) {
                    files.push((module, false));
                }
            }
        }
    }
    found.sort();
    found.dedup();
    Ok(found)
}

/// A word to WSL, from `wsl.exe`; None if there is no `wsl.exe` or it can't run Linux.
fn in_wsl(script: &str, words: &[String]) -> Option<process::Output> {
    let mut command = Command::new("wsl.exe");
    command.args(["--exec", "sh", "-c", script, "sh"]).args(words).env("WSL_UTF8", "1");
    command.output().ok()
}

/// Has `rattle-linux` under WSL check the contracts and proofs of the crates. It refuses what it can't stand for.
fn prove_in_wsl(crates: &[Crate]) -> Result<(), String> {
    let parts = system_parts(crates)?;
    if !parts.is_empty() {
        let shown = parts.iter().take(20).map(|it| format!("\n  {it}")).collect::<String>();
        return Err(format!(
            "--prove is refused: the Linux build would check other code than Windows runs, where these sources ask \
             which system they are compiled for:{shown}"
        ));
    }
    const THERE: &str = "if [ -x \"$HOME/.local/bin/rattle-linux\" ]; then echo yes; else echo no; fi";
    let there = in_wsl(THERE, &[]).filter(|it| it.status.success());
    let answer = there.map(|it| String::from_utf8_lossy(&it.stdout).trim().to_string());
    match answer.as_deref() {
        Some("yes") => {}
        Some("no") => {
            return Err(format!(
                "--prove needs Rattle installed in WSL, which it isn't. To install it:\n  {INSTALL_IN_WSL}"
            ));
        }
        _ => {
            return Err("--prove needs WSL 2 with a Linux distribution (`wsl --install`), which was not found."
                .to_string());
        }
    }
    let mut words = Vec::new();
    for one in crates {
        let place = fs::canonicalize(&one.place).map_err(|error| format!("{}: {error}", one.place.display()))?;
        // (Windows' canonical paths begin with `\\?\`, which WSL doesn't read)
        let place = text(&place)?;
        let place = place.strip_prefix(r"\\?\").unwrap_or(&place).to_string();
        let file = Path::new(&place).file_name().and_then(|it| it.to_str()).unwrap_or("");
        if !one.place.is_dir() && file.contains(char::is_whitespace) {
            return Err(format!("--prove can't take a root file with a space in its name: {file}"));
        }
        words.extend([one.name.clone(), place, one.direct.join(" ")]);
    }
    eprintln!("rattle: checking contracts and proofs with the Linux rattle in WSL...");
    let Some(done) = in_wsl(PROVE_IN_WSL, &words) else {
        return Err("can't start wsl.exe".to_string());
    };
    if !done.status.success() {
        eprint!("{}{}", String::from_utf8_lossy(&done.stdout), String::from_utf8_lossy(&done.stderr));
        return Err("refused by the Linux build; no program is written".to_string());
    }
    Ok(())
}

/// A new folder for the files between the steps.
fn work_folder() -> Result<PathBuf, String> {
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map(|it| it.as_nanos()).unwrap_or(0);
    let folder = env::temp_dir().join(format!("rattle-{}-{now}", process::id()));
    fs::create_dir(&folder).map_err(|error| format!("can't make {}: {error}", folder.display()))?;
    Ok(folder)
}

fn run(words: &[String]) -> Result<(), String> {
    let prove = words.iter().any(|word| word == "--prove");
    if prove && !cfg!(windows) {
        let system = system().name;
        return Err(format!("--prove isn't there yet on {system}: this build checks no contract and no proof."));
    }
    let mut words = words.iter().map(|word| word.as_str()).peekable();
    match words.peek() {
        None => return Err(format!("nothing to build\n\n{USAGE}")),
        Some(&"--help") | Some(&"-h") => {
            print!("{USAGE}");
            return Ok(());
        }
        Some(&"--version") | Some(&"-V") => {
            let install = Install::find()?;
            println!(
                "rattle (Rattle MPE) {} for {}, experimental, not verified",
                install.version(),
                install.system.name
            );
            return Ok(());
        }
        Some(&"build") => {
            words.next();
        }
        _ => {}
    }

    let (mut input, mut output) = (None, None);
    while let Some(word) = words.next() {
        if word == "--prove" {
        } else if word == "-o" {
            let Some(it) = words.next() else {
                return Err("-o needs a file".to_string());
            };
            output = Some(it.to_string());
        } else if word.starts_with('-') {
            return Err(format!("unknown option {word} (see --help)"));
        } else if input.is_some() {
            return Err("one program at a time (see --help)".to_string());
        } else {
            input = Some(PathBuf::from(word));
        }
    }
    let Some(input) = input else {
        return Err("no file to build (see --help)".to_string());
    };
    if !input.is_file() {
        return Err(format!("no such file: {}", input.display()));
    }

    let install = Install::find()?;
    let crates = crates_of(&input)?;
    let program = output.unwrap_or_else(|| format!("{}{}", crates[crates.len() - 1].name, install.system.suffix));
    if fs::canonicalize(&program).ok().is_some_and(|it| fs::canonicalize(&input).ok() == Some(it)) {
        return Err(format!("the program would overwrite {}", input.display()));
    }
    if prove {
        prove_in_wsl(&crates)?;
    }
    let work = work_folder()?;
    let mut outcome = Ok(());
    for one in &crates {
        outcome = outcome.and_then(|()| install.compile(one, &work));
    }
    let outcome = outcome.and_then(|()| install.link(&crates, &work, &program));
    let _ = fs::remove_dir_all(&work);
    if prove && outcome.is_ok() {
        println!("{CHECKED}");
    }
    outcome
}

fn main() -> ExitCode {
    let words: Vec<String> = env::args().skip(1).collect();
    match run(&words) {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            if !error.is_empty() {
                eprintln!("rattle: error: {error}");
            }
            ExitCode::FAILURE
        }
    }
}
