#!/bin/bash
# run.sh: runs each program in built/ and compares what it writes and its exit code with NAME.out and NAME.status.
# Experimental: nothing about arm64 Linux is verified.
cd "$(dirname "$0")" || exit 2
uname -m
getconf PAGE_SIZE
failed=0
for program in built/*; do
  name=$(basename "$program")
  chmod +x "$program"
  said=$("./$program" 2>&1)
  status=$?
  if [ "$said" = "$(cat "$name.out")" ] && [ "$status" = "$(cat "$name.status")" ]; then
    echo "ok $name"
  else
    echo "FAILED $name: exit $status, wrote: $said"
    failed=1
  fi
done
exit $failed
