#!/usr/bin/env python3
"""PreToolUse(Artifact) hook: publish 할 .html 의 화면 글에 AI 티 구조 패턴이 있으면 경고만 한다.

deny 하지 않는다. 걸린 패턴 이름·줄 수만 additionalContext 로 알려 쓴 모델이 ai-tells.md 의 Artifact 절로 고치게 한다.
예외·파일 없음은 출력 없이 통과(fail-open).
"""

from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser

# worker- 는 worker-pool 같은 기술 이름 오탐이라 제외
WORK_TERMS = re.compile(
    r"(?<![\w-])worker(?![\w-])|[a-z]+-orchestrator|orchestrator 회신|(?<![\w-])subagent(?![\w-])"
    r"|상태 파일|독립 (?:검증|재조사)|재조사 생략|^check:|점검 범위:|핵심 주장 [0-9]+개|/work\b"
)
MARK_LIMIT = 10
SKIP_TAGS = {"script", "style"}


class _Screen(HTMLParser):
    """script·style 을 뺀 화면 글과 표 구조를 모은다."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []
        self.tables: list[list[list[str]]] = []
        self._skip = 0
        self._table = 0
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self._skip += 1
        elif tag == "table":
            self._table += 1
            self.tables.append([])
        elif tag == "tr" and self._table:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row and self.tables:
                self.tables[-1].append(self._row)
            self._row = None
        elif tag == "table":
            self._table = max(0, self._table - 1)

    def handle_data(self, data):
        if self._skip:
            return
        if self._cell is not None:
            self._cell.append(data)
        self.lines.extend(l.strip() for l in data.split("\n") if l.strip())


def _same_value_columns(tables: list[list[list[str]]]) -> int:
    """데이터 행 3개 이상인 표에서 모든 행이 같은 값인 열 수 (첫 행은 머리글로 본다)."""
    count = 0
    for rows in tables:
        body = rows[1:]
        if len(body) < 3:
            continue
        width = min(len(r) for r in body)
        for col in range(width):
            values = {r[col] for r in body}
            if len(values) == 1 and values != {""}:
                count += 1
    return count


def findings(html: str) -> list[str]:
    parser = _Screen()
    parser.feed(html)
    out = []
    work = sum(1 for line in parser.lines if WORK_TERMS.search(line))
    if work:
        out.append(f"작업 과정 용어 {work}줄")
    marks = sum(line.count("(확인 필요)") for line in parser.lines)
    if marks >= MARK_LIMIT:
        out.append(f"'(확인 필요)' 표지 {marks}회")
    same = _same_value_columns(parser.tables)
    if same:
        out.append(f"모든 행이 같은 값인 표 열 {same}개")
    return out


def main() -> None:
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") != "Artifact":
            return
        tool_input = data.get("tool_input") or {}
        if tool_input.get("action", "publish") != "publish":
            return
        path = str(tool_input.get("file_path") or "")
        if not path.endswith(".html") or tool_input.get("asset"):
            return
        with open(path, encoding="utf-8") as handle:
            found = findings(handle.read())
        if not found:
            return
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "additionalContext": (
                            "Artifact 화면 글에 AI 티 패턴이 있다: "
                            + " · ".join(found)
                            + ". ~/.claude/references/ai-tells.md 의 'Artifact 화면 글' 절을 읽고 고칠지 정한다 "
                            "(worker·hook 이 글의 주제면 유지)."
                        ),
                    }
                },
                ensure_ascii=False,
            )
        )
    except Exception:
        return


if __name__ == "__main__":
    main()
