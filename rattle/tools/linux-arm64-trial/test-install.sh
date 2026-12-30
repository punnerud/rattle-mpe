#!/bin/sh
# test-install.sh FOLDER: in a clean container, as a user who isn't root, installs from FOLDER (the archive and
# install-linux-arm64), builds and runs hello, and uninstalls.
set -eu
from=$1
if [ "$(id -u)" = 0 ]; then
  useradd -m trial
  exec su trial -c "sh $0 $from"
fi
cd "$HOME"
sh "$from/install-linux-arm64" --from "$from"
PATH=$HOME/.local/bin:$PATH
rattle --version | grep "experimental, not verified"
echo 'fn main() -> u8 { println!("Hello from an installed Rattle"); 7 }' > hello.rt
rattle build hello.rt -o hello
status=0
said=$(./hello) || status=$?
[ "$status" = 7 ] && [ "$said" = "Hello from an installed Rattle" ] || { echo "hello gave $status: $said"; exit 1; }
# Two crates, listed in a .crates file.
mkdir two
echo 'pub fn double(x: u8) -> u8 { x * 2 }' > two/twice.rt
echo 'fn main() -> u8 { println!("two crates"); twice::double(21) }' > two/app.rt
printf '# A library and the program.\ntwice twice.rt\napp app.rt twice std\n' > two/app.crates
rattle build two/app.crates -o two/app
status=0
said=$(./two/app) || status=$?
[ "$status" = 42 ] && [ "$said" = "two crates" ] || { echo "app gave $status: $said"; exit 1; }
if rattle build --prove hello.rt 2> prove.txt; then echo "--prove did not stop"; exit 1; fi
grep -- "--prove isn't there yet" prove.txt
sh "$from/install-linux-arm64" --uninstall
[ ! -e "$HOME/.local/bin/rattle" ] && [ ! -e "$HOME/.local/share/rattle-mpe-arm64" ]
echo "install test passed"
