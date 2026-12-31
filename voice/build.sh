#!/bin/sh
# Builds pib-ear, with which pib hears, and installs it in pib's folder of programs.
# It needs Rust (https://rustup.rs) and git. The recognizer is TinyASR: only its source is fetched, at a
# fixed commit, and nothing is built unless it is exactly the source that was reviewed.
set -eu

repo=https://github.com/dkaraush/tinyasr
commit=c2e03f26442ab2e4b9e14c3919a85eede2f86d84
sha256=813b14d4b6586ef5296bf60709a9fde344ff68cc5baeec19c631704b4a363264

here=$(cd "$(dirname "$0")" && pwd)
bin=${PIB_AGENT_DIR:-${PI_CODING_AGENT_DIR:-$HOME/.pib}}/bin
engine=$here/engine

fail() { echo "$1" >&2; exit 1; }
command -v cargo >/dev/null || fail "This needs Rust: see https://rustup.rs"
command -v git >/dev/null || fail "This needs git"

hash() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
# One sum for the names and the contents of all the files.
sum_of() { (cd "$1" && find . -type f | LC_ALL=C sort | while read -r f; do hash "$f"; done | hash | cut -d' ' -f1); }

if [ ! -d "$engine" ] || [ "$(sum_of "$engine")" != "$sha256" ]; then
  echo "Getting the source of TinyASR"
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  # The repository has the models too, more than 1 GB: this gets the source alone.
  git init -q "$work/repo"
  git -C "$work/repo" remote add origin "$repo"
  git -C "$work/repo" config remote.origin.promisor true
  git -C "$work/repo" config remote.origin.partialclonefilter blob:none
  git -C "$work/repo" sparse-checkout set --no-cone /src/ /Cargo.toml /LICENSE
  git -C "$work/repo" fetch -q --depth 1 --filter=blob:none origin "$commit"
  git -C "$work/repo" -c advice.detachedHead=false checkout -q "$commit"
  rm -rf "$work/repo/.git"
  got=$(sum_of "$work/repo")
  [ "$got" = "$sha256" ] || fail "The source of TinyASR is not the expected one (expected $sha256, got $got), so it was deleted"
  rm -rf "$engine"
  mv "$work/repo" "$engine"
fi

(cd "$here" && cargo build --release --locked --offline)
mkdir -p "$bin"
# Another name first, so that a pib that is listening keeps the one it has.
cp "$here/target/release/pib-ear" "$bin/pib-ear.new"
mv "$bin/pib-ear.new" "$bin/pib-ear"
echo "Installed $bin/pib-ear. In pib, Ctrl+S or /voice starts it."
