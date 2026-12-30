// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! What both test programs use.

use std::path::PathBuf;

/// An empty folder that goes when this is dropped.
pub struct Scratch(pub PathBuf);

impl Scratch {
    pub fn new(tag: &str) -> Scratch {
        let at = std::env::temp_dir().join(format!("antt-core-{tag}-{}", std::process::id()));
        _ = std::fs::remove_dir_all(&at);
        std::fs::create_dir_all(&at).expect("a folder");
        Scratch(at)
    }

    /// Writes `bytes` at `path` in the folder. The result is the whole path.
    pub fn put(&self, path: &str, bytes: impl AsRef<[u8]>) -> String {
        let at = self.0.join(path);
        std::fs::create_dir_all(at.parent().expect("a folder")).expect("a folder");
        std::fs::write(&at, bytes).expect("a file");
        self.at(path)
    }

    pub fn at(&self, path: &str) -> String {
        self.0.join(path).to_str().expect("text").into()
    }
}

impl Drop for Scratch {
    fn drop(&mut self) {
        _ = std::fs::remove_dir_all(&self.0);
    }
}

/// The program's run, ended after 300 s.
#[cfg(unix)]
fn bounded(args: &[&str]) -> std::process::Output {
    std::process::Command::new("timeout")
        .args(["300", env!("CARGO_BIN_EXE_antt-core")])
        .args(args)
        .output()
        .expect("it runs")
}

/// The same on Windows, whose `timeout` only waits and runs no program.
#[cfg(windows)]
fn bounded(args: &[&str]) -> std::process::Output {
    use std::io::Read;
    use std::process::Stdio;
    let mut child = std::process::Command::new(env!("CARGO_BIN_EXE_antt-core"))
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("it runs");
    let read = |mut from: Box<dyn Read + Send>| {
        std::thread::spawn(move || {
            let mut all = Vec::new();
            from.read_to_end(&mut all).expect("it reads");
            all
        })
    };
    let out = read(Box::new(child.stdout.take().expect("piped")));
    let err = read(Box::new(child.stderr.take().expect("piped")));
    let started = std::time::Instant::now();
    let status = loop {
        if let Some(status) = child.try_wait().expect("a status") {
            break status;
        }
        if started.elapsed().as_secs() >= 300 {
            _ = child.kill();
            panic!("antt-core {args:?} did not end in 300 s");
        }
        std::thread::sleep(std::time::Duration::from_millis(10));
    };
    std::process::Output {
        status,
        stdout: out.join().expect("read"),
        stderr: err.join().expect("read"),
    }
}

/// The exit status, and what was printed: standard output, then standard error.
pub fn core(args: &[&str]) -> (i32, String) {
    let run = bounded(args);
    let said = String::from_utf8([run.stdout, run.stderr].concat()).expect("text");
    (run.status.code().expect("an exit status"), said)
}

/// On one thread, and in the same words on several.
#[track_caller]
pub fn ends(args: &[&str], status: i32, words: &[&str]) {
    let (got, said) = core(args);
    assert_eq!(got, status, "{args:?}:\n{said}");
    if !args.contains(&"-j") {
        let (got, again) = core(&[&["-j", "4"], args].concat());
        assert!(
            got == status && (got == 3 || again == said),
            "{args:?}:\n{again}"
        );
    }
    for it in words {
        assert!(said.contains(it), "{args:?}: no `{it}` in\n{said}");
    }
}
