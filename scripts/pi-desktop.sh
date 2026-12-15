#!/usr/bin/env bash
# User-local Pi Desktop from justhil/pi-app. This is separate from the pi CLI.
set -Eeuo pipefail
_kit_here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
source "$_kit_here/lib/common.sh"

version=0.8.4
url="https://github.com/justhil/pi-app/releases/download/v$version/pi.Desktop-$version-x86_64.AppImage"
# Published SHA256SUMS.txt uses "pi Desktop" where the asset URL uses "pi.Desktop".
image_sha=e9a2130c56744b46869a34d5f55131ec84e0c6400098509d241883fdf036cdfc
icon_sha=3a20c6a2b0b79eec0e219c23af2c1482b0e61813df0ab12a763aef79f8a16a58
icon_path=icons/hicolor/1024x1024/apps/pi-desktop.png
data="${XDG_DATA_HOME:-$HOME/.local/share}"
binary="$HOME/.local/bin/pi-desktop"
icon="$data/icons/pi-desktop.png"
entry="$data/applications/pi-desktop.desktop"

meta() {
  cat <<'META'
key=pi-desktop
name=Pi Desktop
category=ai
tags=gui desktop-only
ops=install,remove,plan
desc=Pi Desktop by justhil, verified x86_64 AppImage with user menu entry
META
}

_launcher() {
  cat <<EOF
[Desktop Entry]
Type=Application
Name=Pi Desktop
Comment=Chat with the Pi coding agent
Exec="$binary" %U
Icon=$icon
StartupWMClass=pi Desktop
Terminal=false
Categories=Development;
X-AppImage-Version=$version
EOF
}

_matches() {
  [[ -f "$1" && ! -L "$1" ]] && [[ "$(sha256sum < "$1")" == "$2  -" ]]
}

status() {
  [[ -x "$binary" && -f "$entry" && ! -L "$entry" ]] || return 1
  _launcher | cmp -s - "$entry" || return 1
  _matches "$icon" "$icon_sha" && _matches "$binary" "$image_sha" || return 1
  printf 'Pi Desktop %s (justhil/pi-app, user AppImage) %s\n' "$version" "$binary"
}

_check_paths() {
  [[ $EUID -ne 0 && "$HOME" == /* && "$data" == /* ]] || {
    log_err "Use a non-root account and absolute user paths."; return 1;
  }
  # The desktop Exec line uses a quoted absolute path.
  [[ "$binary" =~ ^[[:alnum:]_./@+[:space:]-]+$ && "$binary$icon" != *$'\n'* && "$binary$icon" != *$'\r'* ]] || {
    log_err "Unsupported characters in launcher path."; return 1;
  }
  kit_path_safe_under "$binary" "$HOME" || return
  kit_path_safe_under "$icon" "$data" || return
  kit_path_safe_under "$entry" "$data"
}

do_plan() {
  _check_paths || return
  [[ $# -le 1 && "$(uname -sm)" == "Linux x86_64" && -c /dev/fuse ]] || {
    log_err "Expected Linux x86_64 with FUSE and at most one local AppImage."; return 1;
  }
  if [[ $# == 1 ]]; then
    _matches "$1" "$image_sha" || { log_err "Wrong AppImage or SHA-256."; return 1; }
  else
    have_cmd curl || { log_err "Install curl or supply a local AppImage."; return 1; }
  fi
  if status; then return 0; fi
  # A retry may find a previously copied binary or icon. Never replace unknown files.
  [[ ! -e "$binary" ]] || { [[ -x "$binary" ]] && _matches "$binary" "$image_sha"; } || {
    log_err "Refusing to replace $binary"; return 1;
  }
  [[ ! -e "$icon" ]] || _matches "$icon" "$icon_sha" || {
    log_err "Refusing to replace $icon"; return 1;
  }
  [[ ! -e "$entry" ]] || { log_err "Refusing to replace $entry"; return 1; }
  printf 'Pi Desktop %s from %s\nCreate %s\n       %s\n       %s\nNo system package changes.\n' \
    "$version" "${1:-$url}" "$binary" "$icon" "$entry"
}

do_install() (
  if status; then return 0; fi
  do_plan "$@" || return
  local stage
  stage="$(mktemp -d)"
  trap 'rm -rf -- "$stage"' EXIT
  if [[ $# == 1 ]]; then
    cp -- "$1" "$stage/pi.AppImage"
  else
    curl -fsSL --proto '=https' --connect-timeout 20 --max-time 600 --retry 2 "$url" -o "$stage/pi.AppImage"
  fi
  _matches "$stage/pi.AppImage" "$image_sha" || { log_err "AppImage checksum mismatch."; return 1; }
  chmod 755 "$stage/pi.AppImage"
  (cd "$stage" && ./pi.AppImage --appimage-extract "usr/share/$icon_path" >/dev/null)
  local png="$stage/squashfs-root/usr/share/$icon_path"
  _matches "$png" "$icon_sha" || { log_err "Unexpected icon."; return 1; }
  _launcher > "$stage/pi-desktop.desktop"
  if have_cmd desktop-file-validate; then desktop-file-validate "$stage/pi-desktop.desktop"; fi
  [[ -e "$binary" ]] || install -Dm755 "$stage/pi.AppImage" "$binary"
  [[ -e "$icon" ]] || install -Dm644 "$png" "$icon"
  install -Dm644 "$stage/pi-desktop.desktop" "$entry"
  status
)

do_remove() {
  _check_paths || return
  if [[ ! -e "$binary" && ! -e "$icon" && ! -e "$entry" ]]; then return 0; fi
  status >/dev/null || { log_err "Files changed or incomplete. Inspect before removing."; return 1; }
  rm -- "$entry" "$icon" "$binary"
}

usage() {
  cat <<EOF
swkit pi-desktop plan|install [local.AppImage]
swkit pi-desktop status|remove
Installs justhil/pi-app v$version for Linux x86_64 in your own account.
Requires working FUSE, a graphical desktop and curl for online installation.
Source: $url
Run pi-desktop or choose Pi Desktop in the application menu.
Quit before removal. User settings and Pi sessions are retained.
EOF
}

kit_dispatch "$@"
