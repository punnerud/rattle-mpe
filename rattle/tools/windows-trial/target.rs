// EXPERIMENTAL: that a program is compiled for x86_64-windows. Nothing about Windows is verified.
// .github/workflows/windows-trial.yml runs target.exe, which was built on a Mac from this file.

use std::env::consts::{ARCH, EXE_SUFFIX, FAMILY, OS};

#[cfg(windows)]
fn system() -> &'static str {
    "cfg(windows)"
}

#[cfg(not(windows))]
fn system() -> &'static str {
    "not cfg(windows)"
}

fn main() -> u8 {
    println!("{} {} {} {}", system(), OS, FAMILY, ARCH);
    println!("suffix {} unix {}", EXE_SUFFIX, cfg!(unix));
    0
}
