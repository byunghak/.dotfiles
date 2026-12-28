#!/usr/bin/env python3
"""PreToolUse(Notion create-pages·update-page) hook: 긴 한국어 글은 올리기 전에 한 번 멈춰 번역투를 확인하게 한다.

확인할 질문을 거부 사유에 직접 적어, 점검 목록이 문맥에 없어도 확인할 수 있게 한다.
그 글을 고쳐서, 또는 그대로 다시 부르면 통과한다. 예외는 출력 없이 통과(fail-open).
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
# 주제가 같은 다른 글도 조각이 0.4 넘게 겹칠 수 있어 절반을 기준으로 한다. 많이 고쳐 이보다 낮으면 한 번 더 멈춘다
SAME_TEXT_RATIO = 0.5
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


def shingles(text: str) -> set[str]:
    """공백을 뺀 4글자 조각. 문장 몇 개를 고쳐도 대부분 그대로 남는다."""
    compact = re.sub(r"\s+", "", text)
    return {compact[start : start + 4] for start in range(len(compact) - 3)}


def is_revision(before: str, after: str) -> bool:
    """새로 올리는 글의 절반 이상이 물어본 글에 있던 것인지. 짧은 글에 새 글을 길게 붙이면 False."""
    after_parts = shingles(after)
    return len(shingles(before) & after_parts) >= SAME_TEXT_RATIO * len(after_parts)


def already_asked(session_id: str, text: str) -> bool:
    """이 세션에서 물어본 글을 고친 것이면 True. 아니면 기록을 남기고 False.

    나눠서 다시 올려도 통과하도록 기록은 통과할 때 지우지 않고 시간이 지나면 지운다.
    """
    session = hashlib.sha256(session_id.encode()).hexdigest()[:16]
    folder = os.path.join(tempfile.gettempdir(), "claude-notion-tells", session)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        try:
            if time.time() - os.path.getmtime(path) >= RETRY_SECONDS:
                os.remove(path)
                continue
            with open(path, encoding="utf-8") as handle:
                asked = handle.read()
        except FileNotFoundError:
            # 병렬 호출이 만료된 기록을 먼저 지웠다
            continue
        if is_revision(asked, text):
            return True
    name = hashlib.sha256(text.encode()).hexdigest()
    with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
        handle.write(text)
    return False


def main() -> None:
    try:
        data = json.load(sys.stdin)
        if not TOOL.search(str(data.get("tool_name") or "")):
            return
        tool_input = data.get("tool_input") or {}
        if tool_input.get("parent") == "memory":
            return
        text = new_text(tool_input)
        if len(HANGUL.findall(text)) < MIN_HANGUL:
            return
        if already_asked(str(data.get("session_id") or ""), text):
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
