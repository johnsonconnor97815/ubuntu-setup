#!/usr/bin/env bash
#
# scripts/ssh.sh — install and enable the OpenSSH server with Ubuntu's UFW firewall.
#
# Safety order matters: the OpenSSH UFW application profile is allowed before UFW is
# enabled, so running this over an existing remote session does not close port 22 first.
# The script intentionally leaves SSH authentication policy unchanged.

set -Eeuo pipefail

_kit_here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
source "$_kit_here/lib/common.sh"

meta() {
  cat <<'META'
key=ssh
name=OpenSSH Server + UFW
category=essentials
tags=cli
ops=install,remove,configure
desc=Enable remote SSH access and Ubuntu's firewall safely
META
}

# The catalog treats the server package as the installed state. Human-readable status
# also reports whether ssh.service and UFW are currently enabled without requiring sudo.
status() {
  pkg_installed openssh-server || return 1

  [[ -n "${KIT_PROBE_ONLY:-}" ]] && return 0

  local version service_state="unknown" firewall_state="unknown"
  version="$(dpkg-query -W -f '${Version}' openssh-server 2>/dev/null || true)"

  if have_cmd systemctl; then
    if systemctl is-active --quiet ssh 2>/dev/null; then
      service_state="active"
    else
      service_state="inactive"
    fi
  fi

  if [[ -r /etc/ufw/ufw.conf ]]; then
    if grep -qE '^[[:space:]]*ENABLED=yes([[:space:]]|$)' /etc/ufw/ufw.conf; then
      firewall_state="enabled"
    else
      firewall_state="disabled"
    fi
  fi

  printf 'OpenSSH server %s; service=%s; firewall=%s\n' \
    "${version:-installed}" "$service_state" "$firewall_state"
}

do_install() {
  local -a missing=()
  pkg_installed openssh-server || missing+=(openssh-server)
  pkg_installed ufw || missing+=(ufw)

  if (( ${#missing[@]} > 0 )); then
    apt_install "${missing[@]}"
  else
    log_info "OpenSSH server and UFW are already installed."
  fi

  # `install` converges to the goal promised by this script, not merely package presence.
  do_configure
}

do_configure() {
  if ! pkg_installed openssh-server || ! pkg_installed ufw; then
    log_err "OpenSSH server and UFW must be installed first: swkit ssh install"
    return 2
  fi
  if ! have_cmd systemctl; then
    log_err "systemctl is required to enable the SSH service on this Ubuntu system."
    return 2
  fi

  # Never enable the firewall before its SSH exception exists.
  sudo_run ufw allow OpenSSH
  sudo_run ufw --force enable
  sudo_run systemctl enable --now ssh

  log_info "SSH is running and enabled at boot; UFW is enabled with the OpenSSH rule."
}

do_remove() {
  if ! pkg_installed openssh-server; then
    log_info "OpenSSH server is not installed — nothing to remove."
    return 0
  fi

  apt_remove openssh-server
  log_warn "UFW and its OpenSSH rule were left unchanged to avoid altering shared firewall policy."
}

usage() {
  cat <<EOF
Usage: ${0##*/} <command>

Commands:
  install    Install OpenSSH Server + UFW, allow SSH, enable UFW, and start SSH
  configure  Re-apply the OpenSSH UFW rule and enable/start both services
  remove     Uninstall OpenSSH Server; leave UFW and its rules unchanged
  status     Show the package version plus SSH service and firewall state
  ui         Open the interactive manager (needs a terminal)
  meta       Print machine-readable metadata
  help       Show this help
EOF
}

kit_dispatch "$@"
