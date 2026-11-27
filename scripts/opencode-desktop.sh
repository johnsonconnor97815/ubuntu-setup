#!/usr/bin/env bash
# Install a locally downloaded official OpenCode Desktop .deb with its published digest.
set -Eeuo pipefail
_kit_here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
source "$_kit_here/lib/common.sh"

meta() {
  cat <<'META'
key=opencode-desktop
name=OpenCode Desktop
category=ai
tags=gui desktop-only
ops=install,update,remove,plan
desc=OpenCode desktop official .deb; requires a local package and published SHA-256
META
}

status() {
  pkg_installed opencode || return 1
  [[ -n "${KIT_PROBE_ONLY:-}" ]] && return 0
  dpkg-query -W -f='OpenCode Desktop ${Version} (deb; GUI not checked)\n' opencode
}

_opencode_validate() {
  [[ $# == 2 && -f "$1" && "$2" =~ ^[[:xdigit:]]{64}$ ]] || {
    log_err "Expected: <official.deb> <published-sha256>. See help."
    return 2
  }
  local ID="" package arch current
  # shellcheck source=/dev/null
  source /etc/os-release
  case "$ID" in ubuntu|debian) ;; *) log_err "Only Ubuntu/Debian are supported."; return 1 ;; esac
  _OPENCODE_DEB="$(readlink -f -- "$1")" || return
  printf '%s  %s\n' "$2" "$_OPENCODE_DEB" | sha256sum --check --status || {
    log_err "The package does not match the published SHA-256."; return 1;
  }
  package="$(dpkg-deb -f "$_OPENCODE_DEB" Package)" || return
  arch="$(dpkg-deb -f "$_OPENCODE_DEB" Architecture)" || return
  _OPENCODE_VERSION="$(dpkg-deb -f "$_OPENCODE_DEB" Version)" || return
  [[ "$package" == opencode && "$arch" == "$(dpkg --print-architecture)" ]] || {
    log_err "Expected the native-architecture opencode desktop package."; return 1;
  }
  if pkg_installed opencode; then
    current="$(dpkg-query -W -f='${Version}' opencode)" || return
    dpkg --compare-versions "$_OPENCODE_VERSION" ge "$current" || {
      log_err "Refusing to downgrade OpenCode Desktop ($current -> $_OPENCODE_VERSION)."; return 1;
    }
  fi
}

_opencode_plan() {
  local plan rc operation package rest
  _OPENCODE_CHANGED=0
  plan="$(apt_plan install --no-remove "$_OPENCODE_DEB")" || {
    rc=$?; printf '%s\n' "$plan"; return "$rc";
  }
  printf '%s\n' "$plan"
  while read -r operation package rest; do
    case "$operation" in
      Remv) log_err "Refusing removal of $package."; return 1 ;;
      Inst)
        _OPENCODE_CHANGED=1
        if [[ "$package" != opencode && "$package" != "opencode:$(dpkg --print-architecture)" ]]; then
          log_err "Unexpected dependency change: $package $rest. Review it separately."
          return 1
        fi
        ;;
    esac
  done <<<"$plan"
}

do_plan() {
  _opencode_validate "$@" || return
  log_info "Preview uses cached APT indexes; does not refresh indexes or install software."
  _opencode_plan
}

do_update() {
  _opencode_validate "$@" || return
  _opencode_plan || return
  if [[ "$_OPENCODE_CHANGED" == 0 ]]; then status; return; fi
  apt_update_once || return
  # Recheck the file and resolver after refreshing; never accept new dependency changes.
  _opencode_validate "$@" || return
  _opencode_plan || return
  apt_install --no-remove "$_OPENCODE_DEB" || return
  local installed
  installed="$(dpkg-query -W -f='${Version}' opencode)" || return
  [[ "$installed" == "$_OPENCODE_VERSION" ]] || { log_err "Installed version differs from target."; return 1; }
  status
}

do_install() {
  if status; then log_info "Already installed; use update to change versions."; return 0; fi
  do_update "$@"
}

do_remove() {
  if ! status >/dev/null 2>&1; then return 0; fi
  local plan rc operation package rest
  plan="$(apt_plan remove opencode)" || { rc=$?; printf '%s\n' "$plan"; return "$rc"; }
  printf '%s\n' "$plan"
  while read -r operation package rest; do
    case "$operation" in
      Inst) log_err "Unexpected installation: $package $rest"; return 1 ;;
      Remv) [[ "$package" == opencode ]] || { log_err "Refusing removal of $package."; return 1; } ;;
    esac
  done <<<"$plan"
  apt_remove opencode
}

usage() {
  cat <<EOF
Usage: ${0##*/} <command> [official.deb published-sha256]
  plan / update / install  Validate the local .deb and published SHA-256; preview or apply
  remove                   Remove the package, preserving user configuration/data
  status / meta / help / ui

Download the native .deb from https://opencode.ai/desktop and obtain its SHA-256
from the matching https://github.com/anomalyco/opencode/releases release asset.
This entry does not select a version or download packages. It refuses downgrades,
removals during install, and all dependency changes. Back up configuration/data
and quit the application before upgrading, then check the GUI after restarting.
See docs/opencode-desktop.md for recovery limits and the complete workflow.
EOF
}

kit_dispatch "$@"
