#!/bin/bash
# boot.sh KERNEL CPU: boots KERNEL on a CPU (QEMU's name of it) once in QEMU (no hardware help) with BusyBox, which runs run.sh on built/ beside this,
# the tests that have to do with pages. So they run on that kernel's size of page.
here=$(cd "$(dirname "$0")" && pwd) || exit 2
kernel=$(realpath "$1") || exit 2
root=$(mktemp -d)
mkdir -p "$root/bin" "$root/dev" "$root/proc" "$root/sys" "$root/tmp" "$root/etc"
cp "$(command -v busybox)" "$root/bin/busybox"
for applet in sh mount ip cat cmp cd chmod date diff sleep getconf grep head mkdir mktemp poweroff rm timeout uname wc; do
  ln -s busybox "$root/bin/$applet"
done
cp "$here/run.sh" "$root/run.sh"
cp -r "$here/built" "$root/built"
cat > "$root/init" <<'INIT'
#!/bin/sh
export PATH=/bin
mount -t devtmpfs dev /dev
mount -t proc proc /proc
mount -t sysfs sys /sys
mount -t tmpfs tmp /tmp
exec < /dev/null > /dev/console 2>&1
ip link set lo up
# The runner's time: not every kernel here reads the machine's clock.
date -s @$(cat /now) > /dev/null
SELECT=pages PROGRAM_SECONDS=120 sh /run.sh /built
echo "run.sh ended with $?"
poweroff -f
INIT
chmod +x "$root/init"
date +%s > "$root/now"
(cd "$root" && find . | cpio -o -H newc --quiet -R 0:0) > "$root.cpio"
timeout 2400 qemu-system-aarch64 -M virt -cpu "${2:-max}" -smp 4 -m 3072 -nographic -no-reboot -kernel "$kernel" \
  -initrd "$root.cpio" -append "console=ttyAMA0 panic=-1 rdinit=/init loglevel=3" | tee boot.log
grep -q "run.sh ended with 0" boot.log
