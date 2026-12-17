#!/bin/sh
# cc-weekly-review 주기 실행 진입점 (launchd local.personal.cc-weekly-review 가 매주 월 10:00 에 부른다)
# headless `claude -p "/cc-weekly-review"` 로 돌려 tmux pane·Claude.app 없이도 산출물을 만든다
# 끝나면 결과 한 줄을 ~/.dotfiles/.claude/plans/cc-weekly-review-runs.log 에 붙인다 (orchestrator 가 읽고 보고)
# 호출: run.sh [--dry-run]   --dry-run 은 실행할 명령만 로그에 적는다
set -u

# launchd 는 PATH 가 짧고 locale 이 비어 있다 — gh·git·python3 와 한글 출력을 위해 채운다
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
LANG=en_US.UTF-8
export PATH LANG

repo=$HOME/.dotfiles
plans=$repo/.claude/plans
state_dir=$HOME/.claude/state/cc-weekly-review
notify_log=$plans/cc-weekly-review-runs.log
# private autoMode(--settings) 를 넣는 wrapper. launchd PATH 에 ~/.local/bin 이 없어 절대 경로로 부른다
claude_bin=$HOME/.local/bin/claude
timeout_sec=5400
budget_usd=20
dry_run=0

[ "${1:-}" = "--dry-run" ] && dry_run=1

mkdir -p "$state_dir" "$plans"
log_file=$state_dir/run.log
log() { echo "$(date '+%F %T') $*" >>"$log_file"; }
notify() { echo "$(date '+%F %T') $*" >>"$notify_log"; }

# 같은 날 산출물이 이미 있으면(수동 실행 등) 덮어쓰지 않게 시각을 붙인다
out=$plans/cc-weekly-review-$(date +%m%d).md
[ -e "$out" ] && out=$plans/cc-weekly-review-$(date +%m%d-%H%M).md

prompt="/cc-weekly-review headless 예약 실행이다. 사용자·orchestrator 에게 묻지 말고 끝까지 진행하고, 산출물은 $out 에 쓴다. 막힌 도구·확인 못 한 것은 산출물 '확인 못 한 것' 절에 적는다."

lock=$state_dir/lock
if ! mkdir "$lock" 2>/dev/null; then
	log "이미 실행 중(lock $lock) — 건너뜀"
	exit 0
fi
trap 'rmdir "$lock"' EXIT

if [ "$dry_run" = 1 ]; then
	log "dry-run: cd $repo && $claude_bin -p '$prompt' --max-budget-usd $budget_usd"
	exit 0
fi

run_out=$state_dir/last-run.json
log "시작 out=$out"
cd "$repo" || exit 1
timeout "$timeout_sec" "$claude_bin" -p "$prompt" \
	--name cc-weekly-review \
	--output-format json \
	--max-budget-usd "$budget_usd" \
	>"$run_out" 2>>"$log_file"
rc=$?

# 결과 JSON 의 비용·오류 여부만 뽑는다 (본문은 산출물 파일에 있다)
meta=$(python3 -I -c '
import json, sys
try:
    d = json.load(open(sys.argv[1]))
    print("error=%s cost=$%.2f turns=%s denials=%d" % (d.get("is_error"), d.get("total_cost_usd") or 0, d.get("num_turns"), len(d.get("permission_denials") or [])))
except Exception as e:
    print("결과 JSON 못 읽음: %s" % e)
' "$run_out" 2>&1)

if [ "$rc" = 0 ] && [ -s "$out" ]; then
	log "끝 rc=0 $meta"
	notify "cc-weekly-review 끝 · $out · $meta"
else
	log "실패 rc=$rc 산출물=$([ -s "$out" ] && echo 있음 || echo 없음) $meta"
	notify "cc-weekly-review 실패 rc=$rc · 산출물 없음 · 로그 $log_file · $meta"
	exit 1
fi
