import io
import json
import os
import runpy
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

# pr-ship-guard 의 Red 증거 검사 회귀 테스트. 실행: python3 claude/.claude/hooks/tests/test_pr_ship_guard_red.py
# 임시 디렉터리의 로그 파일만 읽어 git·gh·tmux 에 닿지 않는다
HOOK = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "pr-ship-guard.py"
)
HOOK_GLOBALS = runpy.run_path(HOOK, run_name="pr_ship_guard")
red_problems = HOOK_GLOBALS["_red_problems"]
decide = HOOK_GLOBALS["_decide"]


def runlog_text(cwd: str, exit_code: int, skip_lines: int = 0) -> str:
    return (
        f"+ bash -c go test ./...\n+ cwd={cwd} lock=heavy\n--- 출력 ---\n"
        f"exit={exit_code} skip_lines={skip_lines}\n"
    )


def write_log(logs: Path, name: str, text: str, mtime: int) -> None:
    path = logs / name
    path.write_text(text)
    os.utime(path, (mtime, mtime))


def main() -> None:
    root = Path(os.path.realpath(tempfile.mkdtemp()))
    worktree = str(root / "wt" / "12-topic")
    lane = f"{worktree}-a"
    other = f"{worktree}-other-topic"
    plans_root = root / "plans"
    logs = plans_root / "2026-12-06-12-topic" / "logs"
    logs.mkdir(parents=True)
    red_at, green_at = 1_000, 2_000
    # (묶음, Red 로그 내용 | None, Red 시각, Green cwd, Green 이 runlog 형식인가)
    batches = [
        ("1-a-b1", runlog_text(worktree, 1), red_at, worktree, True),  # 정상
        ("1-a-b2", None, red_at, worktree, True),  # Red 없음
        (
            "1-a-b3",
            runlog_text(worktree, 0),
            red_at,
            worktree,
            True,
        ),  # 실패하지 않은 Red
        (
            "1-a-b4",
            runlog_text(worktree, 1, skip_lines=2),
            red_at,
            worktree,
            True,
        ),  # SKIP
        ("1-a-b5", "FAIL\n", red_at, worktree, True),  # runlog 형식 아님
        (
            "1-a-b6",
            runlog_text(worktree, 1),
            green_at + 10,
            worktree,
            True,
        ),  # Green 뒤 Red
        ("1-b-b1", None, red_at, lane, True),  # lane worktree 도 이 PR 이다
        ("1-c-b1", None, red_at, other, True),  # 다른 PR worktree — 보지 않음
        (
            "1-d-b1",
            None,
            red_at,
            worktree,
            False,
        ),  # Green 이 runlog 아님 — 어느 PR 인지 몰라 보지 않음
    ]
    for stem, red_text, red_time, green_cwd, green_is_runlog in batches:
        if red_text is not None:
            write_log(logs, f"{stem}-red.txt", red_text, red_time)
        green_text = runlog_text(green_cwd, 0) if green_is_runlog else "ok\n"
        write_log(logs, f"{stem}-green.txt", green_text, green_at)

    problems = red_problems(plans_root, worktree)
    flagged = sorted(
        problem.split(":", 1)[0].rsplit("/", 1)[-1] for problem in problems
    )
    expected = sorted(
        f"{stem}-red.txt"
        for stem in ["1-a-b2", "1-a-b3", "1-a-b4", "1-a-b5", "1-a-b6", "1-b-b1"]
    )
    assert flagged == expected, f"flagged={flagged} expected={expected}"
    joined = "\n".join(problems)
    for phrase in [
        "Red 로그 없음",
        "exit=0",
        "SKIP 2줄",
        "runlog 형식 아님",
        "Green 보다 늦",
    ]:
        assert phrase in joined, f"사유 '{phrase}' 없음: {joined}"

    # 알림은 판정을 바꾸지 않고 문맥에만 붙는다
    captured = io.StringIO()
    with redirect_stdout(captured):
        decide("allow", "검증 로그 확인", "Red 증거(알림): x")
    output = json.loads(captured.getvalue())["hookSpecificOutput"]
    assert output["permissionDecision"] == "allow", output
    assert output["additionalContext"] == "Red 증거(알림): x", output
    print(f"ok: {len(problems)} problems, decide context 확인")


main()
