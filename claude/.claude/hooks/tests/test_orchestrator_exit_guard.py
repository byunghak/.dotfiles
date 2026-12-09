import json
import os
import subprocess
import sys

# orchestrator-exit-guard 회귀 테스트: (명령, 막혀야 하는지, stderr 에 있어야 할 문구). 실행: python3 claude/.claude/hooks/tests/test_orchestrator_exit_guard.py
HOOK = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "orchestrator-exit-guard.py"
)
CASES = [
    # 변수 target — 전용 메시지로 막는다
    ("tmux kill-pane -t $P", True, "shell variable"),
    ('for p in %1 %2; do tmux kill-pane -t "$p"; done', True, "shell variable"),
    # 없는 pane — 지금처럼 worker 아님으로 막는다
    ("tmux kill-pane -t %999999", True, "is not a worker"),
    # pane 을 닫는 명령이 아니면 통과
    ("echo hello", False, ""),
]


def run_hook(command):
    return subprocess.run(
        [sys.executable, HOOK],
        input=json.dumps({"tool_input": {"command": command}}),
        capture_output=True,
        text=True,
    )


failed = 0
for command, should_block, phrase in CASES:
    result = run_hook(command)
    blocked = result.returncode == 2
    if blocked != should_block or phrase not in result.stderr:
        failed += 1
        print(
            f"FAIL want_block={should_block} phrase={phrase!r} got={blocked} {result.stderr.strip()!r}: {command}"
        )
print(f"{len(CASES) - failed}/{len(CASES)} pass")
sys.exit(1 if failed else 0)
