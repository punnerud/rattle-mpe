// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Calls that close a circle. Each is the function that it names, after a look at the stack; the translation to Lean ties them.
//! Changed for Rattle: only the calls of the translated modules.
use crate::prelude::*;

macro_rules! knot {
    ($($name:ident = $md:ident::$f:ident($($a:ident: $t:ty),*) $(-> $r:ty)?;)*) => {$(
        #[inline]
        pub fn $name(m: &mut M, $($a: $t),*) $(-> $r)? {
            crate::advice::stack(&m.adv);
            crate::$md::$f(m, $($a),*)
        }
    )*};
}

knot! {
    env_value = env::value(e: &Env, t: T) -> T;

    subst = open_text::subst(lv: T, t: T, s: T) -> T;
}
