// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// From tests/library/paths/every_short_path.rt, for the Windows trial: what goes into its first sum, a line for each
// path, so that the first path that differs from Rust can be seen. EXPERIMENTAL: nothing about Windows is verified.

use std::path::{Path, PathBuf};

fn main() {
    // Every path of up to six of these bytes.
    let mut paths = vec![String::new()];
    let mut start = 0;
    for _ in 0..6 {
        let end = paths.len();
        for index in start..end {
            for added in ['/', '.', 'a'] {
                paths.push(format!("{}{added}", paths[index]));
            }
        }
        start = end;
    }

    for text in &paths {
        let path = Path::new(text);
        let mut line = format!("{text:?}: parent {:?} name {:?} stem {:?}", path.parent(), path.file_name(), path.file_stem());
        line += &format!(" extension {:?} components {:?}", path.extension(), path.components().collect::<Vec<_>>());
        let mut ends = path.components();
        while let Some(first) = ends.next() {
            line += &format!(" first {first:?} rest {:?}", ends.as_path());
            let last = ends.next_back();
            line += &format!(" last {last:?} rest {:?}", ends.as_path());
        }
        let mut owned = PathBuf::from(text);
        let popped = owned.pop();
        line += &format!(" popped {popped} {owned:?}");
        println!("{line}");
    }
}
