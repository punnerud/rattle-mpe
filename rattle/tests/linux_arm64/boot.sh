#!/bin/bash
# boot.sh KERNEL: boots KERNEL in QEMU (no hardware help), once for each program in built/ as its only process, and
# compares what the program writes and its exit code, which the kernel says when that process ends.
kernel=$(realpath "$1") || exit 2
cd "$(dirname "$0")" || exit 2
failed=0
for program in built/*; do
  name=$(basename "$program")
  root=$(mktemp -d)
  cp "$program" "$root/init"
  chmod +x "$root/init"
  mkdir "$root/dev"
  sudo mknod "$root/dev/console" c 5 1
  (cd "$root" && find . | cpio -o -H newc --quiet) > "$root.cpio"
  timeout 300 qemu-system-aarch64 -M virt -cpu max -m 1024 -nographic -no-reboot -kernel "$kernel" -initrd "$root.cpio" \
    -append "console=ttyAMA0 panic=-1 rdinit=/init loglevel=4" > "$name.boot" 2>&1
  code=$(printf '0x%08x' $(($(cat "$name.status") << 8)))
  if grep -qF "$(cat "$name.out")" "$name.boot" && grep -q "exitcode=$code" "$name.boot"; then
    echo "ok $name"
  else
    echo "FAILED $name:"
    tail -30 "$name.boot"
    failed=1
  fi
done
exit $failed
