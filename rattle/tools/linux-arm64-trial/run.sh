#!/bin/sh
# run.sh BUILT [TIMES]: runs each program in BUILT TIMES times, as the original's test of it does, and compares what it
# writes and its status with NAME.out and NAME.status. A test that passes some times and not others is unstable, and
# counts as failed. With SELECT=pages it runs only the tests that have to do with pages (memory, heap, stacks,
# threads, atomics, thread locals, files, mapping, panics) and every tenth of the rest. It needs sh, cmp, grep and timeout,
# diff and date, which BusyBox has too. EXPERIMENTAL: nothing about arm64 Linux is verified.
built=$(cd "$1" && pwd) || exit 2
times=${2:-1}
uname -m
getconf PAGE_SIZE 2>/dev/null
work=$(mktemp -d) || exit 2
# A program that ends on a signal leaves no core: writing one of a large program can take longer than the test may.
ulimit -c 0
pages='alloc|heap|mem|stack|recurs|overflow|deep|large|thread|local|tls|sync|mutex|lock|channel|atomic|map|file|library-io|library-paths|descriptors|panic|programs-linux|buffer|collections|vec|sync|queue|counter|dekker'
passed=0
failed=0
unstable=0
left=0
others=0
elsewhere=0
for expected in "$built"/*.status; do
  test=${expected%.status}
  name=${test##*/}
  if [ "${SELECT:-}" = pages ] && ! echo "$name" | grep -qE "$pages"; then
    others=$((others + 1))
    if [ $((others % 10)) != 0 ]; then
      left=$((left + 1))
      continue
    fi
  fi
  # TCP's TCP_RTO_MAX_MS and TCP_RTO_MIN_US, which this test sets, came with Linux 6.15.
  if [ "$name" = programs-linux-tcp ]; then
    release=$(uname -r)
    major=${release%%.*}
    minor=${release#*.}
    minor=${minor%%.*}
    if [ "$major" -lt 6 ] || { [ "$major" = 6 ] && [ "$minor" -lt 15 ]; }; then
      elsewhere=$((elsewhere + 1))
      echo "SKIPPED $name: not for this machine: its Linux $release is older than 6.15"
      continue
    fi
  fi
  chmod +x "$test"
  wanted=$(cat "$expected")
  good=0
  bad=0
  run=0
  while [ "$run" -lt "$times" ]; do
    run=$((run + 1))
    began=$(date +%s)
    rm -rf "$work/scratch"
    mkdir "$work/scratch"
    (
      cd "$work/scratch" || exit 125
      set --
      while IFS= read -r word; do
        [ "$word" = @scratch ] && word=$work/scratch
        set -- "$@" "$word"
      done < "$test.args"
      while IFS= read -r variable; do export "$variable"; done < "$test.env"
      while IFS= read -r limit; do ulimit $limit || exit 125; done < "$test.limits"
      signal=$(cat "$test.signal")
      if [ -z "$signal" ]; then
        exec timeout "${PROGRAM_SECONDS:-60}" "$test" "$@" < "$test.in" > "$work/output" 2> "$work/errors"
      fi
      # As tests/defs.bzl does: the signal comes once the program has written something.
      rm -f "$work/output"
      timeout "${PROGRAM_SECONDS:-60}" "$test" "$@" < "$test.in" > "$work/output" 2> "$work/errors" &
      while [ ! -s "$work/output" ] && kill -0 $! 2> /dev/null; do sleep 0.01; done
      kill -"$signal" $!
      wait $!
    ) 2> /dev/null
    status=$?
    seconds=$(($(date +%s) - began))
    [ "$seconds" -lt 10 ] || echo "SLOW $name: $seconds s"
    if [ "$status" = "$wanted" ] && cmp -s "$test.out" "$work/output"; then
      good=$((good + 1))
    else
      bad=$((bad + 1))
      said="exit $status, not $wanted, after $seconds s; it wrote $(wc -c < "$work/output") bytes.
$(diff -u "$test.out" "$work/output" | head -n 30)
$(head -c 300 "$work/errors")"
    fi
  done
  if [ "$bad" = 0 ]; then
    passed=$((passed + 1))
  elif [ "$good" = 0 ]; then
    failed=$((failed + 1))
    echo "FAILED $name: $said"
  else
    failed=$((failed + 1))
    unstable=$((unstable + 1))
    echo "UNSTABLE $name ($bad of $times): $said"
  fi
done
skipped=0
if [ -f "$built/skipped.txt" ]; then
  while IFS="$(printf '\t')" read -r its why; do
    case $why in
      "not for this machine"*) elsewhere=$((elsewhere + 1)) ;;
      *) skipped=$((skipped + 1)) ;;
    esac
    echo "SKIPPED $its: $why"
  done < "$built/skipped.txt"
fi
echo "$passed passed, $failed failed ($unstable of them unstable), $skipped skipped (not built), $elsewhere not for this machine, $left left out of this set"
[ "$failed" = 0 ] && [ "$passed" != 0 ]
