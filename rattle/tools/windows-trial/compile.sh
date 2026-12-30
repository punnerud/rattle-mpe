# SPDX-License-Identifier: Apache-2.0
# For build.sh and linker.sh, after bootstrap/steps.sh: its `compile`, but with at most as many object steps at once as
# there are processors, as tools/ci-proofs does.
compile() {
  local crate job jobs=() layouts
  for crate in $(crates "$3"); do
    [ ${#jobs[@]} -lt "$(processors)" ] || { wait "${jobs[0]}"; jobs=("${jobs[@]:1}"); }
    source_step "$1" "$2" "$crate" object &
    jobs+=($!)
    layouts=$2/$(name "$crate")
    source_step "$1" "$2" "$crate" interface --codegen-output "$layouts.rtc"
    require_plain_files "$layouts.rtc"
    mv --no-target-directory "$layouts.rtc" "$layouts.codegen-interface"
  done
  for job in "${jobs[@]}"; do wait "$job"; done
}
