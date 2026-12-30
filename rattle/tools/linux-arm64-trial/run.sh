#!/bin/sh
# run.sh BUILT [TIMES]: runs each program in BUILT TIMES times, as the original's test of it does, and compares what it
# writes and its status with NAME.out and NAME.status. A test that passes some times and not others is unstable, and
# counts as failed. With SELECT=pages it runs only the tests that have to do with pages (memory, heap, stacks,
# threads, thread locals, files, mapping, panics) and every tenth of the rest. It needs sh, cmp, grep and timeout,
# which BusyBox has too. EXPERIMENTAL: nothing about arm64 Linux is verified.
built=$(cd "$1" && pwd) || exit 2
times=${2:-1}
uname -m
getconf PAGE_SIZE 2>/dev/null
work=$(mktemp -d) || exit 2
pages='alloc|heap|mem|stack|recurs|overflow|deep|large|thread|local|tls|sync|mutex|lock|channel|atomic|map|file|library-io|library-paths|descriptors|panic|programs-linux|buffer|collections|vec'
passed=0
failed=0
unstable=0
left=0
others=0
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
  chmod +x "$test"
  wanted=$(cat "$expected")
  good=0
  bad=0
  run=0
  while [ "$run" -lt "$times" ]; do
    run=$((run + 1))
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
      exec timeout "${PROGRAM_SECONDS:-60}" "$test" "$@" < "$test.in" > "$work/output" 2> "$work/errors"
    ) 2> /dev/null
    status=$?
    if [ "$status" = "$wanted" ] && cmp -s "$test.out" "$work/output"; then
      good=$((good + 1))
    else
      bad=$((bad + 1))
      said="exit $status, not $wanted; it wrote $(wc -c < "$work/output") bytes: $(head -c 300 "$work/output") $(head -c 300 "$work/errors")"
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
    skipped=$((skipped + 1))
    echo "SKIPPED $its: $why"
  done < "$built/skipped.txt"
fi
echo "$passed passed, $failed failed ($unstable of them unstable), $skipped skipped (not built), $left left out of this set"
[ "$failed" = 0 ] && [ "$passed" != 0 ]
