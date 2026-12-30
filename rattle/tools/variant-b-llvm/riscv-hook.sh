#!/bin/bash
# riscv-hook.sh CRATES OUTPUT: tools/arm64-ladder/run.sh's compiler hook for riscv64 Linux (experimental,
# not verified): ladder-hook.sh, and as OUTPUT a script that runs the program under qemu-riscv64 (QEMU).
# Without a cross gcc nothing is linked and there is no OUTPUT: run.sh then says BUILD-FAIL "wrote no
# executable", which means that the program was lowered and compiled to an object.
# Variables: ladder-hook.sh's, and CROSS_CC (build.sh).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
manifest=$1 output=$2
folder=${LADDER_DIR:-$(dirname "$output")}
mkdir -p "$folder/vb"
program=$folder/vb/program
rm -f "$program" "$folder/vb/prog"
MIR_TARGET=x86_64-linux BUILD_TARGET=linux-riscv64 LADDER_DIR=$folder "$here/ladder-hook.sh" "$manifest" "$program"
[ -f "$program" ] || exit 0
qemu=$(command -v "${QEMU:-qemu-riscv64}") || { echo "error: no qemu-riscv64" >&2; exit 1; }
# qemu gives the program a stack of its own, of the size that `ulimit -s` says here.
cat > "$output" <<SCRIPT
#!/bin/bash
s=\$(ulimit -s)
[ "\$s" = unlimited ] && s=65536
QEMU_STACK_SIZE=\$((s * 1024)) exec "$qemu" -0 "\$0" "$program" "\$@"
SCRIPT
chmod +x "$output"
