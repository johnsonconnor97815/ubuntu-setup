#!/usr/bin/env bash
# test/ssh_test.sh — behavior checks for scripts/ssh.sh without touching the host.
set -Eeuo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Load the script definitions through a read-only command, then replace system helpers
# with in-process fakes before exercising state-changing functions.
# shellcheck source=../scripts/ssh.sh
source "$HERE/scripts/ssh.sh" meta >/dev/null

fail=0
ok()  { printf 'ok   - %s\n' "$1"; }
bad() { printf 'FAIL - %s\n' "$1"; fail=1; }

declare -a CALLS=()
INSTALLED=""

pkg_installed() { [[ " $INSTALLED " == *" $1 "* ]]; }
apt_install() {
  CALLS+=("apt_install $*")
  INSTALLED+=" $*"
}
apt_remove() { CALLS+=("apt_remove $*"); }
have_cmd() { [[ "$1" == systemctl ]]; }
sudo_run() { CALLS+=("sudo_run $*"); }

do_install

expected=(
  "apt_install openssh-server ufw"
  "sudo_run ufw allow OpenSSH"
  "sudo_run ufw --force enable"
  "sudo_run systemctl enable --now ssh"
)

if [[ "${CALLS[*]}" == "${expected[*]}" ]]; then
  ok "install allows SSH before enabling UFW, then enables the SSH service"
else
  bad "unexpected first install calls: ${CALLS[*]}"
fi

CALLS=()
do_install
expected=(
  "sudo_run ufw allow OpenSSH"
  "sudo_run ufw --force enable"
  "sudo_run systemctl enable --now ssh"
)
if [[ "${CALLS[*]}" == "${expected[*]}" ]]; then
  ok "re-running install skips apt and safely re-converges service/firewall state"
else
  bad "unexpected second install calls: ${CALLS[*]}"
fi

CALLS=()
do_remove
if [[ "${CALLS[*]}" == "apt_remove openssh-server" ]]; then
  ok "remove keeps UFW installed and does not delete firewall rules"
else
  bad "unexpected remove calls: ${CALLS[*]}"
fi

(( fail == 0 )) && { printf '\nAll SSH script checks passed.\n'; exit 0; }
printf '\nSome SSH script checks FAILED.\n'
exit 1
