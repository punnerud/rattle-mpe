#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# fast.sh: the x86-64 Linux compiler built at -O3, in the steps of ../../bootstrap.sh, a stage at a time.
#
#   fast.sh base SEED        builds stage 2 (the released compiler, as tools/ci-proofs/build.sh does) from this checkout
#                            with the older rattle SEED, and puts it in build/fast/base with what later stages need
#   fast.sh stage 3|4|5      builds that stage into build/fast/stageN from the one before
#   fast.sh same A B         fails unless the two folders hold the same files with the same bytes
#   fast.sh sum base SEED    prints the sum of what the stage is made from: its sources and the compiler before it
#   fast.sh sum 3|4|5
#   fast.sh report NAME      prints NAME's steps: how many of each, their time and the largest one's memory
#
# Stage 3 is a dev build of the compiler by stage 2, fast enough to run O3; stage 4 is the compiler at -O3, by stage 3;
# stage 5 is that again, by stage 4. 4 and 5 have to be the same bytes, and 5 is the compiler. Stages 1 and 2 are inside
# `base`. Nothing here is proved or verified, and that the compiler builds itself to the same bytes proves nothing.
#
# A stage goes on where it ended: each step that succeeded leaves a mark in build/fast/stageN.done, and is not run
# again. After FAST_DEADLINE seconds (default 18000) no new step is started, and the status is 75. JOBS steps run at
# once (default: the processors). A step that fails is tried once more, alone.
set -euo pipefail
usage() { sed -n '3,18p' "$0" >&2; exit 2; }
[ $# -ge 1 ] || usage
here=$(cd "$(dirname "$0")" && pwd -P)
[ "${1:-}" != base ] || [ $# != 2 ] || seed=$(realpath "$2")
[ "${1:-}" != sum ] || [ "${2:-}" != base ] || [ $# != 3 ] || seed=$(realpath "$3")
cd "$here/../.."
export LC_ALL=C
fast=$PWD/build/fast
jobs_at_once=${JOBS:-$(nproc 2> /dev/null || echo 2)}
deadline=${FAST_DEADLINE:-18000}
o3=(-O3 --profile compiler/cli/rattle/profile.txt)

die() { echo "fast.sh: error: $*" >&2; exit 1; }
say() { echo "$(date -u +%T) $*"; }

# The sum of the tracked files that a build of the compiler reads. Texts and tests are left out, and so are the
# scripts of the stages, so that a mend of them doesn't build the stages again; a stage's options are in its own sum.
sources_sum() {
  git ls-files -s -- compiler library bootstrap bazel logic antt third_party tools/ci-proofs/build.sh ../antt ../x86-model |
    awk -F '\t' '$2 !~ /\.md$/ && $2 !~ /^(compiler|library)\/.*\/tests\//' | sha256sum | cut -c 1-64
}

sum_of_stage() { # base|3|4|5
  {
    echo "stage $1"
    sources_sum
    case $1 in
      base) sha256sum < "$seed" ;;
      3) sha256sum < "$fast/base/rattle"; sha256sum < "$fast/base/image" ;;
      4 | 5) sha256sum < "$fast/stage$(($1 - 1))/rattle"; sha256sum < "$fast/base/image"; echo "${o3[*]}" ;;
      *) usage ;;
    esac
  } | sha256sum | cut -c 1-32
}

report() { # NAME
  local times=$fast/$1.times
  [ -f "$times" ] || die "no times of $1"
  echo "| $1 step | steps | seconds, summed | largest memory, MB | the largest |"
  echo "|---|---|---|---|---|"
  awk -F '\t' 'NF == 5 { n[$2]++; s[$2] += $3; if ($4 + 0 > m[$2]) { m[$2] = $4; c[$2] = $1 } if ($5 != 0) bad++ }
    END { for (k in n) printf "| %s | %d | %.0f | %.0f | %s |\n", k, n[k], s[k], m[k] / 1024, c[k]
          if (bad) printf "\n%d step(s) ended with a status other than 0 (a second try counts too)\n", bad }' "$times"
}

build_base() {
  [ "$(uname -sm)" = "Linux x86_64" ] || die "this is for x86-64 Linux"
  [ ! -e build ] || die "rattle/build is there already, and nothing of an earlier build may be used"
  local out
  out=$(mktemp -d)
  mkdir -p "$out/times"
  # build.sh refuses a build folder, so the times are written outside it until it is done.
  RUN_UNDER="$here/time-step.sh" FAST_TIMES=$out/times/base.times tools/ci-proofs/build.sh "$seed" "$out/tools"
  mkdir -p "$fast/base"
  install "$out/tools/rattle" "$fast/base/rattle"
  cp -R build/compiler "$fast/base/generated"
  cp build/cargo/x86_64-unknown-linux-musl/release/image "$fast/base/image"
  cp "$out/times/base.times" "$fast/base.times"
  rm -rf "$out"
}

# Puts what `base` kept where steps.sh reads it.
lay_out_base() {
  [ -x "$fast/base/rattle" ] && [ -f "$fast/base/image" ] || die "no base stage in $fast/base"
  rm -rf build/compiler
  cp -R "$fast/base/generated" build/compiler
  mkdir -p "$(dirname "$image")"
  cp "$fast/base/image" "$image"
}

late() { [ "$SECONDS" -ge "$deadline" ]; }
throttle() { while [ "$(jobs -rp | wc -l)" -ge "$jobs_at_once" ]; do wait -n || true; done; }
marked() { [ -e "$marks/$1" ]; }

interface_of() { # CRATE
  local layouts
  layouts=$dir/$(name "$1")
  source_step "$previous" "$dir" "$1" interface --codegen-output "$layouts.rtc" || return 1
  require_plain_files "$layouts.rtc"
  mv "$layouts.rtc" "$layouts.codegen-interface" && touch "$marks/$(name "$1").interface"
}
bodies_of() { source_step "$previous" "$dir" "$1" bodies && touch "$marks/$(name "$1").bodies"; }
object_of() { optimize_crate "$previous" "$dir" "$1" "${words[@]}" && touch "$marks/$(name "$1").object"; }

build_stage() { # 3|4|5
  local n=$1 crate all words=() unfinished=
  dir=$fast/stage$n marks=$fast/stage$n.done
  case $n in
    3) previous=$fast/base/rattle ;;
    4 | 5) previous=$fast/stage$((n - 1))/rattle; words=("${o3[@]}") ;;
    *) usage ;;
  esac
  [ -x "$previous" ] || die "no compiler $previous"
  lay_out_base
  mkdir -p "$dir" "$marks"
  export RUN_UNDER="$here/time-step.sh" FAST_TIMES=$fast/stage$n.times
  all=$(crates compiler/cli/rattle)

  say "stage $n: interfaces and bodies, by $previous"
  for crate in $all; do
    late && break
    marked "$(name "$crate").interface" || interface_of "$crate" || die "the interface of $crate failed"
    marked "$(name "$crate").bodies" || { throttle; bodies_of "$crate" & }
  done
  wait
  for crate in $all; do
    marked "$(name "$crate").interface" || { unfinished=yes; continue; }
    marked "$(name "$crate").bodies" && continue
    late && { unfinished=yes; continue; }
    say "bodies of $crate once more, alone"
    bodies_of "$crate" || die "the bodies of $crate failed twice"
  done
  [ -z "$unfinished" ] || { say "stage $n: time is up before all bodies were made"; exit 75; }

  say "stage $n: objects ${words[*]}"
  for crate in $all; do
    late && break
    marked "$(name "$crate").object" || { throttle; object_of "$crate" & }
  done
  wait
  for crate in $all; do
    marked "$(name "$crate").object" && continue
    late && { say "stage $n: time is up before all objects were made"; exit 75; }
    say "object of $crate once more, alone"
    object_of "$crate" || die "the object of $crate failed twice"
  done

  say "stage $n: link"
  link "$previous" "$dir" rattle --image "$image"
  "$dir/rattle" --help > /dev/null || die "stage $n's compiler doesn't run"
  touch "$marks/linked"
  (cd "$dir" && sha256sum rattle)
}

case $1 in
  base) [ $# = 2 ] || usage; source bootstrap/steps.sh; build_base ;;
  stage) [ $# = 2 ] || usage; source bootstrap/steps.sh; build_stage "$2" ;;
  same)
    [ $# = 3 ] || usage
    diff --recursive --brief "$2" "$3" || die "$2 and $3 differ"
    echo "$2 and $3 are the same: $(find "$2" -type f | wc -l) files" ;;
  sum) [ $# -ge 2 ] || usage; sum_of_stage "$2" ;;
  report) [ $# = 2 ] || usage; report "$2" ;;
  *) usage ;;
esac
