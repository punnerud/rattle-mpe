#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# prove-root-name.sh: build.sh --prove hands the driver a root file of any name, as a build without --prove takes it.
#
#   RATTLE_BIN=rattle prove-root-name.sh
#
# It proves nothing: a stand-in takes the driver's place, writes down its words and stops.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
[ -x "${RATTLE_BIN:-}" ] || { echo "prove-root-name: set RATTLE_BIN" >&2; exit 2; }
work=$(mktemp -d "${TMPDIR:-/tmp}/prove-root-name.XXXXXX"); work=$(cd "$work" && pwd -P)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/top" "$work/inside/src"
printf '#[unconfined]\nfn main() -> u8 { 0 }\n' > "$work/top/hello.rt"
cp "$work/top/hello.rt" "$work/inside/src/hello.rt"
echo 'hello hello.rt std' > "$work/top/app.crates"
echo 'hello src/hello.rt std' > "$work/inside/app.crates"
cat > "$work/driver" <<'STUB'
#!/bin/bash
[ "${1:-}" != --help ] || { echo '--mir --no-link'; exit 0; }
printf '%s\n' "$@" > "$WORDS"
exit 1
STUB
chmod +x "$work/driver"
for case in top inside; do
  WORDS=$work/$case.words RATTLE_PROVE=$work/driver "${BUILD_BASH:-$BASH}" "$here/../../tools/rattle-mac/build.sh" \
    "$work/$case/app.crates" -o "$work/$case/app" --prove > "$work/$case.log" 2>&1 || true
  root=$(sed -n 's/^hello=\([^,]*\).*/\1/p' "$work/$case.words") || true
  if [[ $root != */src/hello.rt ]] || [ ! -f "$root" ]; then
    cat "$work/$case.log" >&2
    echo "prove-root-name: FAILED ($case): the driver got '$root', not the root file" >&2
    exit 1
  fi
done
echo "prove-root-name: the driver gets the root file"
