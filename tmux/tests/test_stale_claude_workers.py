import json
import os
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone

# stale-claude-workers.py 회귀 테스트. 실행: python3 tmux/tests/test_stale_claude_workers.py
# 가짜 tmux 가 FAKE_PANES 를 list-panes 결과로 내고, 가짜 HOME 아래 transcript·상태 파일을 둔다
SCRIPT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "stale-claude-workers.py"
)
FAKE_TMUX = """#!/usr/bin/env bash
case "$1" in
list-panes) printf '%s' "$FAKE_PANES" ;;
esac
"""
SECRET = "SECRET-SCREEN-VALUE"


def ago(hours):
    t = datetime.now(timezone.utc) - timedelta(hours=hours)
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def assistant_text(text, hours, api_error=False):
    entry = {
        "type": "assistant",
        "timestamp": ago(hours),
        "message": {"role": "assistant", "content": [{"type": "text", "text": text}]},
    }
    if api_error:
        entry["isApiErrorMessage"] = True
    return entry


def send_message(text, hours):
    return {
        "type": "assistant",
        "timestamp": ago(hours),
        "message": {
            "role": "assistant",
            "content": [
                {
                    "type": "tool_use",
                    "name": "SendMessage",
                    "input": {"to": "g-orchestrator", "message": text},
                }
            ],
        },
    }


def incoming(hours):
    return {
        "type": "user",
        "timestamp": ago(hours),
        "message": {
            "role": "user",
            "content": "Another Claude session sent a message:\n"
            '<cross-session-message from="x">orchestrator 결정: A</cross-session-message>',
        },
    }


class Env:
    def __init__(self):
        self.home = tempfile.mkdtemp()
        self.bin = tempfile.mkdtemp()
        self.project = os.path.join(self.home, "project")
        os.makedirs(os.path.join(self.project, ".claude", "plans"))
        os.makedirs(os.path.join(self.home, ".claude", "projects", "p"))
        with open(os.path.join(self.bin, "tmux"), "w") as fh:
            fh.write(FAKE_TMUX)
        os.chmod(os.path.join(self.bin, "tmux"), 0o755)
        self.panes = []

    def pane(self, pane_id, name, state, entries=None, status_file="", cwd=None):
        session = f"s{pane_id[1:]}" if entries is not None else ""
        if entries is not None:
            path = os.path.join(
                self.home, ".claude", "projects", "p", f"{session}.jsonl"
            )
            with open(path, "w") as fh:
                for entry in entries:
                    fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        fields = [
            pane_id,
            f"✳ {name}",
            state,
            session,
            status_file,
            cwd or self.project,
        ]
        self.panes.append("\t".join(fields))

    def write(self, rel, text):
        path = os.path.join(self.project, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def run(self, *args):
        env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "HOME": self.home,
            "FAKE_PANES": "\n".join(self.panes) + "\n",
        }
        result = subprocess.run(
            ["python3", SCRIPT, *args], capture_output=True, text=True, env=env
        )
        assert result.returncode == 0, result.stderr
        assert SECRET not in result.stdout + result.stderr, result.stdout
        return result.stdout.splitlines()


def lines_for(lines, name):
    return [line for line in lines if line.startswith(name + " ")]


def check_api_error_idle():
    """마지막 assistant 항목이 API 오류인 idle worker 만 잡는다"""
    env = Env()
    env.write(".claude/plans/g-status.md", "g-worker-a g-worker-b g-worker-c\n")
    env.pane("%1", "g-orchestrator", "idle")
    env.pane(
        "%2", "g-worker-a", "idle", [assistant_text(f"API Error: {SECRET}", 30, True)]
    )
    env.pane("%3", "g-worker-b", "busy", [assistant_text("API Error: x", 30, True)])
    env.pane(
        "%4",
        "g-worker-c",
        "idle",
        [assistant_text("API Error: x", 30, True), assistant_text("이어서 끝냄", 29)],
    )
    lines = env.run()
    assert len(lines_for(lines, "g-worker-a")) == 1, lines
    assert "API 오류" in lines_for(lines, "g-worker-a")[0], lines
    assert "(%2)" in lines_for(lines, "g-worker-a")[0], lines
    assert not lines_for(lines, "g-worker-b"), lines
    assert not lines_for(lines, "g-worker-c"), lines


def check_missing_from_status_file():
    """상태 파일에 이름도 pane id 도 없는 worker 를 잡는다. %1 이 %13 에 맞지 않는다"""
    env = Env()
    env.write(
        ".claude/plans/g-status.md", "- g-worker-named — 진행\n- 이름 바뀜 (%13)\n"
    )
    env.pane("%100", "g-orchestrator", "idle")
    env.pane("%12", "g-worker-named", "idle", [])
    env.pane("%13", "g-worker-renamed", "idle", [])
    env.pane("%14", "g-worker-missing", "idle", [])
    env.pane("%1", "g-worker-short", "idle", [])
    lines = env.run()
    assert not lines_for(lines, "g-worker-named"), lines
    assert not lines_for(lines, "g-worker-renamed"), lines
    assert "상태 파일" in lines_for(lines, "g-worker-missing")[0], lines
    assert lines_for(lines, "g-worker-short"), lines


def check_status_file_sources():
    """상태 파일은 orchestrator pane 의 @claude_status_file → references/orchestrator.md → 기본값 순으로 찾는다"""
    # @claude_status_file
    env = Env()
    path = env.write("elsewhere/x.md", "g-worker-a\n")
    env.pane("%1", "g-orchestrator", "idle", status_file=path)
    env.pane("%2", "g-worker-a", "idle", [])
    assert not lines_for(env.run(), "g-worker-a")

    # references/orchestrator.md 의 <묶음> 자리 표시
    env = Env()
    env.write(
        ".claude/references/orchestrator.md",
        "- 위치: `.claude/plans/<묶음>-state.md`\n",
    )
    env.write(".claude/plans/g-state.md", "g-worker-a\n")
    env.write(".claude/plans/g-status.md", "")
    env.pane("%1", "g-orchestrator", "idle")
    env.pane("%2", "g-worker-a", "idle", [])
    assert not lines_for(env.run(), "g-worker-a")

    # 기본값
    env = Env()
    env.write(".claude/plans/g-status.md", "g-worker-a\n")
    env.pane("%1", "g-orchestrator", "idle")
    env.pane("%2", "g-worker-a", "idle", [])
    assert not lines_for(env.run(), "g-worker-a")


def check_no_status_file():
    """orchestrator pane·상태 파일이 없으면 누락 검사만 건너뛰고 다른 검사는 한다"""
    env = Env()
    env.pane("%2", "g-worker-a", "idle", [assistant_text("API Error: x", 30, True)])
    lines = env.run()
    assert [l for l in lines_for(lines, "g-worker-a") if "API 오류" in l], lines
    assert not [l for l in lines if "상태 파일" in l], lines


def check_decision_wait():
    """마지막 SendMessage 가 `결정 필요:` 이고 24시간 넘게 답이 없는 worker 를 잡는다"""
    env = Env()
    env.write(
        ".claude/plans/g-status.md",
        "g-worker-old g-worker-new g-worker-answered g-worker-done g-worker-busy\n",
    )
    env.pane("%1", "g-orchestrator", "idle")
    question = f"진척: 1/2 #9 주제 · 결정 대기\n결정 필요: {SECRET}?"
    env.pane(
        "%2",
        "g-worker-old",
        "idle",
        [send_message(question, 30), assistant_text("기다림", 30)],
    )
    env.pane("%3", "g-worker-new", "idle", [send_message(question, 2)])
    env.pane(
        "%4", "g-worker-answered", "idle", [send_message(question, 30), incoming(29)]
    )
    env.pane(
        "%5",
        "g-worker-done",
        "idle",
        [send_message(question, 40), send_message("#9 닫음 · 남은 일 없음", 30)],
    )
    env.pane("%6", "g-worker-busy", "busy", [send_message(question, 30)])
    lines = env.run()
    old = lines_for(lines, "g-worker-old")
    assert len(old) == 1 and "결정 필요" in old[0] and "30시간" in old[0], lines
    for name in ("g-worker-new", "g-worker-answered", "g-worker-done", "g-worker-busy"):
        assert not lines_for(lines, name), (name, lines)


def check_group_filter():
    """묶음 인자를 주면 그 묶음 worker 만 본다"""
    env = Env()
    env.pane("%2", "g-worker-a", "idle", [assistant_text("API Error: x", 30, True)])
    env.pane("%3", "h-worker-a", "idle", [assistant_text("API Error: x", 30, True)])
    lines = env.run("g")
    assert lines_for(lines, "g-worker-a"), lines
    assert not lines_for(lines, "h-worker-a"), lines


def check_ignores_non_worker():
    env = Env()
    env.pane("%1", "g-orchestrator", "idle", [assistant_text("API Error: x", 30, True)])
    env.panes.append("%9\thost.local\t\t\t\t/tmp")
    assert env.run() == []


def check_orchestrator_missing():
    """접두어 orchestrator pane 이 없는 worker 만 잡는다"""
    env = Env()
    env.pane("%1", "g-orchestrator", "idle")
    env.pane("%2", "g-worker-a", "idle", [])
    env.pane("%3", "old-worker-b", "idle", [])
    lines = env.run()
    assert "orchestrator 없음" in lines_for(lines, "old-worker-b")[0], lines
    assert not [l for l in lines_for(lines, "g-worker-a") if "orchestrator 없음" in l], lines
    assert not lines_for(env.run("g"), "old-worker-b")


def check_unnamed_pane():
    """claude pane 인데 이름 규칙 밖이면 잡고, 일반 pane·규칙 안 이름은 건너뛴다. 묶음 인자는 같은 경로만"""
    env = Env()
    env.pane("%1", "g-orchestrator", "idle")
    env.pane("%2", "g-worker-a", "idle", [])
    env.pane("%3", "Branched session (Branch 2)", "idle", [])
    env.pane("%4", "/compact (Branch)", "busy", [], cwd="/elsewhere")
    env.panes.append("%9\thost.local\t\t\t\t/tmp")
    lines = env.run()
    unnamed = [l for l in lines if "이름 없음" in l]
    assert len(unnamed) == 2, lines
    assert not [l for l in lines if l.startswith("host.local")], lines
    scoped = [l for l in env.run("g") if "이름 없음" in l]
    assert len(scoped) == 1 and "(%3)" in scoped[0], scoped


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("check_") and callable(fn):
            fn()
            print(f"ok {name}")
