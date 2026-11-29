#!/usr/bin/env python3
"""worker 권한 창을 orchestrator 로 중계한다.

PermissionRequest: worker pane 에 권한 창이 뜨면 turn 이 멈춰 `결정 필요` 를 못 보내므로,
  - worker 자기 저장소의 `.claude/plans/**` Edit·Write 는 allow 로 돌려준다
  - 그 밖은 같은 묶음 orchestrator pane 에 `[worker-permission] ...` 한 줄을 넣는다.
    orchestrator 가 ready(idle·입력 칸 빔) 가 아니면 큐 파일에 쌓는다
Stop: orchestrator 가 턴을 끝낼 때 큐에 쌓인 줄을 block reason 으로 넘겨 그 자리에서 처리하게 한다.
  send-keys 를 쓰지 않아 사용자가 입력 중인 글과 겹치지 않는다
"""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
from pathlib import Path

WORKER_MARK = "-worker-"
ORCHESTRATOR_SUFFIX = "-orchestrator"
PLAN_EDIT_TOOLS = ("Edit", "Write", "MultiEdit")
RELAY_TAG = "[worker-permission]"
SUMMARY_MAX_CHARS = 160
TMUX_TIMEOUT_SECONDS = 3
PANE_READY_SCRIPT = Path.home() / ".dotfiles/tmux/claude-pane-ready.sh"
QUEUE_DIR = Path.home() / ".claude/state/worker-permission-queue"


def main() -> None:
    hook_input = json.load(sys.stdin)
    pane = os.environ.get("TMUX_PANE")
    if not pane:
        return
    event = hook_input["hook_event_name"]
    if event == "PermissionRequest":
        handle_permission_request(hook_input, pane)
    elif event == "Stop":
        handle_orchestrator_stop(hook_input, pane)


def handle_permission_request(hook_input: dict, pane: str) -> None:
    session_name = session_name_of(tmux("display", "-p", "-t", pane, "#{pane_title}"))
    if WORKER_MARK not in session_name:
        return
    if is_own_plan_edit(hook_input):
        print_allow()
        return
    orchestrator_name = session_name.split(WORKER_MARK, 1)[0] + ORCHESTRATOR_SUFFIX
    orchestrator_pane = find_pane(orchestrator_name)
    if orchestrator_pane is None:
        # 중계할 곳이 없으면 평소 창을 그대로 둔다
        return
    relay_line = (
        f"{RELAY_TAG} {session_name} ({pane}) 권한 대기: "
        f"{hook_input['tool_name']} {summarize_tool_input(hook_input['tool_input'])}"
    )
    if pane_ready(orchestrator_pane):
        send_prompt(orchestrator_pane, relay_line)
    else:
        enqueue(orchestrator_pane, relay_line)


def handle_orchestrator_stop(hook_input: dict, pane: str) -> None:
    # 같은 턴에 한 번만 넘긴다 — 처리 중 다시 Stop 이 와도 반복하지 않게
    if hook_input.get("stop_hook_active"):
        return
    queued_lines = drain_queue(pane)
    if not queued_lines:
        return
    reason = (
        "턴 중에 worker 권한 창 중계가 쌓였다. orchestrator skill 의 [worker-permission] 절대로 처리할 것:\n"
        + "\n".join(queued_lines)
    )
    print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))


def is_own_plan_edit(hook_input: dict) -> bool:
    if hook_input["tool_name"] not in PLAN_EDIT_TOOLS:
        return False
    file_path = hook_input["tool_input"].get("file_path")
    if not file_path:
        return False
    repo_root = git_toplevel(hook_input["cwd"])
    if repo_root is None:
        return False
    plans_dir = (Path(repo_root) / ".claude/plans").resolve()
    target = Path(file_path).resolve()
    return target.is_relative_to(plans_dir) and target.suffix == ".md"


def summarize_tool_input(tool_input: dict) -> str:
    raw = (
        tool_input.get("command")
        or tool_input.get("file_path")
        or json.dumps(tool_input, ensure_ascii=False)
    )
    one_line = " ".join(str(raw).split())
    if len(one_line) <= SUMMARY_MAX_CHARS:
        return one_line
    return one_line[: SUMMARY_MAX_CHARS - 1] + "…"


def print_allow() -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PermissionRequest",
                    "decision": {"behavior": "allow"},
                }
            }
        )
    )


def find_pane(session_name: str) -> str | None:
    for row in tmux("list-panes", "-a", "-F", "#{pane_id}\t#{pane_title}").splitlines():
        pane_id, _, title = row.partition("\t")
        if session_name_of(title) == session_name:
            return pane_id
    return None


def pane_ready(pane: str) -> bool:
    completed = subprocess.run(
        [str(PANE_READY_SCRIPT), pane], capture_output=True, text=True, timeout=TMUX_TIMEOUT_SECONDS
    )
    return completed.returncode == 0


def send_prompt(pane: str, line: str) -> None:
    tmux("send-keys", "-t", pane, "-l", line)
    tmux("send-keys", "-t", pane, "Enter")


def enqueue(orchestrator_pane: str, line: str) -> None:
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    with open(queue_path(orchestrator_pane), "a", encoding="utf-8") as queue_file:
        fcntl.flock(queue_file, fcntl.LOCK_EX)
        queue_file.write(line + "\n")


def drain_queue(orchestrator_pane: str) -> list[str]:
    path = queue_path(orchestrator_pane)
    if not path.exists():
        return []
    with open(path, "r+", encoding="utf-8") as queue_file:
        fcntl.flock(queue_file, fcntl.LOCK_EX)
        lines = [line.rstrip("\n") for line in queue_file if line.strip()]
        queue_file.truncate(0)
    return lines


def queue_path(orchestrator_pane: str) -> Path:
    return QUEUE_DIR / f"{orchestrator_pane.lstrip('%')}.txt"


def git_toplevel(cwd: str) -> str | None:
    completed = subprocess.run(
        ["git", "-C", cwd, "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        timeout=TMUX_TIMEOUT_SECONDS,
    )
    return completed.stdout.strip() if completed.returncode == 0 else None


def session_name_of(pane_title: str) -> str:
    """pane 제목은 `<상태 아이콘> <세션 이름>` 꼴이라 마지막 단어가 세션 이름이다."""
    words = pane_title.split()
    return words[-1] if words else ""


def tmux(*args: str) -> str:
    completed = subprocess.run(
        ["tmux", *args], capture_output=True, text=True, timeout=TMUX_TIMEOUT_SECONDS, check=True
    )
    return completed.stdout.strip()


if __name__ == "__main__":
    main()
