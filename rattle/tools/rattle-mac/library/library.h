// SPDX-License-Identifier: Apache-2.0
// What the C files of one Rattle library call in panic.o, which `rattle link --panic-object` writes. Nothing here is for
// the library's users.
#ifndef RATTLE_LIBRARY_H
#define RATTLE_LIBRARY_H

#define HIDDEN __attribute__((visibility("hidden")))

// Starts this library, if no thread has, and waits until it has started or failed to: 0 or the error.
HIDDEN int rattle_library_start_this(void);

// Says on standard error why a call can't work, if that is because the library hasn't started.
HIDDEN void rattle_library_explain(void);
#endif
