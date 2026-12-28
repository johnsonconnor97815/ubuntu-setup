#!/usr/bin/env bash
# Ubuntu entry for the versioned Antigravity manager.
set -Eeuo pipefail
_agy_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
source "$_agy_root/lib/common.sh"

meta() {
  cat <<'META'
key=antigravity
name=Antigravity CLI preferences
category=ai
tags=cli
ops=plan,configure,restore,sandbox-plan,enable-sandbox,disable-sandbox
desc=Auto mode and quieter output for an existing agy installation
META
}

status() {
  have_cmd agy || return 1
  [[ -z "${KIT_PROBE_ONLY:-}" ]] || return 0
  agy --version
}

_agy_module="$_agy_root/modules/antigravity-manager"

_agy_run_manager() {
  local interpreter
  for interpreter in python3 python3.14 python3.13 python3.12 python3.11; do
    if have_cmd "$interpreter" && "$interpreter" -IB -c 'import tomllib' >/dev/null 2>&1; then
      "$interpreter" -IB "$_agy_module/manage.py" "$@"
      return $?
    fi
  done
  log_err 'Python 3.11+ is required. No dependency was installed.'
  return 1
}

do_plan() { _agy_run_manager plan "$@"; }
do_configure() { _agy_run_manager configure "$@"; }
do_restore() { _agy_run_manager restore "$@"; }

usage() {
  cat <<'USAGE'
Usage: swkit antigravity <plan|configure|restore|status|meta|help|ui>
       plan/configure [--settings-file /absolute/settings.json] [--no-open]
       restore --backup /absolute/configure-run [--settings-file FILE] [--no-open]
       sandbox-plan
       enable-sandbox/disable-sandbox [--no-open]

Use the current user's existing agy. plan never writes settings. configure
requires Python 3.11+ and agy 1.5.7+ (1.x); no login or model calls.
Default file: ~/.gemini/antigravity-cli/settings.json. Private snapshots and
reports are under ubuntu-setup-runs/ beside that file. restore checks later edits.
Ubuntu sandbox changes require separate authorization for a dedicated
AppArmor policy. They never change global sysctl or agy settings.
USAGE
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  case "${1:-help}" in
    status) ;;  # Keep the lightweight installation probe available without a checkout.
    *) kit_require_module "${1:-help}" antigravity-manager manage.py ;;
  esac
  if [[ -r "$_agy_module/platforms/ubuntu/sandbox.sh" ]]; then
    # shellcheck source=/dev/null
    source "$_agy_module/platforms/ubuntu/sandbox.sh"
  elif [[ "${1:-}" == *sandbox* ]]; then
    log_err 'Missing Ubuntu adapter. Run: git submodule update --init -- modules/antigravity-manager'
    exit 1
  fi
  kit_dispatch "$@"
fi
