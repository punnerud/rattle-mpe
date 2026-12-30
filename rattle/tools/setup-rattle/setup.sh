#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# setup.sh plan|install, for action.yml, with $VERSION and $PROVE. Installs into $RUNNER_TEMP/rattle-mpe, from
# downloads in $RUNNER_TEMP/rattle-download; rattle-ci builds into $RUNNER_TEMP/rattle-results. The same places in every
# run, since the keys of what is reused hold the paths.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
die() { echo "::error::setup-rattle: $*"; exit 1; }
case $(uname -s)-$(uname -m) in
  Linux-x86_64) system=linux-x64 ;;
  Linux-aarch64 | Linux-arm64) system=linux-arm64 ;;
  Darwin-arm64) system=macos-arm64 ;;
  MINGW*-x86_64 | MSYS*-x86_64) system=windows-x64 ;;
  *) die "no release for $(uname -s) on $(uname -m)" ;;
esac
case ${PROVE:-false} in true | false) ;; *) die "prove is true or false, not $PROVE" ;; esac
temp=$RUNNER_TEMP
[ $system != windows-x64 ] || temp=$(cygpath -u "$RUNNER_TEMP")
download=$temp/rattle-download home=$temp/rattle-mpe results=$temp/rattle-results

# The rows of this version and system: TAG ASSET SHA256.
rows() { awk -v v="$VERSION" -v s=$system '$1 == v && $2 == s { print $3, $4, $5 }' "$here/releases.txt"; }
[ -n "$(rows)" ] || die "releases.txt has no version $VERSION for $system"

if [ "$1" = plan ]; then
  reuses=no
  case $system in
    macos-arm64) reuses=yes ;;
    linux-x64) [ "$PROVE" != true ] || reuses=yes ;;
    windows-x64) [ "$PROVE" != true ] || die "this action doesn't prove on Windows (the release does it only through WSL)" ;;
    *) [ "$PROVE" != true ] || die "the release for $system can't prove: it checks no contract and no proof" ;;
  esac
  # The downloads' sums name their cache, so that a changed file of a version doesn't restore the old one.
  sums=$(rows | awk '{ printf "%s%s", sep, substr($3 == "-" ? $2 : $3, 1, 64); sep = "-" }')
  printf 'system=%s\nreuses=%s\nsums=%s\n' $system $reuses "$sums" >> "$GITHUB_OUTPUT"
  exit 0
fi

sum() { if command -v sha256sum > /dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -c 1-64; }
mkdir -p "$download" "$results"
rm -rf "$home"; mkdir -p "$home"
source=
while read -r tag asset wanted; do
  if [ "$tag" = source ]; then source=$asset; continue; fi
  [ $system != linux-x64 ] || [ "$PROVE" = true ] || case $asset in rattle-mpe-proofs-*) continue ;; esac
  file=$download/$asset
  # A file from the cache is checked as a new one is; a wrong one is fetched again.
  [ -f "$file" ] && [ "$(sum "$file")" = "$wanted" ] ||
    curl --fail --location --silent --show-error --retry 3 --proto '=https' -o "$file" \
      "https://github.com/punnerud/rattle-mpe/releases/download/$tag/$asset"
  got=$(sum "$file")
  [ "$got" = "$wanted" ] || die "the sha256 of $asset is $got, not $wanted"
  case $asset in
    *.tar.gz)
      if [ $system = macos-arm64 ]; then
        mkdir -p "$home/lib"
        tar -xzf "$file" -C "$home/lib"
      else
        tar -xzf "$file" -C "$home" --strip-components 1
      fi ;;
    *.zip)
      # Windows' own tar reads a zip; its bash has no unzip.
      mkdir "$home/zip"
      "$(cygpath -u "$SYSTEMROOT")/System32/tar.exe" -xf "$(cygpath -w "$file")" -C "$(cygpath -w "$home/zip")"
      mv "$home"/zip/*/* "$home/"
      [ -f "$home/rattle.exe" ] || die "$asset isn't laid out as expected" ;;
    *)
      mkdir -p "$home/bin"
      cp "$file" "$home/bin/rattle"
      chmod 755 "$home/bin/rattle" ;;
  esac
done < <(rows)

path=()
case $system in
  linux-x64) path=("$home/bin") ;;
  linux-arm64) path=("$home/bin") ;;
  windows-x64) path=("$home") ;;
  macos-arm64)
    # What the Homebrew formula installs beside the compiler, from the release's commit.
    git init -q "$home/src"
    git -C "$home/src" remote add origin https://github.com/punnerud/rattle-mpe
    git -C "$home/src" sparse-checkout set x86-model antt/lib antt/port antt/third_party rattle/library rattle/logic \
      rattle/bazel rattle/antt rattle/third_party rattle/compiler/backend/runtime/darwin rattle/tools/rattle-mac \
      rattle/tools/prove rattle/tools/arm64-port/W6.3
    git -C "$home/src" fetch -q --depth 1 --filter=blob:none origin "$source"
    git -C "$home/src" checkout -q FETCH_HEAD
    [ "$(git -C "$home/src" rev-parse HEAD)" = "$source" ] || die "the sources aren't of commit $source"
    "$home/bin/rattle" --help > /dev/null || die "the compiler doesn't start"
    # The build script needs a newer bash than macOS has.
    brew list bash > /dev/null 2>&1 || brew install --quiet bash
    path=("$home/bin") ;;
esac

# rattle-ci, one command for the four systems.
mkdir -p "$home/ci"
cp "$here/rattle-ci" "$home/ci/rattle-ci"
chmod 755 "$home/ci/rattle-ci"
path+=("$home/ci")
for folder in "${path[@]}"; do
  if [ $system = windows-x64 ]; then cygpath -w "$folder"; else echo "$folder"; fi >> "$GITHUB_PATH"
done
{
  echo "RATTLE_CI_SYSTEM=$system"
  echo "RATTLE_CI_HOME=$home"
  echo "RATTLE_CI_RESULTS=$results"
  echo "RATTLE_PROVE_CACHE=$results/prove"
} >> "$GITHUB_ENV"
echo "setup-rattle: Rattle MPE $VERSION for $system in $home"
