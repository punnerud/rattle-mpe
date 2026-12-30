#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# fast-compare.sh bytes|prove OUT: holds the compiler built at -O3 (F, build/fast/stage5/rattle) against the released
# one (A, build/fast/base/rattle, stage 2 of the same checkout), after fast.sh. OUT is a new folder.
#
#   bytes   every crate of the compiler, the standard library and a set of programs, built by both, have to be the same
#           bytes; and the wall time of the standard library from nothing (ROUNDS_STD rounds, default 3) and of a hello
#           (ROUNDS_HELLO, default 7), A and F in turns
#   prove   LINUX.md's example with --prove by both, the same bytes; wall time from an empty cache (once each) and with
#           the library proved already (ROUNDS_PROVE rounds, default 3), in turns
#
# The times are of one machine that others may use: compare them only within a run.
set -euo pipefail
[ $# = 2 ] || { sed -n '3,13p' "$0" >&2; exit 2; }
what=$1
[ ! -e "$2" ] || { echo "error: $2 is there already" >&2; exit 2; }
mkdir -p "$2"; out=$(cd "$2" && pwd -P)
cd "$(dirname "$0")/../.."
export LC_ALL=C
fast=$PWD/build/fast
A=$fast/base/rattle F=$fast/stage5/rattle
[ -x "$A" ] && [ -x "$F" ] || { echo "error: no $A or no $F" >&2; exit 2; }
die() { echo "fast-compare.sh: error: $*" >&2; exit 1; }
compiler() { [ "$1" = A ] && echo "$A" || echo "$F"; }
order() { [ $(($1 % 2)) = 1 ] && echo "A F" || echo "F A"; }
# timed WHAT WHO ROUND COMMAND..: a line in $out/times.tsv
timed() {
  local what=$1 who=$2 round=$3 status=0
  shift 3
  /usr/bin/time -o "$out/time" -f '%e	%M' "$@" > "$out/$what.$who.$round.log" 2>&1 || status=$?
  [ $status = 0 ] || { tail -30 "$out/$what.$who.$round.log"; die "$what by $who failed (status $status)"; }
  printf '%s\t%s\t%s\t%s\n' "$what" "$who" "$round" "$(cat "$out/time")" >> "$out/times.tsv"
}
printf 'job\tby\tround\tseconds\tpeak_kib\n' > "$out/times.tsv"

# A package's folder, as a user has it, with the compiler and the library that it built.
package() { # WHO
  python3 -B tools/linux/pack.py stage "$out/package-$1" --rattle "$(compiler "$1")" --library "$out/std/$1" > "$out/package-$1.log"
}

summary() {
  echo "| job | by | rounds | median seconds | least | most |"
  echo "|---|---|---|---|---|---|"
  tail -n +2 "$out/times.tsv" | sort -t '	' -k1,1 -k2,2 -k4,4n |
    awk -F '\t' 'function put() { if (n) printf "| %s | %s | %d | %.1f | %.1f | %.1f |\n", job, by, n, (t[int((n+1)/2)] + t[int(n/2)+1]) / 2, t[1], t[n] }
      $1 != job || $2 != by { put(); job = $1; by = $2; n = 0 } { t[++n] = $4 } END { put() }'
}

bytes() {
  local who round program name sources
  mkdir -p "$out/std" "$out/crates" "$out/programs"
  for round in $(seq 1 "${ROUNDS_STD:-3}"); do
    for who in $(order "$round"); do
      timed std "$who" "$round" tools/linux/build-library.sh "$(compiler "$who")" "$out/std/$who.$round"
    done
  done
  tools/linux/fast.sh same "$out/std/A.1" "$out/std/F.1"
  for who in A F; do mv "$out/std/$who.1" "$out/std/$who"; done

  for who in A F; do
    (
      source bootstrap/steps.sh
      # As steps.sh's compile, with no more object steps at once than there are processors.
      mkdir -p "$out/crates/$who"
      for crate in $(crates compiler/cli/rattle); do
        while [ "$(jobs -rp | wc -l)" -ge "$(processors)" ]; do wait -n; done
        source_step "$(compiler "$who")" "$out/crates/$who" "$crate" object &
        source_step "$(compiler "$who")" "$out/crates/$who" "$crate" interface --codegen-output "$out/crates/$who/$(name "$crate").rtc"
        mv "$out/crates/$who/$(name "$crate").rtc" "$out/crates/$who/$(name "$crate").codegen-interface"
      done
      wait
      [ "$(find "$out/crates/$who" -name '*.object' | wc -l)" = "$(crates compiler/cli/rattle | wc -l)" ] || die "an object by $who is missing"
    )
  done
  tools/linux/fast.sh same "$out/crates/A" "$out/crates/F"

  for who in A F; do package "$who"; done
  echo 'fn main() -> u8 { println!("Hello, world!"); 0 }' > "$out/programs/hello.rt"
  for round in $(seq 1 "${ROUNDS_HELLO:-7}"); do
    for who in $(order "$round"); do
      timed hello "$who" "$round" "$out/package-$who/bin/rattle-linux" "$out/programs/hello.rt" -o "$out/programs/hello.$who"
    done
  done
  cmp "$out/programs/hello.A" "$out/programs/hello.F" || die "hello differs"

  cp -R tools/linux/example "$out/programs/example"
  printf '%s\n' 'mylib mylib std' 'app app std mylib' > "$out/programs/example/app.crates"
  sources="$out/programs/example/app.crates"
  for program in tests/first_programs/*/src/main.rt; do sources="$sources $PWD/$program"; done
  : > "$out/programs.tsv"
  local same=0 refused=0 a f
  for program in $sources; do
    name=$(basename "$(dirname "$(dirname "$program")")")
    [[ $program != *.crates ]] || name=example
    a=0 f=0
    "$out/package-A/bin/rattle-linux" "$program" -o "$out/programs/$name.A" > "$out/programs/$name.A.log" 2>&1 || a=$?
    "$out/package-F/bin/rattle-linux" "$program" -o "$out/programs/$name.F" > "$out/programs/$name.F.log" 2>&1 || f=$?
    printf '%s\t%s\t%s\n' "$name" "$a" "$f" >> "$out/programs.tsv"
    [ $a = $f ] || die "$name: A ends with $a and F with $f"
    if [ $a = 0 ]; then
      cmp "$out/programs/$name.A" "$out/programs/$name.F" || die "$name differs"
      same=$((same + 1))
    else
      refused=$((refused + 1))
    fi
  done
  echo "programs: $same the same bytes, $refused that neither builds (programs.tsv)"
  [ $same -gt 0 ] || die "no program was built"
}

prove() {
  local who round
  mkdir -p "$out/std"
  for who in A F; do
    tools/linux/build-library.sh "$(compiler "$who")" "$out/std/$who" > "$out/std.$who.log" 2>&1
    package "$who"
    cp -R tools/linux/example "$out/example-$who"
    printf '%s\n' 'mylib mylib std' 'app app std mylib' > "$out/example-$who/app.crates"
  done
  proof() { # JOB WHO ROUND
    XDG_CACHE_HOME=$out/cache-$2 timed "$1" "$2" "$3" "$out/package-$2/bin/rattle-linux" "$out/example-$2/app.crates" --prove -o "$out/next.$2"
    grep -q 'the verdict holds' "$out/$1.$2.$3.log" || die "no verdict by $2 ($out/$1.$2.$3.log)"
  }
  for who in A F; do proof prove-cold "$who" 1; done
  cmp "$out/next.A" "$out/next.F" || die "the proved program differs"
  for round in $(seq 1 "${ROUNDS_PROVE:-3}"); do
    for who in $(order "$round"); do
      # Another source, so that the program's own steps run again.
      printf '\n// round %s\n' "$round" >> "$out/example-$who/app/src/main.rt"
      proof prove "$who" "$round"
    done
  done
  cmp "$out/next.A" "$out/next.F" || die "the proved program differs"
  echo "the proved program: the same bytes by both"
}

case $what in
  bytes) bytes ;;
  prove) prove ;;
  *) sed -n '3,13p' "$0" >&2; exit 2 ;;
esac
summary | tee "$out/summary.md"
