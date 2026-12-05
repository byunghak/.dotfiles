import json
import os
import subprocess
import sys
import tempfile

# tmux-pane-claude 의 pane 찾기 회귀 테스트. 실행: python3 claude/.claude/hooks/tests/test_tmux_pane_claude.py
# 가짜 tmux 를 PATH 앞에 두어 실제 pane 을 건드리지 않고, 받은 인자를 로그로 남긴다
HOOK = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "tmux-pane-claude.sh"
)
FAKE_TMUX = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$FAKE_TMUX_LOG"
case "$1" in
list-panes) printf '%b' "$FAKE_PANES" ;;
display-message) echo ;;
esac
"""
EVENT = json.dumps(
    {"hook_event_name": "UserPromptSubmit", "session_id": "test-session"}
)
UNRELATED_PANE_PID = 99999999


def run_hook(work_dir, tmux_pane, fake_panes, via_intermediate_shell):
    log_path = os.path.join(work_dir, "tmux.log")
    open(log_path, "w").close()
    env = {
        "PATH": f"{work_dir}:{os.environ['PATH']}",
        "HOME": os.environ["HOME"],
        "FAKE_TMUX_LOG": log_path,
        "FAKE_PANES": fake_panes,
    }
    if tmux_pane is not None:
        env["TMUX_PANE"] = tmux_pane
    # 중간 shell 을 두면 hook 의 부모가 이 프로세스가 아니게 되어 조상을 한 단계 이상 거슬러 올라가야 한다
    command = (
        ["sh", "-c", f'bash "{HOOK}"; true']
        if via_intermediate_shell
        else ["bash", HOOK]
    )
    subprocess.run(command, input=EVENT, text=True, env=env, check=True)
    with open(log_path) as log_file:
        return log_file.read()


def written_panes(tmux_log):
    # set-option·display-message 등의 -t 대상 pane 을 모은다
    panes = set()
    for line in tmux_log.splitlines():
        tokens = line.split()
        panes.update(
            tokens[i + 1] for i, token in enumerate(tokens[:-1]) if token == "-t"
        )
    return panes


def main():
    my_pid = os.getpid()
    cases = [
        # (이름, TMUX_PANE, list-panes 출력, 중간 shell, 기대 대상 pane 집합)
        ("TMUX_PANE 있음", "%5", f"{my_pid} %77\\n", False, {"%5"}),
        (
            "비었고 부모가 pane",
            None,
            f"{my_pid} %77\\n{UNRELATED_PANE_PID} %88\\n",
            False,
            {"%77"},
        ),
        (
            "비었고 조부모가 pane",
            None,
            f"{UNRELATED_PANE_PID} %88\\n{my_pid} %77\\n",
            True,
            {"%77"},
        ),
        ("비었고 못 찾음", None, f"{UNRELATED_PANE_PID} %88\\n", True, set()),
    ]
    failures = []
    with tempfile.TemporaryDirectory() as work_dir:
        fake_tmux_path = os.path.join(work_dir, "tmux")
        with open(fake_tmux_path, "w") as fake_tmux:
            fake_tmux.write(FAKE_TMUX)
        os.chmod(fake_tmux_path, 0o755)
        for name, tmux_pane, fake_panes, via_shell, expected_panes in cases:
            actual_panes = written_panes(
                run_hook(work_dir, tmux_pane, fake_panes, via_shell)
            )
            status = "ok" if actual_panes == expected_panes else "FAIL"
            print(
                f"{status}: {name} — expected {sorted(expected_panes)}, got {sorted(actual_panes)}"
            )
            if status == "FAIL":
                failures.append(name)
    if failures:
        sys.exit(f"{len(failures)} case(s) failed: {failures}")


if __name__ == "__main__":
    main()
