// SPDX-License-Identifier: Apache-2.0
// behave CASE: how a library starts in the cases that are hard. Each prints what it saw, and check.sh compares that
// with what start.c did when it was all C (`behave.expected`). The alarm ends a start that hangs.
#include "rattle.h"
#include <assert.h>
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

extern void rattle_build_park(void);
#define spawn(t, f, x) ((create *)dlsym(RTLD_NEXT, "pthread_create"))(t, NULL, f, x)
static const char *mode;

// The library's words call this one instead of libSystem's. The threads of this file are made by `spawn`.
typedef int create(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
int pthread_create(pthread_t *t, const pthread_attr_t *a, void *(*f)(void *), void *x) {
    if (!strcmp(mode, "nothread")) { usleep(50000); return EAGAIN; }
    return ((create *)dlsym(RTLD_NEXT, "pthread_create"))(t, a, f, x);
}

int rattle_build_start(int argc, char **argv, char **envp) {
    if (!strcmp(mode, "again")) { printf("from the start thread:\n"); fflush(stdout); printf("answered %d\n", rattle_library_init()); fflush(stdout); }
    usleep(200000);
    if (!strcmp(mode, "fails")) return 7;
    rattle_build_park();
    return 0;
}

static void *call(void *out) { *(int *)out = rattle_library_init(); return NULL; }

int main(int argc, char **argv) {
    mode = argv[1];
    alarm(5);
    if (!strcmp(mode, "many") || !strcmp(mode, "nothread") || !strcmp(mode, "fails")) {
        pthread_t t[32]; int status[32];
        for (int i = 0; i < 32; i++) assert(!spawn(&t[i], call, &status[i]));
        for (int i = 0; i < 32; i++) assert(!pthread_join(t[i], NULL));
        for (int i = 1; i < 32; i++) assert(status[i] == status[0]);
        int later = rattle_library_init();
        printf("%s: all %d, later %d\n", mode, status[0], later);
        return later != status[0];
    }
    if (!strcmp(mode, "cancel")) {
        pthread_t first, second; int a = -1, b = -1; void *end;
        assert(!spawn(&first, call, &a));
        usleep(20000);
        assert(!spawn(&second, call, &b));
        usleep(20000);
        pthread_cancel(second);
        pthread_cancel(first);
        pthread_join(first, &end); pthread_join(second, &end);
        printf("cancel: first %d, second %d, later %d\n", a, b, rattle_library_init());
        return 0;
    }
    if (!strcmp(mode, "fork-before") || !strcmp(mode, "fork-during") || !strcmp(mode, "fork-after")) {
        pthread_t t; int a = -1;
        if (!strcmp(mode, "fork-during")) { assert(!spawn(&t, call, &a)); usleep(50000); }
        if (!strcmp(mode, "fork-after")) assert(!rattle_library_init());
        fflush(stdout);
        pid_t child = fork();
        if (!child) { alarm(2); _exit(40 + rattle_library_init()); }
        int how; assert(waitpid(child, &how, 0) == child);
        if (WIFEXITED(how)) printf("%s: child answered %d\n", mode, WEXITSTATUS(how) - 40);
        else printf("%s: child ended by signal %d\n", mode, WTERMSIG(how));
        printf("parent %d\n", rattle_library_init());
        return 0;
    }
    int status = rattle_library_init();
    printf("%s: %d\n", mode, status);
    return 0;
}
