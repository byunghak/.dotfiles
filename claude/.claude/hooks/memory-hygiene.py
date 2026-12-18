#!/usr/bin/env python3
"""PostToolUse hook (Write|Edit): auto memory 파일을 쓰면 색인·링크를 검사하고, 쌓였으면 정리를 요청한다.

- 매번: MEMORY.md 와 파일 불일치, 없는 메모를 가리키는 [[링크]] → 그 자리에서 고치라고 알린다
- 조건부: 메모 20개 이상, 또는 마지막 요청 뒤 7일 → 내용 정리 요청 (프로젝트마다 하루 1회)
판단(낡음·중복)은 내용을 읽어야 해서 Claude 에 맡기고, 파일은 고치지 않는다.
"""

import importlib.util
import json
import re
import sys
from datetime import date
from pathlib import Path

MEMORY_PATH = re.compile(r"/\.claude/projects/[^/]+/memory/[^/]+\.md$")
WIKI_LINK = re.compile(r"\[\[([^\]\s]+)\]\]")
INDEX_NAME = "MEMORY.md"
MARKER_NAME = ".last-hygiene"
CLEANUP_FILE_COUNT = 20
CLEANUP_INTERVAL_DAYS = 7
CLEANUP_RULES = (
    "정리 규칙: 같은 내용은 하나로 합친다 · 지금 상태와 반대인 메모는 지운다 · "
    "날짜가 지난 목표·진행 상태 메모는 지운다 · 여러 메모에 흩어진 같은 주제는 skill·references 로 옮긴다 · "
    "지우기 전에 scratchpad 로 백업하고, 지운 메모를 가리키는 [[링크]]·색인 줄도 고친다. "
    "하던 일을 끊지 말고 지금 턴이 끝날 때 묻지 않고 정리한 뒤(큰 정리는 subagent) 결과를 한 줄로 알린다."
)


def main() -> None:
    hook_input = json.load(sys.stdin)
    file_path = hook_input.get("tool_input", {}).get("file_path", "")
    if not MEMORY_PATH.search(file_path):
        return
    memory_dir = Path(file_path).parent
    index_path = memory_dir / INDEX_NAME
    if not index_path.is_file():
        return
    messages = mechanical_problems(memory_dir, index_path.read_text(encoding="utf-8"))
    cleanup_reason = due_cleanup_reason(memory_dir)
    if cleanup_reason:
        messages.append(f"메모 정리 필요({cleanup_reason}). {CLEANUP_RULES}")
    if not messages:
        return
    json.dump(
        {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": f"auto memory 점검({memory_dir}): "
                + " / ".join(messages),
            }
        },
        sys.stdout,
        ensure_ascii=False,
    )


def mechanical_problems(memory_dir: Path, index_text: str) -> list[str]:
    problems = load_index_check().index_warnings(memory_dir, index_text)
    names = {p.stem for p in memory_dir.glob("*.md") if p.name != INDEX_NAME}
    for memory_file in sorted(memory_dir.glob("*.md")):
        if memory_file.name == INDEX_NAME:
            continue
        dangling = sorted(
            set(WIKI_LINK.findall(memory_file.read_text(encoding="utf-8"))) - names
        )
        if dangling:
            problems.append(
                f"{memory_file.name} 의 없는 메모 링크: " + ", ".join(dangling)
            )
    return problems


def due_cleanup_reason(memory_dir: Path) -> str:
    # 마지막 요청 날짜를 표시 파일에 남겨 하루 1회로 제한한다
    marker = memory_dir / MARKER_NAME
    today = date.today()
    last_request = (
        date.fromisoformat(marker.read_text().strip()) if marker.is_file() else None
    )
    if last_request == today:
        return ""
    file_count = sum(1 for p in memory_dir.glob("*.md") if p.name != INDEX_NAME)
    if file_count >= CLEANUP_FILE_COUNT:
        reason = f"메모 {file_count}개 ≥ {CLEANUP_FILE_COUNT}"
    elif last_request is None:
        marker.write_text(today.isoformat())
        return ""
    elif (today - last_request).days >= CLEANUP_INTERVAL_DAYS:
        reason = (
            f"마지막 점검 {last_request.isoformat()} 뒤 {(today - last_request).days}일"
        )
    else:
        return ""
    marker.write_text(today.isoformat())
    return reason


def load_index_check():
    # 색인 검사는 SessionStart hook(memory-index-check.py)과 같은 규칙을 쓴다
    spec = importlib.util.spec_from_file_location(
        "memory_index_check", Path(__file__).with_name("memory-index-check.py")
    )
    module = importlib.util.module_from_spec(spec)  # pyright: ignore[reportArgumentType]
    spec.loader.exec_module(module)  # pyright: ignore[reportOptionalMemberAccess]
    return module


if __name__ == "__main__":
    main()
