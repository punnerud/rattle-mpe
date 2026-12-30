// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
//! Written for the trial, not in the original: the part of num-bigint's `BigUint` that lib.rs uses, plain and slow
//! (schoolbook products, division bit by bit). It copies no code of num-bigint.
use std::cmp::Ordering;
use std::ops::{Add, BitAnd, BitOr, BitXor, Div, Mul, Rem, Shl, Shr, Sub};

/// Words of 32 bits, the lowest first; the last is not zero.
#[derive(Clone, PartialEq, Eq)]
pub struct BigUint(Vec<u32>);

fn trimmed(mut v: Vec<u32>) -> BigUint {
    while v.last() == Some(&0) {
        v.pop();
    }
    BigUint(v)
}

fn word(v: &[u32], k: usize) -> u32 {
    if k < v.len() { v[k] } else { 0 }
}

impl BigUint {
    pub const ZERO: BigUint = BigUint(Vec::new());

    pub fn new(v: Vec<u32>) -> BigUint {
        trimmed(v)
    }

    pub fn bits(&self) -> u64 {
        match self.0.last() {
            None => 0,
            Some(&top) => 32 * self.0.len() as u64 - u64::from(top.leading_zeros()),
        }
    }

    pub fn trailing_zeros(&self) -> Option<u64> {
        let k = self.0.iter().position(|&w| w != 0)?;
        Some(32 * k as u64 + u64::from(self.0[k].trailing_zeros()))
    }

    pub fn to_u64_digits(&self) -> Vec<u64> {
        let v = &self.0;
        (0..v.len().div_ceil(2))
            .map(|k| u64::from(word(v, 2 * k)) | u64::from(word(v, 2 * k + 1)) << 32)
            .collect()
    }

    fn shifted_up(&self, by: u64) -> BigUint {
        if self.0.is_empty() {
            return BigUint::ZERO;
        }
        let (words, bits) = ((by / 32) as usize, (by % 32) as u32);
        let mut out = vec![0u32; words];
        let mut carry = 0u64;
        for &w in &self.0 {
            let x = u64::from(w) << bits | carry;
            out.push(x as u32);
            carry = x >> 32;
        }
        out.push(carry as u32);
        trimmed(out)
    }

    fn shifted_down(&self, by: u64) -> BigUint {
        let (words, bits) = ((by / 32) as usize, (by % 32) as u32);
        let v = &self.0;
        let mut out = Vec::new();
        for k in words..v.len() {
            let x = u64::from(word(v, k)) | u64::from(word(v, k + 1)) << 32;
            out.push((x >> bits) as u32);
        }
        trimmed(out)
    }

    fn div_rem(&self, by: &BigUint) -> (BigUint, BigUint) {
        assert!(!by.0.is_empty(), "division by zero");
        let mut quotient = vec![0u32; self.0.len()];
        let mut rest = BigUint::ZERO;
        let mut k = self.bits();
        while k > 0 {
            k -= 1;
            let bit = self.0[(k / 32) as usize] >> (k % 32) & 1;
            rest = rest.shifted_up(1);
            if bit == 1 {
                if rest.0.is_empty() {
                    rest.0.push(1);
                } else {
                    rest.0[0] |= 1;
                }
            }
            if rest >= *by {
                rest = rest - by.clone();
                quotient[(k / 32) as usize] |= 1 << (k % 32);
            }
        }
        (trimmed(quotient), rest)
    }

    pub fn pow(&self, mut by: u32) -> BigUint {
        let (mut base, mut out) = (self.clone(), BigUint::from(1u8));
        while by > 0 {
            if by & 1 == 1 {
                out = out * base.clone();
            }
            by >>= 1;
            if by > 0 {
                base = base.clone() * base;
            }
        }
        out
    }
}

impl From<u8> for BigUint {
    fn from(n: u8) -> BigUint {
        trimmed(vec![u32::from(n)])
    }
}

impl Ord for BigUint {
    fn cmp(&self, other: &BigUint) -> Ordering {
        let (a, b) = (&self.0, &other.0);
        if a.len() != b.len() {
            return a.len().cmp(&b.len());
        }
        let mut k = a.len();
        while k > 0 {
            k -= 1;
            if a[k] != b[k] {
                return a[k].cmp(&b[k]);
            }
        }
        Ordering::Equal
    }
}

impl PartialOrd for BigUint {
    fn partial_cmp(&self, other: &BigUint) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}

impl Add for BigUint {
    type Output = BigUint;
    fn add(self, other: BigUint) -> BigUint {
        let mut out = Vec::new();
        let mut carry = 0u64;
        for k in 0..self.0.len().max(other.0.len()) {
            let x = u64::from(word(&self.0, k)) + u64::from(word(&other.0, k)) + carry;
            out.push(x as u32);
            carry = x >> 32;
        }
        out.push(carry as u32);
        trimmed(out)
    }
}

/// `other` is not above `self`.
impl Sub for BigUint {
    type Output = BigUint;
    fn sub(self, other: BigUint) -> BigUint {
        let mut out = Vec::new();
        let mut borrow = 0i64;
        for k in 0..self.0.len() {
            let x = i64::from(self.0[k]) - i64::from(word(&other.0, k)) - borrow;
            borrow = i64::from(x < 0);
            out.push((x + (borrow << 32)) as u32);
        }
        assert!(borrow == 0 && other.0.len() <= self.0.len(), "subtraction below zero");
        trimmed(out)
    }
}

impl Sub<u8> for BigUint {
    type Output = BigUint;
    fn sub(self, other: u8) -> BigUint {
        self - BigUint::from(other)
    }
}

impl Mul for BigUint {
    type Output = BigUint;
    fn mul(self, other: BigUint) -> BigUint {
        let mut out = vec![0u32; self.0.len() + other.0.len()];
        for i in 0..self.0.len() {
            let mut carry = 0u64;
            for j in 0..other.0.len() {
                let x = u64::from(self.0[i]) * u64::from(other.0[j]) + u64::from(out[i + j]) + carry;
                out[i + j] = x as u32;
                carry = x >> 32;
            }
            out[i + other.0.len()] = carry as u32;
        }
        trimmed(out)
    }
}

impl Div for BigUint {
    type Output = BigUint;
    fn div(self, other: BigUint) -> BigUint {
        self.div_rem(&other).0
    }
}

impl Rem for BigUint {
    type Output = BigUint;
    fn rem(self, other: BigUint) -> BigUint {
        self.div_rem(&other).1
    }
}

impl Shl<u32> for BigUint {
    type Output = BigUint;
    fn shl(self, by: u32) -> BigUint {
        self.shifted_up(u64::from(by))
    }
}

impl Shl<u64> for BigUint {
    type Output = BigUint;
    fn shl(self, by: u64) -> BigUint {
        self.shifted_up(by)
    }
}

impl Shr<u32> for BigUint {
    type Output = BigUint;
    fn shr(self, by: u32) -> BigUint {
        self.shifted_down(u64::from(by))
    }
}

impl Shr<u64> for BigUint {
    type Output = BigUint;
    fn shr(self, by: u64) -> BigUint {
        self.shifted_down(by)
    }
}

impl BitAnd for BigUint {
    type Output = BigUint;
    fn bitand(self, other: BigUint) -> BigUint {
        trimmed((0..self.0.len()).map(|k| self.0[k] & word(&other.0, k)).collect())
    }
}

impl BitOr for BigUint {
    type Output = BigUint;
    fn bitor(self, other: BigUint) -> BigUint {
        let n = self.0.len().max(other.0.len());
        trimmed((0..n).map(|k| word(&self.0, k) | word(&other.0, k)).collect())
    }
}

impl BitXor for BigUint {
    type Output = BigUint;
    fn bitxor(self, other: BigUint) -> BigUint {
        let n = self.0.len().max(other.0.len());
        trimmed((0..n).map(|k| word(&self.0, k) ^ word(&other.0, k)).collect())
    }
}

impl From<u64> for BigUint {
    fn from(n: u64) -> BigUint {
        trimmed(vec![n as u32, (n >> 32) as u32])
    }
}

impl TryFrom<&BigUint> for u32 {
    type Error = ();
    fn try_from(n: &BigUint) -> Result<u32, ()> {
        if n.0.len() > 1 { Err(()) } else { Ok(word(&n.0, 0)) }
    }
}
