#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# time-step.sh COMPILER STEP WORD..: runs a step of the compiler (as steps.sh's RUN_UNDER) and adds a line to
# $FAST_TIMES: crate, step, seconds, peak KiB and status, tab-separated. Needs GNU time.
crate='?' previous=
for word in "$@"; do
  [ "$previous" != --crate-name ] || crate=$word
  previous=$word
done
exec "${FAST_TIME:-/usr/bin/time}" -a -o "$FAST_TIMES" -f "$crate	$2	%e	%M	%x" "$@"
