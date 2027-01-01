// Copyright 2026 Rattle Foundation contributors
// What libSystem's nanosleep itself does with no time to sleep.
#include <errno.h>
#include <stdio.h>
#include <time.h>
int main(void) {
    const struct timespec *volatile none = NULL;
    errno = 0;
    int answer = nanosleep(none, NULL);
    printf("libSystem nanosleep(NULL) returned %d, errno %d (EFAULT is %d, EINVAL is %d)\n", answer, errno, EFAULT, EINVAL);
    return 0;
}
