// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Float constants whose words look like the instructions that the link rewrites for arm64 Linux: CFINV, AXFLAG and
//! SWPAL. O3 keeps them among the routine's bytes, where the link has to leave them as they are.

const A: f64 = f64::from_bits(0x3FF0_0000_D500_401F);
const B: f64 = f64::from_bits(0x4000_0000_D500_405F);
const C: f64 = f64::from_bits(0x3FF0_0000_38E0_8000);

#[inline(never)]
fn times(x: f64) {
    println!("{:016x} {:016x} {:016x}", (x * A).to_bits(), (x * B).to_bits(), (x * C).to_bits());
}

fn main() {
    times(std::hint::black_box(1.0));
}
