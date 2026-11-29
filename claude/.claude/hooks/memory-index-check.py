#!/usr/bin/env python3
"""SessionStart hook: auto memory 색인(MEMORY.md)이 로드 한도에 다가가거나 파일과 어긋나면 경고한다.

MEMORY.md 는 25KB·200줄을 넘으면 끝부분이 로드되지 않는다. 그 전에 정리할 수 있게 additionalContext 로 알린다.
경고만 하고 파일은 고치지 않는다.
"""

import json
import re
import sys
from pathlib import Path

WARN_BYTES = 20_000
WARN_LINES = 160
INDEX_NAME = "MEMORY.md"
INDEX_LINK = re.compile(r"\]\(([^)\s]+\.md)\)")


def main() -> None:
    hook_input = json.load(sys.stdin)
    # transcript 가 놓인 프로젝트 폴더 아래 memory/ 가 이 세션의 auto memory 다
    memory_dir = Path(hook_input["transcript_path"]).parent / "memory"
    index_path = memory_dir / INDEX_NAME
    if not index_path.is_file():
        return
    warnings = index_warnings(memory_dir, index_path.read_text(encoding="utf-8"))
    if not warnings:
        return
    context = (
        f"auto memory 점검({index_path}): "
        + " / ".join(warnings)
        + ". 사용자에게 한 줄로 알리고, 정리(합치기·지우기·색인 고치기)는 사용자가 원할 때 한다."
    )
    json.dump(
        {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": context,
            }
        },
        sys.stdout,
        ensure_ascii=False,
    )


def index_warnings(memory_dir: Path, index_text: str) -> list[str]:
    warnings = []
    size_bytes = len(index_text.encode("utf-8"))
    line_count = index_text.count("\n") + (0 if index_text.endswith("\n") else 1)
    if size_bytes > WARN_BYTES or line_count > WARN_LINES:
        warnings.append(
            f"MEMORY.md {size_bytes:,}B·{line_count}줄 — 로드 한도 25KB·200줄에 가까움"
        )
    linked = set(INDEX_LINK.findall(index_text))
    memory_files = {p.name for p in memory_dir.glob("*.md") if p.name != INDEX_NAME}
    unindexed = sorted(memory_files - linked)
    if unindexed:
        warnings.append("색인에 없는 파일: " + ", ".join(unindexed))
    missing = sorted(name for name in linked if not (memory_dir / name).is_file())
    if missing:
        warnings.append("색인이 가리키는데 없는 파일: " + ", ".join(missing))
    return warnings


if __name__ == "__main__":
    main()
