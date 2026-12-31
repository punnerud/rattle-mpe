// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Reading calls, keeping what they name, and writing answers.

use std::collections::HashMap;
use std::hash::BuildHasherDefault;
use std::hash::Hasher;

/// What was read is no call: it is cut short, or names what isn't there.
#[derive(Debug)]
pub struct Malformed;

/// The calls of one frame.
pub struct Reader<'a> {
    rest: &'a [u8],
}

impl<'a> Reader<'a> {
    pub fn new(frame: &'a [u8]) -> Self {
        Reader { rest: frame }
    }

    pub fn is_empty(&self) -> bool {
        self.rest.is_empty()
    }

    fn take(&mut self, count: usize) -> Result<&'a [u8], Malformed> {
        let (first, rest) = self.rest.split_at_checked(count).ok_or(Malformed)?;
        self.rest = rest;
        Ok(first)
    }

    fn array<const N: usize>(&mut self) -> Result<[u8; N], Malformed> {
        self.take(N)?.try_into().map_err(|_| Malformed)
    }

    pub fn u8(&mut self) -> Result<u8, Malformed> {
        Ok(self.array::<1>()?[0])
    }

    pub fn bool(&mut self) -> Result<bool, Malformed> {
        match self.u8()? {
            0 => Ok(false),
            1 => Ok(true),
            _ => Err(Malformed),
        }
    }

    pub fn u32(&mut self) -> Result<u32, Malformed> {
        Ok(u32::from_le_bytes(self.array()?))
    }

    pub fn u64(&mut self) -> Result<u64, Malformed> {
        Ok(u64::from_le_bytes(self.array()?))
    }

    pub fn usize(&mut self) -> Result<usize, Malformed> {
        usize::try_from(self.u64()?).map_err(|_| Malformed)
    }

    pub fn bytes(&mut self) -> Result<&'a [u8], Malformed> {
        let length = self.u32()?;
        self.take(usize::try_from(length).map_err(|_| Malformed)?)
    }

    pub fn text(&mut self) -> Result<&'a str, Malformed> {
        std::str::from_utf8(self.bytes()?).map_err(|_| Malformed)
    }
}

/// Handles are numbers that the compiler chose, one after another.
#[derive(Default)]
pub struct Number(u64);

impl Hasher for Number {
    fn finish(&self) -> u64 {
        self.0
    }

    fn write(&mut self, bytes: &[u8]) {
        for &byte in bytes {
            self.write_u32(u32::from(byte));
        }
    }

    fn write_u32(&mut self, value: u32) {
        self.0 = (self.0.rotate_left(5) ^ u64::from(value)).wrapping_mul(0x9e37_79b9_7f4a_7c15);
    }
}

/// The values of one opaque type.
pub struct Table<T>(HashMap<u32, T, BuildHasherDefault<Number>>);

impl<T> Default for Table<T> {
    fn default() -> Self {
        Table(HashMap::default())
    }
}

impl<T> Table<T> {
    /// A handle that is in use is never given another value.
    pub fn put(&mut self, handle: u32, value: T) -> Result<(), Malformed> {
        match self.0.entry(handle) {
            std::collections::hash_map::Entry::Vacant(free) => {
                free.insert(value);
                Ok(())
            }
            std::collections::hash_map::Entry::Occupied(_) => Err(Malformed),
        }
    }

    pub fn take(&mut self, handle: u32) -> Result<T, Malformed> {
        self.0.remove(&handle).ok_or(Malformed)
    }

    pub fn get(&self, handle: u32) -> Result<&T, Malformed> {
        self.0.get(&handle).ok_or(Malformed)
    }

    pub fn get_mut(&mut self, handle: u32) -> Result<&mut T, Malformed> {
        self.0.get_mut(&handle).ok_or(Malformed)
    }
}

/// An answer: its bytes go behind their length.
#[derive(Default)]
pub struct Writer(pub Vec<u8>);

impl Writer {
    fn answer(&mut self, value: &[u8]) {
        let length = u32::try_from(value.len()).expect("an answer is below 4 GiB");
        self.0.extend_from_slice(&length.to_le_bytes());
        self.0.extend_from_slice(value);
    }

    pub fn bytes(&mut self, value: &[u8]) {
        self.answer(value);
    }

    pub fn bool(&mut self, value: bool) {
        self.answer(&[u8::from(value)]);
    }

    pub fn u32(&mut self, value: u32) {
        self.answer(&value.to_le_bytes());
    }

    pub fn u64(&mut self, value: u64) {
        self.answer(&value.to_le_bytes());
    }

    pub fn usize(&mut self, value: usize) {
        self.u64(value as u64);
    }
}
