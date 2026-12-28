import json
import os
import subprocess
import sys
import tempfile

# artifact-style-guard 회귀 테스트. 실행: python3 claude/.claude/hooks/tests/test_artifact_style_guard.py
HOOK = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "artifact-style-guard.py"
)

MARKED = (
    '<html><head><meta name="artifact-style" content="v1"></head><body>x</body></html>'
)
NONE = '<html><head><meta name="artifact-style" content="none"></head><body>x</body></html>'
PLAIN = "<html><body>x</body></html>"


def run(html, extra=None, name="page.html", write=True):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, name)
        if write:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(html)
        tool_input = {"file_path": path, **(extra or {})}
        result = subprocess.run(
            [sys.executable, HOOK],
            input=json.dumps({"tool_name": "Artifact", "tool_input": tool_input}),
            capture_output=True,
            text=True,
        )
    assert result.returncode == 0, result.stderr
    return result.stdout


def run_publish_files(html, served_as="index.html"):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "page.html")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(html)
        payload = {
            "tool_name": "mcp__claude-artifacts__publish_files",
            "tool_input": {
                "files": [
                    {"as": "style.css", "path": os.path.join(tmp, "style.css")},
                    {"as": served_as, "path": path},
                ]
            },
        }
        result = subprocess.run(
            [sys.executable, HOOK],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
        )
    assert result.returncode == 0, result.stderr
    return result.stdout


def denied(out):
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_marked_passes():
    assert run(MARKED) == ""


def test_none_passes():
    assert run(NONE) == ""


def test_missing_denied():
    out = run(PLAIN)
    assert denied(out) and "template.html" in out


def test_publish_files_missing_denied():
    assert denied(run_publish_files(PLAIN))


def test_publish_files_marked_passes():
    assert run_publish_files(MARKED) == ""


def test_publish_files_type_content_passes():
    assert run_publish_files(PLAIN, "deck/slide-1.html") == ""


def test_type_url_passes():
    assert run(PLAIN, {"type_url": "https://x/y"}) == ""


def test_read_passes():
    assert run(PLAIN, {"action": "read"}) == ""


def test_asset_passes():
    assert run(PLAIN, {"asset": True}) == ""


def test_non_html_passes():
    assert run(PLAIN, name="page.md") == ""


def test_missing_file_passes():
    assert run("", write=False) == ""


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} passed")
