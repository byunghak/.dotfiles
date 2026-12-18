#!/usr/bin/env python3
"""멈춘 worker pane 을 `<이름> (<pane>) — <사유>` 한 줄씩 낸다. 실행: stale-claude-workers.py [<묶음>]

orchestrator 가 상태 파일을 갱신할 때 부른다. 진척 줄만으로는 안 보이는 다섯 가지를 잡는다:
  - API 오류: transcript 마지막 assistant 항목이 API 오류인 idle worker (보고 없이 턴이 끊김)
  - 상태 파일 누락: 그 묶음 상태 파일에 이름도 pane id 도 없는 worker (idle-clear 뒤 orchestrator 가 모름)
  - 결정 대기: 마지막 SendMessage 가 `결정 필요:` 이고 24시간 넘게 답(cross-session-message)이 없는 worker
  - orchestrator 없음: 이름에 -worker- 가 있는데 접두어 <묶음>-orchestrator pane 이 없음 (권한 중계·닫기 hook 밖)
  - 이름 없음: claude pane 인데 이름에 -worker-·-orchestrator 가 없음 (<묶음> 인자가 있으면 그 orchestrator 와 같은 경로만)
화면 내용·메시지 본문은 내지 않는다. 상태 파일은 orchestrator pane 의 @claude_status_file →
프로젝트 .claude/references/orchestrator.md 에 적힌 경로 → .claude/plans/<묶음>-status.md 순으로 찾는다.
"""

import glob
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

DECISION_WAIT_HOURS = 24
# transcript 끝에서 이만큼만 읽는다 — idle worker 의 마지막 보고는 끝쪽에 있다
TAIL_BYTES = 20_000_000
PANE_FORMAT = "\t".join(
    [
        "#{pane_id}",
        "#{pane_title}",
        "#{@claude_state}",
        "#{@claude_session}",
        "#{@claude_status_file}",
        "#{pane_current_path}",
    ]
)
DECISION_LINE = re.compile(r"^\s*결정 필요\s*:", re.MULTILINE)
PLANS_PATH = re.compile(r"`([^`\s]*\.claude/plans/[^`\s]+\.md)`")


def list_panes():
    output = subprocess.run(
        ["tmux", "list-panes", "-a", "-F", PANE_FORMAT],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    panes = []
    for line in output.splitlines():
        fields = line.split("\t")
        if len(fields) < 6:
            continue
        pane_id, title, state, session, status_file, cwd = fields[:6]
        # 제목 앞의 상태 표시(✳ 등)를 떼고 세션 이름만 남긴다
        name = title.split(" ", 1)[-1]
        panes.append(
            {
                "id": pane_id,
                "name": name,
                "state": state,
                "session": session,
                "status_file": status_file,
                "cwd": cwd,
            }
        )
    return panes


def transcript_entries(session):
    if not session:
        return []
    paths = glob.glob(os.path.expanduser(f"~/.claude/projects/*/{session}.jsonl"))
    if not paths:
        return []
    with open(paths[0], "rb") as fh:
        fh.seek(max(0, os.path.getsize(paths[0]) - TAIL_BYTES))
        lines = fh.read().decode(errors="ignore").splitlines()
    entries = []
    for line in lines:
        if '"assistant"' not in line and "cross-session-message" not in line:
            continue
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue
    return entries


def parse_time(entry):
    try:
        return datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00"))
    except (KeyError, AttributeError, ValueError):
        return None


def local_time(moment):
    return moment.astimezone().strftime("%m-%d %H:%M") if moment else "시각 모름"


def api_error_reason(pane, entries):
    """마지막 assistant 항목이 API 오류로 끝난 idle worker"""
    if pane["state"] != "idle":
        return None
    assistants = [e for e in entries if e.get("type") == "assistant"]
    if not assistants or not assistants[-1].get("isApiErrorMessage"):
        return None
    return f"API 오류로 턴이 끝난 채 idle ({local_time(parse_time(assistants[-1]))}) — 보고 없음"


def decision_wait_reason(pane, entries, now):
    """마지막 SendMessage 가 `결정 필요:` 이고 그 뒤 받은 메시지가 없이 24시간 넘은 worker"""
    if pane["state"] == "busy":
        return None
    last_send = None
    answered = False
    for entry in entries:
        if entry.get("type") == "user":
            content = entry.get("message", {}).get("content")
            if last_send is not None and "<cross-session-message" in json.dumps(
                content, ensure_ascii=False
            ):
                answered = True
            continue
        for block in entry.get("message", {}).get("content") or []:
            if (
                isinstance(block, dict)
                and block.get("type") == "tool_use"
                and block.get("name") == "SendMessage"
            ):
                payload = block.get("input") or {}
                last_send = (
                    entry,
                    str(payload.get("message") or payload.get("content") or ""),
                )
                answered = False
    if last_send is None or answered or not DECISION_LINE.search(last_send[1]):
        return None
    sent_at = parse_time(last_send[0])
    if sent_at is None:
        return None
    hours = int((now - sent_at).total_seconds() // 3600)
    if hours < DECISION_WAIT_HOURS:
        return None
    return f"결정 필요 보낸 지 {hours}시간 ({local_time(sent_at)}) — 답 없음"


def project_root(cwd):
    result = subprocess.run(
        ["git", "-C", cwd, "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
    )
    return (
        result.stdout.strip()
        if result.returncode == 0 and result.stdout.strip()
        else cwd
    )


def status_file_for(group, orchestrator):
    if orchestrator is None:
        return None
    if orchestrator["status_file"] and os.path.isfile(orchestrator["status_file"]):
        return orchestrator["status_file"]
    root = project_root(orchestrator["cwd"])
    reference = os.path.join(root, ".claude", "references", "orchestrator.md")
    if os.path.isfile(reference):
        with open(reference, encoding="utf-8", errors="ignore") as fh:
            text = fh.read()
        for raw in PLANS_PATH.findall(text):
            candidate = raw.replace("<묶음>", group).replace("<group>", group)
            if group not in os.path.basename(candidate):
                continue
            path = os.path.join(root, candidate[candidate.index(".claude/") :])
            if os.path.isfile(path):
                return path
    default = os.path.join(root, ".claude", "plans", f"{group}-status.md")
    return default if os.path.isfile(default) else None


def missing_reason(pane, status_text):
    if status_text is None:
        return None
    if pane["name"] in status_text or re.search(
        re.escape(pane["id"]) + r"(?!\d)", status_text
    ):
        return None
    return "상태 파일에 이름·pane id 없음"


def unnamed_reason(pane, orchestrators, only_group):
    """claude pane 인데 이름이 worker·orchestrator 규칙 밖인 pane"""
    if not pane["state"] or "-worker-" in pane["name"] or "-orchestrator" in pane["name"]:
        return None
    if only_group:
        # 묶음 소속을 알 수 없으니 그 묶음 orchestrator 와 같은 경로일 때만 낸다
        orchestrator = orchestrators.get(only_group)
        if orchestrator is None or orchestrator["cwd"] != pane["cwd"]:
            return None
    return "이름 없음 — worker·orchestrator 이름 규칙 밖 (권한 중계·닫기 hook 밖)"


def main():
    only_group = sys.argv[1] if len(sys.argv) > 1 else None
    panes = list_panes()
    orchestrators = {
        p["name"][: -len("-orchestrator")]: p
        for p in panes
        if p["name"].endswith("-orchestrator")
    }
    status_texts = {}
    now = datetime.now(timezone.utc)
    for pane in panes:
        reason = unnamed_reason(pane, orchestrators, only_group)
        if reason:
            print(f"{pane['name']} ({pane['id']}) — {reason}")
        if "-worker-" not in pane["name"]:
            continue
        group = pane["name"].split("-worker-", 1)[0]
        if only_group and group != only_group:
            continue
        if group not in status_texts:
            path = status_file_for(group, orchestrators.get(group))
            if path is None:
                print(f"{group}: 상태 파일을 찾지 못해 누락 검사 생략", file=sys.stderr)
                status_texts[group] = None
            else:
                with open(path, encoding="utf-8", errors="ignore") as fh:
                    status_texts[group] = fh.read()
        entries = transcript_entries(pane["session"])
        reasons = [
            None
            if group in orchestrators
            else f"orchestrator 없음 — {group}-orchestrator pane 이 없어 권한 중계·닫기 hook 밖",
            api_error_reason(pane, entries),
            missing_reason(pane, status_texts[group]),
            decision_wait_reason(pane, entries, now),
        ]
        for reason in reasons:
            if reason:
                print(f"{pane['name']} ({pane['id']}) — {reason}")


if __name__ == "__main__":
    main()
