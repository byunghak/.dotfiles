import json
import os
import subprocess
import sys
import tempfile

# artifact-tells-warn 회귀 테스트. 실행: python3 claude/.claude/hooks/tests/test_artifact_tells_warn.py
HOOK = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "artifact-tells-warn.py"
)

CLEAN = (
    "<html><body><h1>결과</h1><p>지연이 120ms 에서 80ms 로 줄었다.</p></body></html>"
)


def table(rows):
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<html><body><table>{body}</table></body></html>"


def run(html, tool_name="Artifact", extra=None, name="page.html", write=True):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, name)
        if write:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(html)
        tool_input = {"file_path": path, **(extra or {})}
        result = subprocess.run(
            [sys.executable, HOOK],
            input=json.dumps({"tool_name": tool_name, "tool_input": tool_input}),
            capture_output=True,
            text=True,
        )
    assert result.returncode == 0, result.stderr
    assert "deny" not in result.stdout
    return result.stdout


def warned(out, needle=""):
    if not out:
        return False
    data = json.loads(out)["hookSpecificOutput"]
    return data["hookEventName"] == "PreToolUse" and needle in data["additionalContext"]


def run_publish_files(html):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "page.html")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(html)
        payload = {
            "tool_name": "mcp__claude-artifacts__publish_files",
            "tool_input": {"files": [{"as": "index.html", "path": path}]},
        }
        return subprocess.run(
            [sys.executable, HOOK],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            check=True,
        ).stdout


SAME_COL = table([["항목", "판정"], ["a", "일치"], ["b", "일치"], ["c", "일치"]])
DIFF_COL = table([["항목", "판정"], ["a", "일치"], ["b", "불일치"], ["c", "일치"]])

CASES = [
    (
        "worker 용어 걸림",
        lambda: warned(run("<p>worker 가 확인 뒤 넘김</p>"), "작업 과정"),
    ),
    (
        "x-orchestrator 걸림",
        lambda: warned(run("<p>x-orchestrator 로 넘김</p>"), "작업 과정"),
    ),
    ("check: 줄 걸림", lambda: warned(run("<p>check: 질문 4/4</p>"), "작업 과정")),
    ("상태 파일 걸림", lambda: warned(run("<p>출처: 상태 파일</p>"), "작업 과정")),
    (
        "(확인 필요) 10회 걸림",
        lambda: warned(run("<p>" + "값 (확인 필요) " * 10 + "</p>"), "확인 필요"),
    ),
    (
        "(확인 필요) 9회 통과",
        lambda: not warned(run("<p>" + "값 (확인 필요) " * 9 + "</p>")),
    ),
    ("같은 값 열 걸림", lambda: warned(run(SAME_COL), "표 열")),
    ("값이 다른 열 통과", lambda: not warned(run(DIFF_COL))),
    ("깨끗한 글 통과", lambda: run(CLEAN) == ""),
    (
        "worker-pool 오탐 제외",
        lambda: not warned(run("<p>airflow worker-pool 크기</p>")),
    ),
    (
        "script 안 worker 무시",
        lambda: not warned(run("<script>const worker = 1;</script><p>본문</p>")),
    ),
    (
        "action=read 통과",
        lambda: run("<p>worker 가</p>", extra={"action": "read"}) == "",
    ),
    ("action 없음은 publish 로 검사", lambda: warned(run("<p>worker 가</p>"))),
    (
        "type_url 게시도 검사",
        lambda: warned(run("<p>worker 가</p>", extra={"type_url": "https://x/y"})),
    ),
    ("publish_files 도 검사", lambda: warned(run_publish_files("<p>worker 가</p>"))),
    ("html 아님 통과", lambda: run("worker 가", name="page.md") == ""),
    ("다른 tool 통과", lambda: run("<p>worker 가</p>", tool_name="Write") == ""),
    ("파일 없음 통과", lambda: run("", write=False) == ""),
]

failed = 0
for name, fn in CASES:
    if not fn():
        failed += 1
        print(f"FAIL {name}")
print(f"{len(CASES) - failed}/{len(CASES)} pass")
sys.exit(1 if failed else 0)
