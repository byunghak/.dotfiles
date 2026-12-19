#!/usr/bin/env python3
"""PreToolUse(Skill|Agent) hook: 리뷰 agent 가 이미 돈 세션에서 github-ship 을 플래그 없이 부르면 막는다.

플래그(--no-review·--review) 없이 부르면 Phase 4 가 리뷰를 한 번 더 돌린다.
예외가 나면 통과시킨다(fail-open) — ship 을 막아 세션이 멈추는 것보다 Phase 4 가 한 번 더 도는 쪽이 싸다.
"""

from __future__ import annotations

import json
import sys
from collections import Counter

TAIL_BYTES = 4 * 1024 * 1024
FLAGS = ("--no-review", "--review")


def main() -> None:
    try:
        data = json.load(sys.stdin)
        text = _ship_text(data.get("tool_name"), data.get("tool_input") or {})
        if text is None or any(flag in text for flag in FLAGS):
            return
        reviewers = _reviewers_since_last_ship(data.get("transcript_path"))
        if not reviewers:
            return
        summary = ", ".join(f"{name}×{count}" for name, count in reviewers.items())
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": (
                            f"이 세션에서 리뷰 agent({summary})가 이미 돌았다. "
                            "같은 PR 이면 args 에 --no-review, 아직 리뷰하지 않은 PR 이면 --review 를 넣어 다시 부른다"
                        ),
                    }
                },
                ensure_ascii=False,
            )
        )
    except Exception:
        return


def _ship_text(tool_name: str | None, tool_input: dict) -> str | None:
    """github-ship 호출이면 플래그를 찾을 텍스트를, 아니면 None 을 돌려준다."""
    if tool_name == "Skill" and tool_input.get("skill") == "github-ship":
        return str(tool_input.get("args") or "")
    if tool_name == "Agent" and tool_input.get("subagent_type") == "github-ship":
        return str(tool_input.get("prompt") or "")
    return None


def _is_review_agent(subagent_type: str) -> bool:
    if "plan" in subagent_type:
        return False
    return subagent_type.endswith(("-reviewer", "-reviewer-medium"))


def _reviewers_since_last_ship(transcript_path: str | None) -> Counter:
    """마지막 github-ship 호출 뒤의 리뷰 agent 호출을 이름별로 센다."""
    if not transcript_path:
        return Counter()
    with open(transcript_path, "rb") as handle:
        handle.seek(0, 2)
        size = handle.tell()
        handle.seek(max(0, size - TAIL_BYTES))
        raw = handle.read().decode("utf-8", errors="replace")
    reviewers: Counter = Counter()
    for line in raw.splitlines():
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except (ValueError, AttributeError):
            continue
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            tool_input = block.get("input") or {}
            if _ship_text(block.get("name"), tool_input) is not None:
                reviewers.clear()
            elif block.get("name") == "Agent":
                name = str(tool_input.get("subagent_type") or "")
                if _is_review_agent(name):
                    reviewers[name] += 1
    return reviewers


if __name__ == "__main__":
    main()
