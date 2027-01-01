// SPDX-License-Identifier: Apache-2.0
// Compiled with start.c, a library whose runtime can't start.
#include <errno.h>
#include <pthread.h>
int rattle_build_start(int count, char **args, char **environment) { return 0; }
// The library's own words call this one instead of libSystem's. Hidden, so that nothing else in the process does.
__attribute__((visibility("hidden"))) int pthread_create(pthread_t *thread, const pthread_attr_t *attributes, void *(*start)(void *), void *argument) { return EAGAIN; }
