#!/usr/bin/env bash
# Offline tests; package changes and metadata are mocked, checksum checking is real.
set -Eeuo pipefail
TEST_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../scripts/opencode-desktop.sh
source "$TEST_ROOT/scripts/opencode-desktop.sh" help >/dev/null
TEST_TMP="$(mktemp -d)"
trap 'rm -rf "$TEST_TMP"' EXIT
printf 'fixture package\n' >"$TEST_TMP/opencode.deb"
DIGEST="$(sha256sum "$TEST_TMP/opencode.deb")"; DIGEST="${DIGEST%% *}"

pkg_installed() { [[ "$INSTALLED" == 1 ]]; }
dpkg-query() { printf '%s\n' "$CURRENT"; }
dpkg-deb() {
  case "$3" in Package) printf '%s\n' "$PACKAGE" ;; Architecture) printf '%s\n' "$ARCH" ;; Version) printf '2.4.2\n' ;; esac
}
dpkg() {
  if [[ "$1" == --print-architecture ]]; then printf 'amd64\n'; else /usr/bin/dpkg "$@"; fi
}
apt_plan() { printf '%s\n' "$PLAN"; return "$PLAN_RC"; }
apt_update_once() { CALLS+='refresh '; PLAN="$FRESH_PLAN"; return "$UPDATE_RC"; }
apt_install() { CALLS+='install '; CURRENT=2.4.2; return "$INSTALL_RC"; }
apt_remove() { CALLS+='remove '; INSTALLED=0; }
reset_case() {
  INSTALLED=1 CURRENT=1.17.10 PACKAGE=opencode ARCH=amd64 CALLS=''
  PLAN='Inst opencode [1.17.10] (2.4.2 local-deb [amd64])'
  FRESH_PLAN="$PLAN" PLAN_RC=0 UPDATE_RC=0 INSTALL_RC=0
}
expect_rc() {
  local expected="$1" actual=0; shift
  "$@" >/dev/null 2>&1 || actual=$?
  [[ "$actual" == "$expected" ]] || { printf 'Expected %s, got %s: %s\n' "$expected" "$actual" "$*" >&2; exit 1; }
}

reset_case
expect_rc 0 do_plan "$TEST_TMP/opencode.deb" "$DIGEST"
[[ -z "$CALLS" ]]
expect_rc 1 do_update "$TEST_TMP/opencode.deb" "${DIGEST//[a-f0-9]/0}"
[[ -z "$CALLS" ]]
ARCH=arm64
expect_rc 1 do_update "$TEST_TMP/opencode.deb" "$DIGEST"
ARCH=amd64 PACKAGE=unrelated
expect_rc 1 do_update "$TEST_TMP/opencode.deb" "$DIGEST"
PACKAGE=opencode CURRENT=3.0.0
expect_rc 1 do_update "$TEST_TMP/opencode.deb" "$DIGEST"
[[ -z "$CALLS" ]]
printf 'ok - preview is read-only; digest, architecture, identity and downgrade checks precede writes\n'

reset_case
expect_rc 0 do_update "$TEST_TMP/opencode.deb" "$DIGEST"
[[ "$CALLS" == 'refresh install ' && "$CURRENT" == 2.4.2 ]]
CALLS='' PLAN='0 upgraded, 0 newly installed'
expect_rc 0 do_update "$TEST_TMP/opencode.deb" "$DIGEST"
[[ -z "$CALLS" ]]
printf 'ok - update verifies the target; an unchanged repeat performs no writes\n'

for conflict in 'Inst libc6 [2.38] (2.39)' 'Inst libnew (1.0)' 'Remv desktop-app [1.0]'; do
  reset_case
  FRESH_PLAN="$conflict"
  expect_rc 1 do_update "$TEST_TMP/opencode.deb" "$DIGEST"
  [[ "$CALLS" == 'refresh ' ]]
done
printf 'ok - refreshed plans cannot change dependencies or remove packages\n'

reset_case
UPDATE_RC=97
expect_rc 97 do_update "$TEST_TMP/opencode.deb" "$DIGEST"
[[ "$CALLS" == 'refresh ' ]]
reset_case
PLAN_RC=100
expect_rc 100 do_update "$TEST_TMP/opencode.deb" "$DIGEST"
[[ -z "$CALLS" ]]
reset_case
INSTALL_RC=42
expect_rc 42 do_update "$TEST_TMP/opencode.deb" "$DIGEST"
printf 'ok - resolver, refresh and install failures preserve their exit codes\n'

reset_case
PLAN=$'Remv opencode [1.17.10]\nRemv unrelated [1.0]'
expect_rc 1 do_remove
[[ -z "$CALLS" ]]
printf 'ok - removal cannot remove dependent packages\n'
