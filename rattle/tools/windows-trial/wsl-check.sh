#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# wsl-check.sh: in Ubuntu under WSL, as a user without root, the released Linux package as README.md and
# tools/release/LINUX.md say: install, a first program, a proved program and one that is refused, remove. It tests the
# release that is published, not this checkout.
set -euo pipefail
step() { printf '\n== %s (%s s)\n' "$1" "$SECONDS"; }
fail() { echo "error: $1" >&2; exit 1; }

step "the system"
uname -srm
grep -m1 -o 'avx2' /proc/cpuinfo || echo "no avx2"
free -h | head -2
df -h "$HOME" | tail -1
mkdir -p "$HOME/first"
cd "$HOME/first"

step "install, as README.md says"
curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh

step "a first program, as README.md says"
echo 'fn main() -> u8 { println!("Hello from Rattle"); 0 }' > hello.rt
~/.local/bin/rattle-linux hello.rt -o hello
[ "$(./hello)" = "Hello from Rattle" ] || fail "hello printed something else"
echo "Hello from Rattle"

step "rattle --version"
~/.local/bin/rattle --version

step "a proved program that prints, as LINUX.md says"
printf '%s\n' '#[unconfined]' 'fn main() -> u8 { println!("Hello, world!"); 0 }' > hello.rt
~/.local/bin/rattle-linux hello.rt --prove -o hello
[ "$(./hello)" = "Hello, world!" ] || fail "the proved hello printed something else"

step "the example with a contract, as LINUX.md says"
cp -r ~/.local/share/rattle-mpe/*/rattle/tools/linux/example .
cd example
printf '%s\n' 'mylib mylib std' 'app app std mylib' > app.crates
~/.local/bin/rattle-linux app.crates --prove -o next
status=0; ./next || status=$?
echo "next ended with $status"
[ "$status" = 42 ] || fail "next should end with 42"

step "the call that breaks the contract is refused"
sed -i 's/next(41)/next(42)/' app/src/main.rt
if ~/.local/bin/rattle-linux app.crates --prove -o next > refused.log 2>&1; then
  cat refused.log
  fail "it was accepted"
fi
tail -30 refused.log
cd ..

step "remove, as LINUX.md says"
curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh -s -- --uninstall
for name in rattle rattle-linux rattle-prove; do
  [ ! -e ~/.local/bin/$name ] || fail "$name is still there"
done
step "done"
