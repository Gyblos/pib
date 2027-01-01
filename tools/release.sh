#!/bin/sh
# Builds what a release has. The release workflow calls it, and it works the same by hand:
#
#   tools/release.sh version                        the version, which is only in src/cli.blood
#   tools/release.sh notes <version>                what docs/changelog.md says of that version
#   tools/release.sh stub <folder>                  the libcurl.so to link with on Linux
#   tools/release.sh build <system> <program>       macos-arm64, macos-x86_64, linux-x86_64 or linux-arm64
#   tools/release.sh pack <system> <program> <folder>  the archive, the same bytes for the same program
set -eu
cd "$(dirname "$0")/.."

# A libcurl with only the names that pib uses, and no versions on them. Debian's puts a version on
# each name, and a program linked with it complains in every start on Fedora, whose names have none.
make_stub() {
  mkdir -p "$1"
  sed -n 's/.*= "\(curl_[a-z_]*\)"$/void \1(void) {}/p' src/curl.blood | sort -u |
    clang -shared -fPIC -nostdlib -Wl,-soname,libcurl.so.4 -x c - -o "$1/libcurl.so"
}

# Fails if a Linux build asks for more than install.sh promises.
check_linux() {
  needs=$(readelf -W --version-info "$1")
  newest=$(printf '%s\n' "$needs" | grep -o 'GLIBC_[0-9.]*' | sort -Vu | tail -n 1)
  echo "$1 needs $newest"
  [ "$(printf '%s\n' "$newest" GLIBC_2.34 | sort -V | tail -n 1)" = GLIBC_2.34 ] || { echo "that is newer than 2.34" >&2; exit 1; }
  case "$needs" in *DT_RELR*) echo "it has packed relocations, which need glibc 2.36" >&2; exit 1 ;; esac
  case "$needs" in *CURL_*) echo "it was linked with a libcurl that has versions: use the stub" >&2; exit 1 ;; esac
}

# Every build carries its source: a program that runs here puts it in what is then compiled for "$1".
# The name `pib` is in the signature of a macOS program, so it is built with that one.
build() {
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  case "$1" in
    macos-arm64) target=macos-arm64 ;;
    macos-x86_64) target=macos-x64 ;;
    linux-*)
      # On Linux, for any processor of its kind, not only those with AVX2 or, on arm64, dotprod; and
      # without packed relocations, which need glibc 2.36.
      target=
      make_stub "$work/stub"
      export BLOOD_CPU=generic BLOOD_NO_RELR=1 LIBRARY_PATH="$work/stub" ;;
    *) echo "unknown system $1" >&2; exit 2 ;;
  esac
  blood build pib.pack.main -o "$work/pib-pack"
  "$work/pib-pack" . "$work/tree"
  (cd "$work/tree" && blood build pib.main ${target:+--target "$target"} -o "$work/pib")
  case "$1" in linux-*) check_linux "$work/pib" ;; esac
  mkdir -p "$(dirname "$2")"
  cp "$work/pib" "$2"
}

pack() {
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  mkdir -p "$work/pib-$1" "$3"
  cp "$2" "$work/pib-$1/pib"
  cp LICENSE THIRD-PARTY-NOTICES.md "$work/pib-$1/"
  # The program has Blood's own library inside, so its licenses go along.
  blood=$(command -v blood) || { echo "blood is not in the PATH" >&2; exit 1; }
  toolchain=$(dirname "$(readlink -f "$blood")")
  mkdir "$work/pib-$1/blood"
  cp "$toolchain/LICENSE" "$toolchain/THIRD-PARTY-NOTICES.md" "$toolchain/UNICODE-LICENSE.txt" "$work/pib-$1/blood/"
  chmod 755 "$work/pib-$1" "$work/pib-$1/pib" "$work/pib-$1/blood"
  chmod 644 "$work/pib-$1/LICENSE" "$work/pib-$1/THIRD-PARTY-NOTICES.md" "$work/pib-$1/blood/"*
  find "$work/pib-$1" -exec env TZ=UTC touch -t 202601010000 {} +
  case "$(uname -s)" in
    Darwin) owner="--uid 0 --gid 0 --uname root --gname root --no-xattrs" ;;
    *) owner="--owner=root:0 --group=root:0" ;;
  esac
  # shellcheck disable=SC2086
  COPYFILE_DISABLE=1 tar --format=ustar $owner -cf - -C "$work" \
    "pib-$1/LICENSE" "pib-$1/THIRD-PARTY-NOTICES.md" "pib-$1/blood/LICENSE" "pib-$1/blood/THIRD-PARTY-NOTICES.md" \
    "pib-$1/blood/UNICODE-LICENSE.txt" "pib-$1/pib" |
    gzip -n -9 >"$3/pib-$1.tar.gz"
}

# Without the pages beside it, a link to one goes to the site. Fails if the version is not there.
notes() {
  awk -v v="$1" '/^## / { on = ($2 == v) } on && !/^## / { print }' docs/changelog.md |
    sed 's#](\([a-z-]*\)\.md#](https://gilbertsahumada.github.io/pib/\1.html#g' | grep .
}

case "${1:-}" in
  version) sed -n 's/^pub const VERSION: str = "\(.*\)"$/\1/p' src/cli.blood ;;
  notes) notes "$2" ;;
  stub) make_stub "$2" ;;
  build) build "$2" "$3" ;;
  pack) pack "$2" "$3" "$4" ;;
  *) sed -n '2,9s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
