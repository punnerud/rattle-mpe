// SPDX-License-Identifier: Apache-2.0
// The calls that start a Rattle library for C. Each library has a runtime of its own. A program that links several has
// one `rattle_library_init`, whichever the linker found first, so that one starts all of them. Finding the others is what
// this file does. Starting one library is written words in panic.o (`rattle_library_start_this`).
#include "rattle.h"
#include "library.h"
#include <dlfcn.h>
#include <errno.h>
#include <mach-o/dyld.h>
#include <mach-o/getsect.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

// How the libraries of a process find each other: each image has this in a section of its own. A later version may only
// add fields.
#define SEGMENT "__DATA"
#define SECTION "__rattle_lib"
#define MAGIC "rattle library"
struct library {
    char magic[16];
    int (*start)(void);
};

struct found {
    const struct library *library;
    struct found *next;
};

static pthread_once_t looked = PTHREAD_ONCE_INIT;
static pthread_mutex_t list_lock = PTHREAD_MUTEX_INITIALIZER;
static struct found *others;
static int look_error;

// panic.o has a pointer to this, so that `ld` takes this file out of an archive along with it.
HIDDEN __attribute__((used, section(SEGMENT "," SECTION))) struct library rattle_library_record = {
    MAGIC, rattle_library_start_this};

// dyld calls this for each image that is loaded, and later for each new one, before the image can be unloaded again.
// A Rattle library stays loaded for good (it has a thread local: `rattle link --pin-object`), so the pointer stays valid.
static void note(const struct mach_header *header, intptr_t slide) {
    unsigned long size = 0;
    const struct library *library =
        (const void *)getsectiondata((const struct mach_header_64 *)header, SEGMENT, SECTION, &size);
    if (!library || library == &rattle_library_record || size < sizeof *library) return;
    if (memcmp(library->magic, rattle_library_record.magic, sizeof library->magic)) return;
    struct found *found = malloc(sizeof *found);
    pthread_mutex_lock(&list_lock);
    if (found) {
        *found = (struct found){library, others};
        others = found;
    } else {
        look_error = ENOMEM;
    }
    pthread_mutex_unlock(&list_lock);
}

static void look(void) {
    _dyld_register_func_for_add_image(note);
}

static int start_all(void) {
    int first = rattle_library_start_this();
    int status = pthread_once(&looked, look);
    pthread_mutex_lock(&list_lock);
    if (!status) status = look_error;
    // Only the front of the list changes.
    struct found *found = others;
    pthread_mutex_unlock(&list_lock);
    if (!first) first = status;
    for (; found; found = found->next) {
        status = found->library->start();
        if (!first) first = status;
    }
    return first;
}

// Cancellation at cond_wait reacquires the mutex before unwinding.
// Defer it until after unlock so other initializers cannot be stranded.
static int uncancelled(int (*start_some)(void)) {
    int previous;
    int status = pthread_setcancelstate(PTHREAD_CANCEL_DISABLE, &previous);
    if (status) return status;
    status = start_some();
    pthread_setcancelstate(previous, NULL);
    return status;
}

int rattle_library_init(void) {
    return uncancelled(start_all);
}

// `library.sh` defines LIBRARY_INIT as the library's name and `_library_init`. It starts this library alone, so it
// needs nothing of the list of the others.
#ifdef LIBRARY_INIT
int LIBRARY_INIT(void) {
    return uncancelled(rattle_library_start_this);
}
#endif
