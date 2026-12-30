# shellcheck shell=sh
# SPDX-License-Identifier: Apache-2.0
# What the commands of the Linux package share. Sets `root`, the package's folder, and checks the processor.

self=$(readlink -f "$0")
root=$(dirname "$(dirname "$self")")

# The compiler, and what it compiles, are for x86-64-v3. Without its instructions they would end with "Illegal
# instruction". RATTLE_CPUINFO is for the test of this message.
cpuinfo=${RATTLE_CPUINFO:-/proc/cpuinfo}
if [ -r "$cpuinfo" ]; then
  for feature in avx2 bmi2 fma; do
    if ! grep -qw "$feature" "$cpuinfo"; then
      echo "$(basename "$0"): this processor lacks $feature. Rattle needs an x86-64 processor with AVX2" >&2
      echo "(Intel from 2013, AMD from 2015). In a virtual machine, pass the host's processor through." >&2
      exit 2
    fi
  done
fi

# RATTLE_FAST=1: the compiler built at -O3 (install.sh --fast), whose crates aren't verified. Proof results are kept
# under the compiler's sha256, so the two never share one.
compiler=$root/compiler/rattle
if [ "${RATTLE_FAST:-0}" = 1 ]; then
  compiler=$root/compiler/rattle-fast
  if [ ! -x "$compiler" ]; then
    echo "$(basename "$0"): RATTLE_FAST=1, and there is no compiler built at -O3 here (install.sh --fast)" >&2
    exit 2
  fi
fi
