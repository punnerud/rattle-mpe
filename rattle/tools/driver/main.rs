// Copyright 2026 Open Rattle contributors
// SPDX-License-Identifier: Apache-2.0

//! `rattle`, the command that people type, where there is no `cli/rattle`: x86-64 Windows, and arm64 Linux. It builds a
//! file or the crates of a `.crates` file by running the bootstrap compiler's steps and the linker as programs of their
//! own, with the standard library's ready-made objects. It checks no contract and no proof. Experimental: nothing about
//! these systems is verified.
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
--prove isn't there yet.
";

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
        crates.push(Crate { name, root, below });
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
        let root = root_of(name, &base.join(place))?;
        let direct: Vec<String> = words.map(|word| word.to_string()).collect();
        let below = all_below(&direct, &crates)?;
        crates.push(Crate { name: name.to_string(), root, below });
    }
    if crates.is_empty() {
        return Err(format!("{} lists no crate", input.display()));
    }
    Ok(crates)
}

/// A new folder for the files between the steps.
fn work_folder() -> Result<PathBuf, String> {
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map(|it| it.as_nanos()).unwrap_or(0);
    let folder = env::temp_dir().join(format!("rattle-{}-{now}", process::id()));
    fs::create_dir(&folder).map_err(|error| format!("can't make {}: {error}", folder.display()))?;
    Ok(folder)
}

fn run(words: &[String]) -> Result<(), String> {
    if words.iter().any(|word| word == "--prove") {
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
        if word == "-o" {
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
    let work = work_folder()?;
    let mut outcome = Ok(());
    for one in &crates {
        outcome = outcome.and_then(|()| install.compile(one, &work));
    }
    let outcome = outcome.and_then(|()| install.link(&crates, &work, &program));
    let _ = fs::remove_dir_all(&work);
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
