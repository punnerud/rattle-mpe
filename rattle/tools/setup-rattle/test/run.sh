#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# run.sh cold|warm|changed, in a copy of this folder, after setup-rattle. $PROVE is true or false. Times go to the run's
# summary. changed: the sources were edited before setup-rattle ran, so only an earlier cache can have been restored.
set -euo pipefail
phase=$1
words=()
[ "${PROVE:-false}" != true ] || words=(--prove)
note() { echo "$*"; echo "$*" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"; }
# build INPUT ANSWER WHAT: builds, runs, and wants the program's exit status to be ANSWER.
build() {
  local input=$1 answer=$2 start=$SECONDS got=0
  rm -rf out
  rattle-ci ${words[@]+"${words[@]}"} "$input" out/program
  note "$RATTLE_CI_SYSTEM prove=${PROVE:-false} $phase, $3: $((SECONDS - start)) s"
  ./out/program || got=$?
  [ $got = "$answer" ] || { echo "::error::$3: the program answered $got, not $answer"; exit 1; }
}
case $phase in
  cold)
    build app.crates 42 "first build"
    build include/main.rt 1 "included file, first build"
    # x86-64 Linux proves here; its unproved build is another path through rattle-ci.
    [ "$RATTLE_CI_SYSTEM ${PROVE:-false}" != "linux-x64 true" ] || { words=(); build app.crates 42 "unproved build"; } ;;
  warm)
    build app.crates 42 "same sources"
    build include/main.rt 1 "included file, same"
    printf 'two' > include/word.txt
    build include/main.rt 2 "included file changed"
    perl -pi -e 's/next\(41\)/next(40)/' app/src/main.rt
    build app.crates 41 "source changed"
    perl -pi -e 's/next\(40\)/next(42)/' app/src/main.rt
    rm -rf out
    if [ "${PROVE:-false}" = true ]; then
      start=$SECONDS
      ! rattle-ci --prove app.crates out/program || { echo "::error::the broken contract was accepted"; exit 1; }
      [ ! -e out/program ] || { echo "::error::a program was left"; exit 1; }
      note "$RATTLE_CI_SYSTEM warm, broken contract: refused after $((SECONDS - start)) s"
    elif [ "$RATTLE_CI_SYSTEM" != linux-x64 ] && [ "$RATTLE_CI_SYSTEM" != macos-arm64 ]; then
      ! rattle-ci --prove app.crates out/program || { echo "::error::--prove was taken"; exit 1; }
      note "$RATTLE_CI_SYSTEM warm: --prove is refused, this release can't prove"
    fi ;;
  changed)
    build app.crates 41 "source changed before the cache was restored" ;;
  *) echo "run.sh cold|warm|changed" >&2; exit 2 ;;
esac
