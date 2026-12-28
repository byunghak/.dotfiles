import json
import os
import subprocess
import sys
import tempfile

# notion-tells-check 회귀 테스트. 실행: python3 claude/.claude/hooks/tests/test_notion_tells_check.py
HOOK = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "notion-tells-check.py"
)
PREFIX = "mcp__claude_ai_Notion__notion-"
LONG = " ".join(
    f"{n}번 파드는 쓰지 않은 예산 {n * 7}원을 반환합니다." for n in range(40)
)
OTHER = " ".join(
    f"{n}일차 배포에서 이미지 크기가 {n * 3}MB 줄었습니다." for n in range(40)
)
NEW = " ".join(
    f"{n}번째 회의에서 담당자가 일정 {n * 5}건을 미뤘습니다." for n in range(80)
)
# 문장 절반의 서술어를 바꾼 글
REVISED = LONG.replace("반환합니다", "돌려보냅니다", 20)
SHORT = "쓰지 않은 예산은 반환합니다."


def run(tmp, tool, tool_input, session="s1"):
    """거부하면 True."""
    result = subprocess.run(
        [sys.executable, HOOK],
        input=json.dumps(
            {"session_id": session, "tool_name": tool, "tool_input": tool_input}
        ),
        capture_output=True,
        text=True,
        env={**os.environ, "TMPDIR": tmp},
    )
    assert result.returncode == 0, result.stderr
    if not result.stdout:
        return False
    output = json.loads(result.stdout)["hookSpecificOutput"]
    return output["permissionDecision"] == "deny"


def create(text, parent="p1"):
    return {"parent": {"page_id": parent}, "pages": [{"content": text}]}


def replace(text, page="p1"):
    return {"page_id": page, "command": "replace_content", "new_str": text}


def edits(old, new):
    return {"page_id": "p1", "content_updates": [{"old_str": old, "new_str": new}]}


# (이름, [(도구, 입력, 거부 기대), ...])
CASES = [
    (
        "새 글은 한 번 멈추고, 고쳐서 다시 부르면 통과, 그다음 글은 다시 멈춤",
        [
            ("create-pages", create(LONG), True),
            ("create-pages", create(REVISED), False),
            ("create-pages", create(OTHER), True),
        ],
    ),
    (
        "같은 페이지에 다른 글이 끼어들어도 글마다 한 번씩 멈춤",
        [
            ("update-page", replace(LONG), True),
            ("update-page", replace(OTHER), True),
            ("update-page", replace(REVISED), False),
            ("update-page", replace(OTHER), False),
        ],
    ),
    (
        "멈춘 글에 새 글을 더 길게 붙이면 다시 멈춤",
        [
            ("update-page", replace(LONG), True),
            ("update-page", replace(LONG + OTHER * 3 + NEW), True),
        ],
    ),
    (
        "멈춘 글을 나눠 올리면 모두 통과",
        [
            ("update-page", replace(LONG + OTHER), True),
            ("update-page", replace(LONG), False),
            ("update-page", replace(OTHER), False),
        ],
    ),
    ("짧은 글 통과", [("create-pages", create(SHORT), False)]),
    ("영어 글 통과", [("create-pages", create("budget is returned " * 100), False)]),
    ("바꿀 옛 글만 길면 통과", [("update-page", edits(LONG, SHORT), False)]),
    ("바꾼 새 글이 길면 멈춤", [("update-page", edits(SHORT, LONG), True)]),
    (
        "메모리 저장 통과",
        [("create-pages", {"parent": "memory", "pages": [{"content": LONG}]}, False)],
    ),
    ("다른 도구 통과", [("create-comment", {"content": LONG}, False)]),
    ("입력 모양이 달라도 통과", [("create-pages", {"pages": "x"}, False)]),
]

failed = 0
for name, calls in CASES:
    with tempfile.TemporaryDirectory() as tmp:
        actual = [run(tmp, PREFIX + tool, tool_input) for tool, tool_input, _ in calls]
    if actual != [expected for _, _, expected in calls]:
        failed += 1
        print(f"FAIL {name}: {actual}")
print(f"{len(CASES) - failed}/{len(CASES)} pass")
sys.exit(1 if failed else 0)
