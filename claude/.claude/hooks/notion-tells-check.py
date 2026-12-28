#!/usr/bin/env python3
"""PreToolUse(Notion create-pages·update-page) hook: 긴 한국어 글은 올리기 전에 한 번 멈춰 번역투를 확인하게 한다.

점검 목록을 읽고도 직역 비유가 그대로 올라간 일이 있어, 확인할 질문을 거부 사유에 직접 적는다.
같은 대상에 다시 부르면 통과한다. 예외는 출력 없이 통과(fail-open).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import time

TOOL = re.compile(r"notion-(?:create-pages|update-page)$")
HANGUL = re.compile(r"[가-힣]")
# 짧은 수정까지 멈추면 왕복이 늘어, 문단 몇 개 이상인 글만 본다
MIN_HANGUL = 400
RETRY_SECONDS = 30 * 60
REASON = (
    "올리기 전 번역투 확인(이 글에 한 번만 멈춘다). ~/.claude/references/ai-tells.md 의 '번역투'·'처음 읽는 사람' 절을 "
    "기준으로 제목·표 칸·그림 문구까지 한 문장씩 본다. "
    "① 업무 용어를 일상어 비유로 바꾼 말이 있나 (빌린 돈 → 할당한 예산, 놀면 → 쓰지 않으면) "
    "② 사물이 사람처럼 움직이나 ③ 한국어로 처음부터 썼다면 이렇게 말하나. "
    "걸린 문장을 고쳐 다시 부르고, 없으면 같은 내용으로 다시 부른다"
)


def new_text(tool_input: dict) -> str:
    """새로 들어가는 본문만 모은다. old_str 은 이미 올라간 글이라 뺀다."""
    parts = [tool_input.get("content"), tool_input.get("new_str")]
    parts += [page.get("content") for page in tool_input.get("pages") or []]
    parts += [edit.get("new_str") for edit in tool_input.get("content_updates") or []]
    return "\n".join(part for part in parts if isinstance(part, str))


def target_key(tool_input: dict) -> str:
    """고쳐서 다시 불러도 같은 값이 되도록 본문이 아니라 대상으로 만든다."""
    if tool_input.get("page_id"):
        return str(tool_input["page_id"])
    pages = tool_input.get("pages") or []
    return json.dumps([tool_input.get("parent"), len(pages)], sort_keys=True)


def already_asked(session_id: str, key: str) -> bool:
    """물어본 기록이 있으면 지우고 True. 없으면 기록을 남기고 False."""
    folder = os.path.join(tempfile.gettempdir(), "claude-notion-tells")
    os.makedirs(folder, exist_ok=True)
    name = hashlib.sha256(f"{session_id}\n{key}".encode()).hexdigest()
    path = os.path.join(folder, name)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < RETRY_SECONDS:
        os.remove(path)
        return True
    with open(path, "w", encoding="utf-8"):
        os.utime(path)
    return False


def main() -> None:
    try:
        data = json.load(sys.stdin)
        if not TOOL.search(str(data.get("tool_name") or "")):
            return
        tool_input = data.get("tool_input") or {}
        if tool_input.get("parent") == "memory":
            return
        if len(HANGUL.findall(new_text(tool_input))) < MIN_HANGUL:
            return
        if already_asked(str(data.get("session_id") or ""), target_key(tool_input)):
            return
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": REASON,
                    }
                },
                ensure_ascii=False,
            )
        )
    except Exception:
        return


if __name__ == "__main__":
    main()
