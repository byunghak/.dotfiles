import os
import shutil
import subprocess
import sys
import tempfile

# restart-claude-pane.sh 회귀 테스트. 실행: python3 tmux/tests/test_restart_claude_pane.py
# 가짜 tmux 를 PATH 앞에 두어 실제 pane 을 다시 띄우지 않고, respawn-pane 에 넘긴 셸 명령을 비교한다
SCRIPT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "restart-claude-pane.sh"
)
SESSION = "11111111-2222-3333-4444-555555555555"
FAKE_TMUX = """#!/usr/bin/env bash
case "$1" in
show-options) printf '%s\\n' "$FAKE_SESSION" ;;
display-message) case "$*" in *pane_title*) printf '%s\\n' "$FAKE_TITLE" ;; *) echo /tmp ;; esac ;;
respawn-pane) printf '%s' "${@: -1}" > "$WORK/respawn-command" ;;
esac
"""


def respawn_command(title, session=SESSION):
    """제목이 title 인 pane 을 다시 띄울 때 respawn-pane 에 넘기는 명령. 다시 띄우지 않으면 None"""
    work = tempfile.mkdtemp()
    shutil.copyfile(SCRIPT, os.path.join(work, "restart-claude-pane.sh"))
    with open(os.path.join(work, "tmux"), "w") as fh:
        fh.write(FAKE_TMUX)
    os.chmod(os.path.join(work, "tmux"), 0o755)
    env = {
        "PATH": f"{work}:{os.environ['PATH']}",
        "WORK": work,
        "FAKE_TITLE": title,
        "FAKE_SESSION": session,
    }
    result = subprocess.run(
        ["sh", os.path.join(work, "restart-claude-pane.sh"), "%5"],
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    path = os.path.join(work, "respawn-command")
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        return fh.read()


def check_worker_keeps_env():
    """worker 는 spawn-claude-worker.sh 로 띄울 때와 같은 env 로 다시 뜬다"""
    assert respawn_command("✳ dotfiles-worker-12-topic") == (
        "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 CLAUDE_CODE_EFFORT_LEVEL=high "
        f"claude --resume {SESSION}"
    )


def check_orchestrator_medium():
    assert respawn_command("✳ dotfiles-orchestrator") == (
        f"CLAUDE_CODE_EFFORT_LEVEL=medium claude --resume {SESSION}"
    )


def check_other_session_plain():
    """worker·orchestrator 가 아닌 세션은 env 없이 settings 기본값을 쓴다"""
    assert respawn_command("✳ some session") == f"claude --resume {SESSION}"


def check_no_session_skips():
    assert respawn_command("✳ dotfiles-orchestrator", session="") is None


CHECKS = [
    check_worker_keeps_env,
    check_orchestrator_medium,
    check_other_session_plain,
    check_no_session_skips,
]
failed = 0
for check in CHECKS:
    try:
        check()
    except AssertionError as error:
        failed += 1
        print(f"FAIL {check.__name__}: {error}")
print(f"{len(CHECKS) - failed}/{len(CHECKS)} pass")
sys.exit(1 if failed else 0)
