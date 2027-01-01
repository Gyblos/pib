#!/bin/sh
# Installs pib, or updates it:
#
#   curl -fsSL https://raw.githubusercontent.com/gilbertsahumada/pib/main/install.sh | sh
#   curl -fsSL https://raw.githubusercontent.com/gilbertsahumada/pib/main/install.sh | sh -s -- --version 0.1.0-alpha
#
# It downloads one program from the releases on GitHub, checks its SHA-256 and puts it in
# ~/.local/bin, or in PIB_INSTALL_DIR. It uses no sudo and changes nothing else.
# To uninstall: rm ~/.local/bin/pib
#
# The last line starts it all, so a download that was cut runs nothing.
set -eu

say() { printf '%s\n' "$@"; }
die() { printf 'pib was not installed: %s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

# The name of the build for this computer.
find_system() {
  case "$(uname -s) $(uname -m)" in
    "Darwin arm64") system=macos-arm64 ;;
    "Darwin x86_64")
      system=macos-x86_64
      # A terminal under Rosetta says Intel on Apple silicon.
      if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ]; then system=macos-arm64; fi ;;
    "Linux x86_64") system=linux-x86_64 ;;
    "Linux aarch64" | "Linux arm64") system=linux-arm64 ;;
    *) die "there is no build for $(uname -s) on $(uname -m), only for macOS and Linux, on x86-64 or arm64. On Windows, use WSL." ;;
  esac
  case "$system" in
    macos-*)
      release=$(sw_vers -productVersion)
      [ "${release%%.*}" -ge 15 ] || die "it needs macOS 15 or newer, and this is $release" ;;
    linux-*)
      libc=$(getconf GNU_LIBC_VERSION 2>/dev/null) || libc="another C library"
      minor=${libc#glibc 2.}
      [ "${minor%%.*}" -ge 34 ] 2>/dev/null ||
        die "it needs glibc 2.34 or newer (Ubuntu 22.04, Debian 12, Fedora...), and this system has $libc" ;;
  esac
}

# fetch URL FILE. Without curl's --retry: with it, curl 8.14 of macOS says that all went well when it did not.
fetch() {
  if have curl; then
    curl -fsSL --connect-timeout 20 -o "$2" "$1"
  else
    wget -q -O "$2" "$1"
  fi && [ -s "$2" ] || die "could not download $1"
}

sha256() {
  if have sha256sum; then sha256sum <"$1"; else shasum -a 256 <"$1"; fi | cut -d ' ' -f 1
}

libcurl_command() {
  if [ "$(id -u)" = 0 ]; then sudo=""; else sudo="sudo "; fi
  if have apt-get; then say "${sudo}apt-get update && ${sudo}apt-get install libcurl4"
  elif have dnf; then say "${sudo}dnf install libcurl"
  elif have zypper; then say "${sudo}zypper install libcurl4"
  elif have pacman; then say "${sudo}pacman -S curl"
  else say "(the package is called libcurl, libcurl4 or curl)"
  fi
}

# How to put the folder in PATH, for the shell of the user.
path_advice() {
  case "$dir" in
    "$HOME"/*) shown="\$HOME${dir#"$HOME"}" ;;
    *) shown=$dir ;;
  esac
  line="export PATH=\"$shown:\$PATH\""
  case "${SHELL:-}" in
    */zsh) file="~/.zshrc" ;;
    */bash) if [ "$(uname -s)" = Darwin ]; then file="~/.bash_profile"; else file="~/.bashrc"; fi ;;
    */fish) file="~/.config/fish/config.fish" line="fish_add_path \"$shown\"" ;;
    *) file="~/.profile" ;;
  esac
  say "" "$dir is not in your PATH. Add this line to $file and open a new terminal:" "" "  $line"
}

main() {
  releases=${PIB_RELEASES:-https://github.com/gilbertsahumada/pib/releases}
  dir=${PIB_INSTALL_DIR:-$HOME/.local/bin}
  version=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --version) [ $# -ge 2 ] || die "--version needs a number, such as 0.1.0-alpha"; version=${2#v}; shift 2 ;;
      *) die "unknown option $1 (there is only --version <number>)" ;;
    esac
  done
  case "$version" in *[!0-9A-Za-z.-]*) die "\"$version\" is not a version" ;; esac

  find_system
  have curl || have wget || die "it needs curl or wget to download"
  have sha256sum || have shasum || die "it needs sha256sum or shasum to check the download"
  for tool in tar gzip; do have "$tool" || die "it needs $tool to open the download"; done

  tmp=$(mktemp -d)
  new=""
  trap 'rm -rf "$tmp"; [ -z "$new" ] || rm -f "$new"' EXIT
  trap 'exit 1' HUP INT TERM

  if [ -n "$version" ]; then from="$releases/download/v$version"; else from="$releases/latest/download"; fi
  archive="pib-$system.tar.gz"
  say "Downloading $from/$archive"
  fetch "$from/SHA256SUMS" "$tmp/SHA256SUMS"
  fetch "$from/$archive" "$tmp/$archive"
  wanted=$(sed -n "s/^\([0-9a-f]\{64\}\)  $archive\$/\1/p" "$tmp/SHA256SUMS")
  [ -n "$wanted" ] || die "SHA256SUMS does not have $archive"
  [ "$(sha256 "$tmp/$archive")" = "$wanted" ] || die "the SHA-256 of $archive is not the one in SHA256SUMS. Try again, and if it goes on, tell us: https://github.com/gilbertsahumada/pib/issues"
  tar -xzf "$tmp/$archive" -C "$tmp" "pib-$system/pib"

  mkdir -p "$dir"
  dir=$(cd "$dir" && pwd)
  [ ! -d "$dir/pib" ] || die "$dir/pib is a folder"
  before=$("$dir/pib" --version 2>/dev/null </dev/null) || before=""
  # Next to its place, so that it takes it at once, even from one that is running.
  new="$dir/.pib-new-$$"
  cp "$tmp/pib-$system/pib" "$new"
  chmod 755 "$new"
  missing=""
  if ! now=$("$new" --version 2>&1 </dev/null); then
    case "$now" in
      *libcurl*) missing=libcurl ;;
      *) die "the program does not start on this system: $now" ;;
    esac
  fi
  mv -f "$new" "$dir/pib"

  if [ -n "$missing" ]; then
    say "pib is in $dir/pib"
  elif [ -n "$before" ] && [ "$before" != "$now" ]; then
    say "pib $now is in $dir/pib (it was $before)"
  else
    say "pib $now is in $dir/pib"
  fi
  case ":$PATH:" in
    *":$dir:"*)
      first=$(command -v pib) || first=""
      [ "$first" = "$dir/pib" ] || say "" "But \"pib\" starts another one, which comes first in your PATH: $first" ;;
    *) path_advice ;;
  esac
  if [ -n "$missing" ]; then
    say "" "It still needs libcurl, which this system does not have. Install it with:" "" "  $(libcurl_command)"
    exit 1
  fi
  say "" "To start, go to one of your projects and type: pib"
}

main "$@"
