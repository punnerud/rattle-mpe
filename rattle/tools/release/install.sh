#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
#
# install.sh [OPTION...]: installs the native `rattle` (arm64 macOS, Apple M1 and newer, macOS 13 or later) and
# its prebuilt library bundle from a GitHub release:
#   PREFIX/bin/rattle                                  the executable (asset rattle-aarch64-macos)
#   PREFIX/share/rattle/rattle-lib-aarch64-macos/      core..std built by that rattle, which
#                                                      tools/rattle-mac/build.sh finds there by itself
# Each asset is checked against the release's SHA256SUMS (and against --sha256, if given) before anything is
# installed; then macOS's quarantine attribute is removed, `codesign -v` and `rattle --help` must pass.
#
# Options:
#   --tag TAG        the release (default: the latest release)
#   --repo O/N       the GitHub repository (default punnerud/rattle-mpe)
#   --prefix DIR     where to install (default ~/.local)
#   --from DIR       take the assets from DIR (a downloaded release, or build-native.sh's dist/), no download
#   --sha256 HEX     also require this sha256 of rattle-aarch64-macos (pin it from the release notes)
#   --quick          also install checked metadata for experimental --quick builds
#   --fast           also install PREFIX/bin/rattle-fast, a faster compiler: built from the same sources as rattle,
#                    but its machine code isn't proved. Its asset is checked against its own .sha256 file, rattle
#                    stays the ordinary one, and only RATTLE_FAST=1 makes rattle-mac/build.sh and rattle-prove use it.
#                    The library bundle is rattle's, so rattle-fast's first build compiles core..std itself
#   --no-lib         install the executable only (also what happens, with a note, for a release without a bundle)
# Downloads use `gh release download` when gh is installed and logged in, else curl.
set -euo pipefail
usage() { sed -n '5,/^# Downloads/p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
tag= repo=punnerud/rattle-mpe prefix=$HOME/.local from= pin= lib=1 quick=0 fast=0
while [ $# -gt 0 ]; do
  case $1 in
    --tag) tag=$2; shift 2 ;;
    --repo) repo=$2; shift 2 ;;
    --prefix) prefix=$2; shift 2 ;;
    --from) from=$2; shift 2 ;;
    --sha256) pin=$2; shift 2 ;;
    --quick) quick=1; shift ;;
    --fast) fast=1; shift ;;
    --no-lib) lib=0; shift ;;
    -h | --help) usage ;;
    *) echo "error: unknown argument $1" >&2; usage ;;
  esac
done
say() { echo "install.sh: $*" >&2; }
hint() { [ -n "$tag" ] || echo "  (with no --tag this is GitHub's latest release, which is never a pre-release: give --tag; gh release list -R $repo lists them)"; }
die() { echo "error: install.sh: $*" >&2; exit 1; }

[ "$(uname -s)" = Darwin ] || die "this is for macOS"
[ "$(uname -m)" = arm64 ] || die "this rattle is an arm64 (Apple silicon) program; this Mac is $(uname -m)"
major=$(sw_vers -productVersion | cut -d. -f1)
[ "$major" -ge 13 ] || die "macOS 13 or later is needed (this is $(sw_vers -productVersion))"

bin=rattle-aarch64-macos bundle=rattle-lib-aarch64-macos.tar.gz
assets=("$bin" SHA256SUMS); [ $lib = 0 ] || assets+=("$bundle")
[ "$quick" = 0 ] || assets+=(BUILDINFO)
[ "$fast" = 0 ] || assets+=("$bin-fast" "$bin-fast.sha256")
dl=$(mktemp -d "${TMPDIR:-/tmp}/rattle-install.XXXXXX")
trap 'rm -rf "$dl"' EXIT

# --- fetch ---------------------------------------------------------------------------------------------
if [ -n "$from" ]; then
  for a in "${assets[@]}"; do
    # A missing -O3-built compiler gets its own message below.
    case $a in "$bundle" | "$bin-fast" | "$bin-fast.sha256") [ -f "$from/$a" ] || continue ;; esac
    cp "$from/$a" "$dl/$a" || die "no $a in $from"
  done
  say "assets from $from"
elif command -v gh > /dev/null && gh auth status > /dev/null 2>&1; then
  pats=(); for a in "${assets[@]}"; do pats+=(--pattern "$a"); done
  gh release download ${tag:+"$tag"} --repo "$repo" --dir "$dl" "${pats[@]}" || die "gh release download failed$(hint)"
  say "downloaded ${tag:-the latest release} of $repo with gh"
else
  if [ -n "$tag" ]; then base=https://github.com/$repo/releases/download/$tag; else base=https://github.com/$repo/releases/latest/download; fi
  for a in "${assets[@]}"; do
    if [ "$a" = "$bundle" ]; then q=-fsL; else q=-fsSL; fi  # an old release has no bundle: no 404 message
    curl $q --retry 3 -o "$dl/$a" "$base/$a" && continue
    [ "$a" = "$bundle" ] || die "could not download $base/$a$(hint)"
    rm -f "$dl/$a"
  done
  say "downloaded from $base"
fi

# --- check ---------------------------------------------------------------------------------------------
if [ "$fast" = 1 ] && { [ ! -f "$dl/$bin-fast" ] || [ ! -f "$dl/$bin-fast.sha256" ]; }; then
  die "this release has no $bin-fast and $bin-fast.sha256: leave out --fast, or name a release that has them"
fi
# A release made before the bundle existed has none: install the executable alone.
if [ $lib = 1 ] && { [ ! -f "$dl/$bundle" ] || ! awk -v f="$bundle" '$2 == f || $2 == "*" f { found = 1 } END { exit !found }' "$dl/SHA256SUMS"; }; then
  say "this release has no $bundle: installing the executable only (build.sh then compiles core..std once, 10-20 min)"
  lib=0 assets=("$bin" SHA256SUMS)
  [ "$quick" = 0 ] || assets+=(BUILDINFO)
  [ "$fast" = 0 ] || assets+=("$bin-fast" "$bin-fast.sha256")
fi
(cd "$dl" && for a in "${assets[@]}"; do
   case $a in SHA256SUMS | *.sha256) continue ;; esac
   sums=SHA256SUMS
   [ "$a" != "$bin-fast" ] || sums=$a.sha256
   line=$(awk -v f="$a" '$2 == f || $2 == "*" f' "$sums")
   [ -n "$line" ] || { echo "error: install.sh: $sums has no line for $a" >&2; exit 1; }
   echo "$line" | shasum -a 256 -c - >&2 || { echo "error: install.sh: $a does not match $sums" >&2; exit 1; }
 done) || exit 1
if [ -n "$pin" ]; then
  got=$(shasum -a 256 "$dl/$bin" | cut -c 1-64)
  [ "$got" = "$pin" ] || die "$bin has sha256 $got, not the pinned $pin"
  say "sha256 pinned and matched: $pin"
fi
# A file from a browser or a quarantining app carries com.apple.quarantine, and Gatekeeper refuses an
# unnotarized program with it. The bytes were just checked, so the attribute goes.
for a in "${assets[@]}"; do xattr -d com.apple.quarantine "$dl/$a" 2> /dev/null || true; done
chmod 755 "$dl/$bin"
codesign -v "$dl/$bin" || die "codesign -v rejects $bin"
"$dl/$bin" --help > /dev/null 2>&1 || die "$bin --help failed (exit $?)"
if [ "$fast" = 1 ]; then  # before anything is installed
  chmod 755 "$dl/$bin-fast"
  codesign -v "$dl/$bin-fast" || die "codesign -v rejects $bin-fast"
  "$dl/$bin-fast" --help > /dev/null 2>&1 || die "$bin-fast --help failed (exit $?)"
fi

# --- install -------------------------------------------------------------------------------------------
if [ "$quick" = 1 ]; then
  grep -qxE '(quick_arm64|proved_quick) 1' "$dl/BUILDINFO" || die "this release does not enable ARM64 Quick"
  grep -qx 'proved_quick 1' "$dl/BUILDINFO" || say "note: this release has Quick with the older encoder, which isn't proved"
  meta=$prefix/share/rattle/quick
  mkdir -p "$meta"
  install -m 644 "$dl/BUILDINFO" "$dl/SHA256SUMS" "$meta/"
  # build.sh --quick looks for the running compiler's sum here.
  [ "$fast" = 0 ] || cat "$dl/$bin-fast.sha256" >> "$meta/SHA256SUMS"
fi
mkdir -p "$prefix/bin"
install -m 755 "$dl/$bin" "$prefix/bin/rattle.new" && mv -f "$prefix/bin/rattle.new" "$prefix/bin/rattle"
say "installed $prefix/bin/rattle (sha256 $(shasum -a 256 "$prefix/bin/rattle" | cut -c 1-16)...)"
if [ "$fast" = 1 ]; then
  install -m 755 "$dl/$bin-fast" "$prefix/bin/rattle-fast.new" && mv -f "$prefix/bin/rattle-fast.new" "$prefix/bin/rattle-fast"
  say "installed $prefix/bin/rattle-fast: it is built from the same sources as rattle, but its machine code isn't proved."
  say "rattle stays the one that is used; RATTLE_FAST=1 uses rattle-fast"
elif [ -e "$prefix/bin/rattle-fast" ]; then
  say "note: $prefix/bin/rattle-fast is from an earlier install: run again with --fast to renew it, or remove it"
fi
if [ $lib = 1 ]; then
  share=$prefix/share/rattle
  mkdir -p "$share"
  rm -rf "$share/rattle-lib-aarch64-macos.new"
  mkdir "$share/rattle-lib-aarch64-macos.new"
  tar -xzf "$dl/$bundle" -C "$share/rattle-lib-aarch64-macos.new"
  [ -f "$share/rattle-lib-aarch64-macos.new/rattle-lib-aarch64-macos/MANIFEST.json" ] || die "$bundle has no MANIFEST.json"
  rm -rf "$share/rattle-lib-aarch64-macos"
  mv "$share/rattle-lib-aarch64-macos.new/rattle-lib-aarch64-macos" "$share/rattle-lib-aarch64-macos"
  rmdir "$share/rattle-lib-aarch64-macos.new"
  say "installed the library bundle in $share/rattle-lib-aarch64-macos"
fi
old=$prefix/share/rattle/rattle-lib-aarch64-macos/MANIFEST.json
if [ $lib = 0 ] && [ -f "$old" ] && ! grep -q "\"$(shasum -a 256 "$prefix/bin/rattle" | cut -c 1-64)\"" "$old"; then
  say "note: $(dirname "$old") is from another rattle; build.sh will not use it (remove it, or reinstall with the bundle)"
fi
case ":$PATH:" in *":$prefix/bin:"*) ;; *) say "add it to your PATH: export PATH=\"$prefix/bin:\$PATH\"" ;; esac
say "tools/rattle-mac/build.sh keeps its build cache in \$RATTLE_STORE (default ~/Library/Caches/rattle-mac)," \
  "which grows to some GB: on a small internal disk, export RATTLE_STORE=/Volumes/<big disk>/rattle-store"
