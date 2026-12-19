import json
import os
import subprocess
import sys
import tempfile

# ship-review-guard 회귀 테스트. 실행: python3 claude/.claude/hooks/tests/test_ship_review_guard.py
HOOK = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "ship-review-guard.py"
)


def tool_use(name, **tool_input):
    return {
        "type": "assistant",
        "message": {
            "content": [{"type": "tool_use", "name": name, "input": tool_input}]
        },
    }


REVIEW = tool_use("Agent", subagent_type="code-reviewer", prompt="리뷰")
PLAN_REVIEW = tool_use("Agent", subagent_type="plan-reviewer", prompt="plan")
SHIP = tool_use("Skill", skill="github-ship", args="--no-merge --no-review")
SKILL_CALL = ("Skill", {"skill": "github-ship", "args": "--no-merge"})


def run(transcript, call=SKILL_CALL, path="auto"):
    with tempfile.TemporaryDirectory() as tmp:
        if path == "auto":
            path = os.path.join(tmp, "t.jsonl")
            with open(path, "w") as handle:
                handle.write(
                    transcript
                    if isinstance(transcript, str)
                    else "\n".join(json.dumps(r) for r in transcript)
                )
        payload = {"tool_name": call[0], "tool_input": call[1], "transcript_path": path}
        result = subprocess.run(
            [sys.executable, HOOK],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
        )
    assert result.returncode == 0, result.stderr
    return "deny" in result.stdout


CASES = [
    ("리뷰 기록 있음 + 플래그 없음 -> deny", lambda: run([REVIEW]), True),
    (
        "--no-review 있음 -> 통과",
        lambda: run(
            [REVIEW],
            ("Skill", {"skill": "github-ship", "args": "--no-merge --no-review"}),
        ),
        False,
    ),
    (
        "--review 있음 -> 통과",
        lambda: run([REVIEW], ("Skill", {"skill": "github-ship", "args": "--review"})),
        False,
    ),
    (
        "리뷰 기록 없음 -> 통과",
        lambda: run([tool_use("Agent", subagent_type="Explore", prompt="x")]),
        False,
    ),
    (
        "리뷰가 직전 github-ship 보다 앞에만 있음 -> 통과",
        lambda: run([REVIEW, SHIP]),
        False,
    ),
    ("plan-reviewer 만 있음 -> 통과", lambda: run([PLAN_REVIEW]), False),
    (
        "transcript 없음/깨짐 -> 통과",
        lambda: run("not json\n{") or run([], path="/nonexistent/x.jsonl"),
        False,
    ),
    (
        "직접 Agent(github-ship) 호출 -> Skill 과 같은 판정",
        lambda: run(
            [REVIEW],
            ("Agent", {"subagent_type": "github-ship", "prompt": "작업 --no-merge"}),
        ),
        True,
    ),
]

failed = 0
for name, fn, want in CASES:
    got = fn()
    if got != want:
        failed += 1
        print(f"FAIL {name}: want_deny={want} got={got}")
print(f"{len(CASES) - failed}/{len(CASES)} pass")
sys.exit(1 if failed else 0)
