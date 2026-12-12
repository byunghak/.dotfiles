#!/bin/sh
# 세션 묶음 worker 를 orchestrator 의 tmux window 에 새 pane 으로 띄우고 window 를 다시 배치한다. 새 pane ID 를 출력한다
# worker 가 있으면 가장 높은 worker pane 을 위아래로 나눈다 (접힌 worker 는 1줄이라 tmux 가 나누지 못한다). 없으면 orchestrator pane 을 좌우로 나눈다
# -d 로 커서를 지금 pane 에 둔다. 빼면 새 worker 로 옮겨 가 사용자가 보던 화면이 바뀐다
# worker 는 CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 로 띄워 Bash·Agent 의 run_in_background 를 없앤다. background 완료 알림마다 새 턴이 열려 context 전체를 다시 읽기 때문이다
# 호출 (orchestrator pane 에서): spawn-claude-worker.sh <세션 이름> {<task prompt> | --prompt-file <파일>} [--dir <repo 경로>]
# --prompt-file 은 prompt 를 파일에서 읽는다. 명령줄에 prompt 문장을 넣지 않아 remote-command-guard 가 문장 속 단어(env |·curl 등)에 막지 않는다
# --dir 는 worker 를 띄울 repo. 그 repo 의 .claude skill·agent 를 읽게 하려면 필요하다. 없으면 orchestrator pane 경로
set -eu

worker_name=$1
if [ "$2" = --prompt-file ]; then
	prompt_file=${3:?spawn-claude-worker: --prompt-file needs a file path}
	if [ ! -f "$prompt_file" ]; then
		echo "spawn-claude-worker: --prompt-file is not a file: $prompt_file" >&2
		exit 1
	fi
	task_prompt=$(cat "$prompt_file")
	if [ -z "$task_prompt" ]; then
		echo "spawn-claude-worker: --prompt-file is empty: $prompt_file" >&2
		exit 1
	fi
	shift 3
else
	task_prompt=$2
	shift 2
fi
start_dir=
if [ $# -gt 0 ]; then
	if [ "$1" != --dir ] || [ $# -ne 2 ]; then
		echo "spawn-claude-worker: optional args must be: --dir <repo path> (got: $*)" >&2
		exit 1
	fi
	start_dir=$2
	if [ ! -d "$start_dir" ]; then
		echo "spawn-claude-worker: --dir is not a directory: $start_dir" >&2
		exit 1
	fi
fi
case "$worker_name" in
*[!a-z0-9-]*)
	echo "spawn-claude-worker: session name allows only a-z, 0-9, - (got: $worker_name)" >&2
	exit 1
	;;
*-worker-*) ;;
*)
	echo "spawn-claude-worker: session name must contain -worker- (got: $worker_name)" >&2
	exit 1
	;;
esac

orchestrator_pane=$TMUX_PANE
window_id=$(tmux display-message -p -t "$orchestrator_pane" '#{window_id}')
if [ -z "$start_dir" ]; then
	start_dir=$(tmux display-message -p -t "$orchestrator_pane" '#{pane_current_path}')
fi

# 새 pane 의 셸 명령에 작은따옴표로 넣을 수 있게 prompt 안의 작은따옴표를 닫고-이스케이프-다시 여는 꼴로 바꾼다
first_prompt="Skill 도구로 session-worker skill 을 불러 따른다. 과제가 조사·측정·원인 확인이면 research skill 도 불러 따른다. 이 세션은 $worker_name. $task_prompt"
quoted_prompt=$(printf '%s' "$first_prompt" | sed "s/'/'\\\\''/g")

tallest_worker_pane=$(tmux list-panes -t "$window_id" -F '#{pane_height} #{pane_id}' |
	grep -v " $orchestrator_pane\$" | sort -n | tail -1 | cut -d' ' -f2)
if [ -n "$tallest_worker_pane" ]; then
	split_target=$tallest_worker_pane
	split_direction=-v
else
	split_target=$orchestrator_pane
	split_direction=-h
fi

# worker effort A/B: 실제 작업에서 high·medium 효과를 비교하려고 이름 해시로 절반을 medium 으로 띄운다. 끝나면 high 고정으로 되돌린다
# env 로 주는 이유: --effort 와 달리 세션 안 /effort 보다 우선해, 누가 /effort 를 눌러도 worker 값이 바뀌지 않는다
if [ $(($(printf '%s' "$worker_name" | cksum | cut -d' ' -f1) % 2)) -eq 0 ]; then
	worker_effort=medium
else
	worker_effort=high
fi
worker_pane=$(tmux split-window -d "$split_direction" -t "$split_target" -c "$start_dir" -P -F '#{pane_id}' \
	"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 CLAUDE_CODE_EFFORT_LEVEL=$worker_effort claude -n $worker_name '$quoted_prompt'")
tmux set -p -t "$worker_pane" @claude_effort "$worker_effort"
# 비교 때 transcript 와 맞출 기록. pane 옵션은 pane 을 닫으면 사라진다
printf '%s\t%s\t%s\t%s\n' "$(date '+%Y-%m-%dT%H:%M:%S')" "$worker_name" "$worker_effort" "$start_dir" >>"$HOME/.claude/worker-effort-ab.tsv"
echo "$worker_pane"
"$(dirname "$0")/layout-claude-window.sh" "$window_id"
