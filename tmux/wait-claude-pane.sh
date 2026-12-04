#!/bin/sh
# claude pane 이 사람을 기다리는 상태(waiting: 권한 창·질문, idle: 턴 끝)가 될 때까지 기다리고 그 상태를 출력한다
# 상태는 tmux-pane-claude.sh hook 이 적는 @claude_state 로 본다. Bash 10분 제한 안에 끝나게 기본 540초에서 끊는다
# 호출: wait-claude-pane.sh <pane> [timeout 초]   exit 0 = 상태 도달, 1 = 시간 초과(다시 부르면 된다), 2 = pane 없음
set -eu

pane_id=$1
timeout_seconds=${2:-540}
waited=0
while :; do
	# display-message 는 없는 pane 에도 성공하므로 목록에서 확인한다
	if ! tmux list-panes -a -F '#{pane_id}' | grep -qx "$pane_id"; then
		echo "wait-claude-pane: pane not found: $pane_id" >&2
		exit 2
	fi
	state=$(tmux display-message -p -t "$pane_id" '#{@claude_state}')
	case "$state" in
	waiting | idle)
		echo "$pane_id $state after ${waited}s"
		exit 0
		;;
	esac
	if [ "$waited" -ge "$timeout_seconds" ]; then
		echo "wait-claude-pane: $pane_id still ${state:-none} after ${timeout_seconds}s" >&2
		exit 1
	fi
	sleep 5
	waited=$((waited + 5))
done
