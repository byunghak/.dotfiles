import json
import os
import shutil
import subprocess
import sys
import tempfile

# tmux-pane-claude 의 결정 대기 표시 회귀 테스트. 실행: python3 claude/.claude/hooks/tests/test_tmux_pane_claude_state.py
# 옵션 값을 이벤트 사이에 이어 가야 하므로 별도 socket 의 진짜 tmux 서버를 쓴다. 쓰던 tmux 서버는 건드리지 않는다
HOOK = os.environ.get("HOOK_UNDER_TEST") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "tmux-pane-claude.sh"
)
PROMPT = {"hook_event_name": "UserPromptSubmit"}
STOP = {"hook_event_name": "Stop"}
# 권한 창이 뜨고 약 6초 뒤에 오며 agent_id 가 없다
NOTIFY = {"hook_event_name": "Notification", "notification_type": "permission_prompt"}


def tool(event, agent=None, name="Bash"):
    payload = {
        "hook_event_name": event,
        "tool_name": name,
        "tool_input": {"command": "ls"},
    }
    if agent:
        payload["agent_id"] = agent
    return payload


def subagent_stop(agent):
    return {"hook_event_name": "SubagentStop", "agent_id": agent}


CASES = [
    # (이름, [(이벤트, 그 뒤 기대 상태), ...])
    (
        "subagent 권한 창이 시간 초과된 뒤 다시 일함",
        [
            (PROMPT, "busy"),
            (tool("PreToolUse", "a-1"), "busy"),
            (tool("PermissionRequest", "a-1"), "waiting"),
            (NOTIFY, "waiting"),
            (tool("PreToolUse", "a-1"), "waiting"),
            (tool("PostToolUse", "a-1"), "busy"),
        ],
    ),
    (
        "subagent 가 거부된 뒤 도구 없이 끝남",
        [
            (PROMPT, "busy"),
            (tool("PermissionRequest", "a-1"), "waiting"),
            (NOTIFY, "waiting"),
            (subagent_stop("a-1"), "busy"),
        ],
    ),
    (
        "main 이 쉬는 동안 background subagent 가 거부됨",
        [
            (PROMPT, "busy"),
            (STOP, "idle"),
            (tool("PermissionRequest", "a-1"), "waiting"),
            (NOTIFY, "waiting"),
            (tool("PostToolUse", "a-1"), "idle"),
        ],
    ),
    (
        "다른 subagent 가 일해도 기다리는 subagent 는 대기로 남음",
        [
            (PROMPT, "busy"),
            (tool("PermissionRequest", "a-1"), "waiting"),
            (tool("PostToolUse", "b-2"), "waiting"),
            (NOTIFY, "waiting"),
            (tool("PostToolUse", "b-2"), "waiting"),
            (subagent_stop("b-2"), "waiting"),
            (tool("PostToolUse", "a-1"), "busy"),
        ],
    ),
    (
        "subagent 둘이 함께 기다리면 둘 다 풀려야 돌아옴",
        [
            (PROMPT, "busy"),
            (tool("PermissionRequest", "a-1"), "waiting"),
            (tool("PermissionRequest", "b-2"), "waiting"),
            (NOTIFY, "waiting"),
            (tool("PostToolUse", "a-1"), "waiting"),
            (tool("PostToolUse", "b-2"), "busy"),
        ],
    ),
    (
        "main 이 기다리는 동안 subagent 가 일해도 대기로 남음",
        [
            (PROMPT, "busy"),
            (tool("PermissionRequest"), "waiting"),
            (NOTIFY, "waiting"),
            (tool("PostToolUse", "a-1"), "waiting"),
            (tool("PostToolUse"), "busy"),
        ],
    ),
    (
        "main 의 질문 창",
        [
            (PROMPT, "busy"),
            (tool("PreToolUse", name="AskUserQuestion"), "waiting"),
            (NOTIFY, "waiting"),
            (tool("PostToolUse", name="AskUserQuestion"), "busy"),
        ],
    ),
]


def run_case(tmux, env, events):
    # 제목에 -worker- 를 넣어 결정 대기 macOS 알림이 뜨지 않게 한다
    pane = tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "sleep 600")
    tmux("select-pane", "-t", pane, "-T", "test-worker-state")
    actual_states = []
    for event, _ in events:
        subprocess.run(
            ["bash", HOOK],
            input=json.dumps({"session_id": "test-session", **event}),
            text=True,
            env={**env, "TMUX_PANE": pane},
            check=True,
        )
        actual_states.append(
            tmux("display-message", "-p", "-t", pane, "#{@claude_state}")
        )
    return actual_states


def main():
    real_tmux = shutil.which("tmux")
    if not real_tmux:
        print("skip: tmux 없음")
        return
    failures = []
    with tempfile.TemporaryDirectory() as work_dir:
        socket_path = os.path.join(work_dir, "s")
        wrapper_path = os.path.join(work_dir, "tmux")
        with open(wrapper_path, "w") as wrapper:
            wrapper.write(
                f'#!/bin/sh\nexec "{real_tmux}" -f /dev/null -S "{socket_path}" "$@"\n'
            )
        os.chmod(wrapper_path, 0o755)
        env = {
            "PATH": f"{work_dir}:{os.environ['PATH']}",
            "HOME": os.environ["HOME"],
            # UTF-8 로케일이 없으면 tmux 가 hook 의 구분자 \x1f 를 _ 로 바꿔 출력한다
            "LC_ALL": "en_US.UTF-8",
        }

        def tmux(*args):
            return subprocess.run(
                [wrapper_path, *args],
                env=env,
                text=True,
                capture_output=True,
                check=True,
            ).stdout.strip()

        tmux("new-session", "-d", "-x", "200", "-y", "50", "sleep 600")
        try:
            for name, events in CASES:
                expected_states = [state for _, state in events]
                actual_states = run_case(tmux, env, events)
                passed = actual_states == expected_states
                print(f"{'ok' if passed else 'FAIL'}: {name}")
                if not passed:
                    print(f"  expected {expected_states}\n  got      {actual_states}")
                    failures.append(name)
        finally:
            tmux("kill-server")
    if failures:
        sys.exit(f"{len(failures)} case(s) failed")


if __name__ == "__main__":
    main()
