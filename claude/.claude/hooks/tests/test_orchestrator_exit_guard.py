import json
import os
import subprocess
import sys

# orchestrator-exit-guard 회귀 테스트: (명령, 막혀야 하는지, stderr 에 있어야 할 문구). 실행: python3 claude/.claude/hooks/tests/test_orchestrator_exit_guard.py
HOOK = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "orchestrator-exit-guard.py"
)
CASES = [
    # 값을 모르는 변수 target — 전용 메시지로 막는다
    ("tmux kill-pane -t $P", True, "shell variable"),
    (
        'for p in $(tmux list-panes); do tmux kill-pane -t "$p"; done',
        True,
        "shell variable",
    ),
    # 루프 안에서 다시 대입한 변수는 펼치지 않는다
    ("for p in %1; do p=%2; tmux kill-pane -t $p; done", True, "shell variable"),
    # 리터럴 루프는 펼쳐 pane 마다 검사한다 — 없는 pane 은 worker 아님으로 막힌다
    (
        'for p in %999998 %999999; do tmux kill-pane -t "$p"; done',
        True,
        "%999998 is not a worker",
    ),
    # 없는 pane — 지금처럼 worker 아님으로 막는다
    ("tmux kill-pane -t %999999", True, "is not a worker"),
    # 같은 명령 안의 리터럴 대입은 펼쳐 검사한다 (없는 pane 이라 worker 아님으로 막힘)
    ("P=%999999; tmux kill-pane -t $P", True, "%999999 is not a worker"),
    ('P="%999999"; tmux kill-pane -t "$P"', True, "%999999 is not a worker"),
    # 두 번 대입하거나 리터럴이 아닌 대입은 값을 모르니 변수로 막는다
    ("P=%1; P=%2; tmux kill-pane -t $P", True, "shell variable"),
    ("P=$(tmux list-panes); tmux kill-pane -t $P", True, "shell variable"),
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


def tmux(*args):
    return subprocess.run(
        ["tmux", *args], capture_output=True, text=True
    ).stdout.strip()


failed = 0
total = 0


def check(command, should_block, phrase):
    global failed, total
    total += 1
    result = run_hook(command)
    blocked = result.returncode == 2
    if blocked != should_block or phrase not in result.stderr:
        failed += 1
        print(
            f"FAIL want_block={should_block} phrase={phrase!r} got={blocked} {result.stderr.strip()!r}: {command}"
        )


for case in CASES:
    check(*case)

session = f"exit-guard-test-{os.getpid()}"
first = tmux("new-session", "-d", "-s", session, "-P", "-F", "#{pane_id}", "sleep 60")
if first:
    try:
        second = tmux("split-window", "-t", first, "-P", "-F", "#{pane_id}", "sleep 60")
        for pane in (first, second):
            tmux("select-pane", "-t", pane, "-T", "✳ test-worker-exit-guard")
            tmux("set", "-p", "-t", pane, "@claude_state", "idle")
        loop = f"for p in {first} {second}; do ~/.dotfiles/tmux/claude-pane-ready.sh $p && tmux kill-pane -t $p; done"
        # 둘 다 idle 이면 통과
        check(loop, False, "")
        # 하나라도 busy 면 루프 전체를 막는다
        tmux("set", "-p", "-t", second, "@claude_state", "busy")
        check(loop, True, f"{second} is busy")
    finally:
        tmux("kill-session", "-t", session)
else:
    print("skip live-pane cases: no tmux server")

print(f"{total - failed}/{total} pass")
sys.exit(1 if failed else 0)
