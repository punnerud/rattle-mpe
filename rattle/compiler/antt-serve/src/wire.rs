// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Reading calls, keeping what they name, and writing answers.

use std::collections::HashMap;
use std::collections::hash_map::Entry;
use std::hash::BuildHasherDefault;
use std::hash::Hasher;
use std::sync::Arc;
use std::sync::Condvar;
use std::sync::Mutex;
use std::time::Duration;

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

impl Writer {
    pub fn names(&mut self, names: &antt_facade::Names) {
        let mut all = Vec::new();
        put_names(&mut all, names);
        self.answer(&all);
    }

    pub fn product(&mut self, product: &antt_facade::Product) {
        let mut all = Vec::new();
        put_text(&mut all, product.variable());
        put_count(&mut all, product.count());
        for index in 0..product.count() {
            put_text(&mut all, product.head(index));
            put_count(&mut all, product.start(index));
            put_count(&mut all, product.end(index));
        }
        self.answer(&all);
    }

    pub fn parsed(&mut self, parsed: &antt_facade::Parsed) {
        let mut all = Vec::new();
        put_count(&mut all, parsed.count());
        for part in 0..parsed.count() {
            put_number(&mut all, parsed.kind(part));
            put_text(&mut all, parsed.name(part));
            put_number(&mut all, parsed.first(part));
            put_number(&mut all, parsed.child_count(part));
        }
        self.answer(&all);
    }

    pub fn fingerprint(&mut self, fingerprint: &antt_facade::Fingerprint) {
        let mut all = Vec::new();
        for index in 0..4 {
            all.extend_from_slice(&fingerprint.word(index).to_le_bytes());
        }
        self.answer(&all);
    }

    /// An accepted report has no errors to ask for, and a refused one nothing else.
    pub fn report(&mut self, report: &antt_facade::Report) {
        let mut all = vec![u8::from(report.is_accepted())];
        if report.is_accepted() {
            put_data(&mut all, report.interface());
            put_names(&mut all, &report.axioms());
            put_count(&mut all, report.computed_count());
            for index in 0..report.computed_count() {
                put_data(&mut all, report.computed(index));
            }
        } else {
            put_count(&mut all, report.error_count());
            for index in 0..report.error_count() {
                let error = report.error(index);
                put_number(&mut all, error.location_id());
                all.push(u8::from(error.has_range()));
                put_number(&mut all, error.start());
                put_number(&mut all, error.end());
                all.push(u8::from(error.is_undefined()));
                put_text(&mut all, error.message());
            }
        }
        self.answer(&all);
    }
}

fn put_number(all: &mut Vec<u8>, value: u32) {
    all.extend_from_slice(&value.to_le_bytes());
}

fn put_count(all: &mut Vec<u8>, value: usize) {
    put_number(all, u32::try_from(value).expect("a count is below 4 G"));
}

fn put_data(all: &mut Vec<u8>, value: &[u8]) {
    put_count(all, value.len());
    all.extend_from_slice(value);
}

fn put_text(all: &mut Vec<u8>, value: &str) {
    put_data(all, value.as_bytes());
}

fn put_names(all: &mut Vec<u8>, names: &antt_facade::Names) {
    put_count(all, names.count());
    for index in 0..names.count() {
        put_text(all, names.get(index));
    }
}

/// How long a stream waits for the others' parts. Longer than that is a fault, not a slow part.
const PATIENCE: Duration = Duration::from_secs(1800);

/// The `Parts`: the only values that more than one stream uses. A stream may name one only after the stream that
/// made it was answered, and the stream that adds them says how many were finished, and waits for that many.
#[derive(Default)]
pub struct Shared {
    all: Mutex<HashMap<u32, (Arc<antt_facade::Parts>, u32)>>,
    finished: Condvar,
}

impl Shared {
    pub fn put(&self, handle: u32, parts: antt_facade::Parts) -> Result<(), Malformed> {
        let mut all = self.all.lock().map_err(|_| Malformed)?;
        match all.entry(handle) {
            Entry::Vacant(free) => {
                free.insert((Arc::new(parts), 0));
                Ok(())
            }
            Entry::Occupied(_) => Err(Malformed),
        }
    }

    pub fn get(&self, handle: u32) -> Result<Arc<antt_facade::Parts>, Malformed> {
        let all = self.all.lock().map_err(|_| Malformed)?;
        all.get(&handle).map(|it| it.0.clone()).ok_or(Malformed)
    }

    /// One part is in. Its user holds the `Parts` no more.
    pub fn finished(&self, handle: u32) -> Result<(), Malformed> {
        let mut all = self.all.lock().map_err(|_| Malformed)?;
        all.get_mut(&handle).ok_or(Malformed)?.1 += 1;
        self.finished.notify_all();
        Ok(())
    }

    /// Waits until `count` parts are in, and gives the `Parts` to the one who adds or drops them.
    pub fn take(&self, handle: u32, count: u32) -> Result<antt_facade::Parts, Malformed> {
        let all = self.all.lock().map_err(|_| Malformed)?;
        let waiting = |all: &mut HashMap<u32, (Arc<antt_facade::Parts>, u32)>| {
            all.get(&handle).is_some_and(|it| it.1 < count)
        };
        let waited = self.finished.wait_timeout_while(all, PATIENCE, waiting);
        let (mut all, _) = waited.map_err(|_| Malformed)?;
        match all.remove(&handle) {
            Some((parts, done)) if done == count => Arc::into_inner(parts).ok_or(Malformed),
            _ => Err(Malformed),
        }
    }
}
