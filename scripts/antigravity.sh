#!/usr/bin/env bash
# Configure an existing Antigravity CLI; no installation, login, or model calls.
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
ops=plan,configure
desc=Auto mode and quieter output for an existing agy installation
META
}

status() {
  have_cmd agy || return 1
  [[ -z "${KIT_PROBE_ONLY:-}" ]] || return 0
  agy --version
}

_agy_safe_path() {
  local path="$1"
  [[ "$path" == /* && "$path" != / && "$path" != */../* && "$path" != */.. ]] || {
    log_err 'Use an absolute path without parent traversal.'; return 1;
  }
  while [[ "$path" != / ]]; do
    [[ ! -L "$path" ]] || { log_err "Refusing symlink: $path"; return 1; }
    path="${path%/*}"
    [[ -n "$path" ]] || path=/
  done
}

_agy_prepare() {
  _agy_settings="$HOME/.gemini/antigravity-cli/settings.json"
  _agy_open=1
  while (( $# )); do
    case "$1" in
      --settings-file)
        [[ $# -ge 2 ]] || { log_err '--settings-file needs a path.'; return 2; }
        _agy_settings="$2"; shift 2 ;;
      --no-open) _agy_open=0; shift ;;
      *) log_err "Unknown argument: $1"; return 2 ;;
    esac
  done
  have_cmd jq || { log_err 'jq is required; no dependency was installed.'; return 1; }
  _agy_safe_path "$_agy_settings" || return 1
  [[ -f "$_agy_settings" && -O "$_agy_settings" ]] || {
    log_err 'Settings must be an existing regular file owned by the current user. Sign in with agy first.'; return 1;
  }
  jq -e 'type == "object"' "$_agy_settings" >/dev/null 2>&1 || {
    log_err 'settings.json is not a JSON object; it was not changed.'; return 1;
  }
  _agy_profile="$_agy_root/configs/antigravity/recommended.json"
  _agy_before_hash="$(sha256sum -- "$_agy_settings" | cut -d ' ' -f 1)"
  _agy_changes="$(jq -n --slurpfile before "$_agy_settings" --slurpfile profile "$_agy_profile" '
    $profile[0] | to_entries | map(. as $p |
      {key: .key, before: $before[0][$p.key], after: .value,
       changed: (if $p.key == "agentMode" and ($before[0] | has("agentMode") | not)
         then false else $before[0][$p.key] != .value end)})')"
}

do_plan() {
  _agy_prepare "$@" || return $?
  printf 'Settings: %s\n' "$_agy_settings"
  jq -r '.[] | "\(if .changed then "change" else "keep" end) \(.key): \(.before|tojson) -> \(.after|tojson)"' <<<"$_agy_changes"
  printf 'Preserves models, credentials, permissions, MCP, plugins, and other settings.\n'
  printf 'Requires a personal account and a working terminal sandbox. Native runtime checks are separate.\n'
}

_agy_report() {
  jq -nr --slurpfile r "$_agy_run/report.json" '
    $r[0] as $r |
    "<!doctype html><html lang=\"zh-CN\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width\"><title>Antigravity CLI 配置报告</title>" +
    "<style>body{max-width:1000px;margin:32px auto;padding:0 20px;font:16px/1.7 system-ui}table{border-collapse:collapse;width:100%}td,th{padding:8px;border:1px solid #ccc;text-align:left}code{overflow-wrap:anywhere}</style>" +
    "<h1>Antigravity CLI 配置报告</h1><p>\($r.time|@html)</p>" +
    "<h2>结论与重点问题</h2><p>\($r.result|@html)。已检查 JSON 与 CLI 版本；原生配置加载、自动审批和模型执行需另行验收。</p>" +
    "<h2>用户待办与 Agent 后续建议</h2><p>用户：重开 agy。Agent：核对状态栏 auto，并在隔离目录验证一次编辑和测试命令；若 auto 不可用，检查账号与系统沙箱，不把默认回退视为成功。</p>" +
    "<h2>完整结果总表</h2><table><tr><th>设置</th><th>之前</th><th>目标</th><th>本次修改</th></tr>" +
    ([$r.changes[] | "<tr><td>\(.key|@html)</td><td>\(.before|tojson|@html)</td><td>\(.after|tojson|@html)</td><td>\(.changed)</td></tr>"] | join("")) + "</table>" +
    "<h2>检查范围与电脑信息</h2><p>\($r.cli_version|@html) · \($r.platform|@html)</p><code>\($r.settings|@html)</code>" +
    "<h2>前后变化</h2><p>仅合并表中设置；模型、推理强度、账号、既有权限和其他配置保留。Auto 对不可逆操作仍可请求确认。</p>" +
    "<p>备份：<code>\($r.backup|@html)</code>。恢复前比较当前配置与 settings.after.json，保留之后新增的修改，再撤销本次设置；不要直接覆盖已改变的文件。</p>" +
    "<h2>依据附录</h2><p><a href=\"https://antigravity.google/docs/cli/best-practices/\">官方最佳实践</a> · <a href=\"https://antigravity.google/docs/cli/reference/\">配置参考</a> · <a href=\"report.json\">JSON 记录</a></p></html>"
  ' >"$_agy_run/report.html"
}

do_configure() (
  [[ "$EUID" != 0 && -z "${SUDO_USER:-}" ]] || { log_err 'Run as the target user, without sudo.'; return 1; }
  umask 077
  _agy_prepare "$@" || return $?
  local version parent runs candidate='' backup='' result='配置已匹配，无需改写' changed=false
  have_cmd agy || { log_err 'Install and sign in with agy before configuring it.'; return 1; }
  version="$(agy --version)"
  if [[ ! "$version" =~ ^1\.[0-9]+\.[0-9]+$ ]] || ! dpkg --compare-versions "$version" ge 1.5.7; then
    log_err 'This profile requires agy 1.5.7+ (1.x); verify other versions before applying.'; return 1
  fi
  parent="$(dirname -- "$_agy_settings")"
  runs="$parent/ubuntu-setup-runs"
  _agy_safe_path "$runs" || return 1
  if [[ -e "$runs" ]]; then
    [[ -d "$runs" && -O "$runs" && "$(stat -c %a "$runs")" == 700 ]] || {
      log_err 'The run directory must be owned by you with mode 0700.'; return 1;
    }
  else
    mkdir -m 700 -- "$runs"
  fi
  _agy_run="$(mktemp -d "$runs/$(date -u +%Y%m%dT%H%M%SZ).XXXXXX")"
  trap '[[ -z "$candidate" ]] || rm -f -- "$candidate"' EXIT
  if jq -e 'any(.[]; .changed)' <<<"$_agy_changes" >/dev/null; then
    candidate="$(mktemp "$parent/.settings.XXXXXX")"
    jq -s '.[0] + .[1]' "$_agy_settings" "$_agy_profile" >"$candidate"
    [[ "$(sha256sum -- "$_agy_settings" | cut -d ' ' -f 1)" == "$_agy_before_hash" ]] || {
      log_err 'Settings changed during preparation; retry after closing other sessions.'; return 1;
    }
    # A unique private directory avoids backup_file's same-second name collisions.
    backup="$_agy_run/settings.before.json"
    cp -p -- "$_agy_settings" "$backup"
    chmod --reference="$_agy_settings" "$candidate"
    mv -- "$candidate" "$_agy_settings"
    candidate=''
    changed=true
    result='配置已保存'
  fi
  cp -p -- "$_agy_settings" "$_agy_run/settings.after.json"
  jq -n --arg time "$(date -Iseconds)" --arg version "$version" --arg platform "$(uname -srmo)" \
    --arg settings "$_agy_settings" --arg backup "$backup" --arg result "$result" \
    --argjson changes "$_agy_changes" --argjson changed "$changed" \
    '{time:$time,cli_version:$version,platform:$platform,settings:$settings,backup:$backup,
      result:$result,changed:$changed,changes:$changes,runtime_verified:false}' >"$_agy_run/report.json"
  _agy_report
  printf '%s\nHTML: %s/report.html\nJSON: %s/report.json\n' "$result" "$_agy_run" "$_agy_run"
  if (( _agy_open )) && have_cmd xdg-open; then
    xdg-open "$_agy_run/report.html" >/dev/null 2>&1 || log_warn 'Browser open request failed; the saved report remains available.'
  fi
)

usage() {
  cat <<'USAGE'
Usage: swkit antigravity <plan|configure|status|meta|help|ui>
       plan/configure [--settings-file /absolute/settings.json] [--no-open]

Configure an existing agy installation; never installs dependencies or signs in.
Default target: ~/.gemini/antigravity-cli/settings.json. plan is read-only.
Requires jq and agy 1.5.7+ (1.x); tested on Ubuntu 24.04 with agy 1.5.18.
Auto mode requires a personal account and working OS sandbox. Configure validates
JSON and CLI version only; verify the actual mode and tool use in a new session.
Existing model, account, permissions, MCP and plugin settings are preserved.
Backups and HTML/JSON reports are private, under the settings directory's
ubuntu-setup-runs/. --settings-file supports isolated rehearsal; it does not
change the settings path loaded by agy. Compare current files before restoring.
USAGE
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  kit_dispatch "$@"
fi
