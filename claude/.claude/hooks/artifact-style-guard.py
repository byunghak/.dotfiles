#!/usr/bin/env python3
"""PreToolUse(Artifact) hook: publish 할 .html 에 artifact-style meta 표시가 없으면 deny 한다.

type_url 로 만드는 Artifact·asset 업로드·read 등 다른 action·.html 아닌 파일은 대상이 아니다.
예외·파일 없음은 출력 없이 통과(fail-open).
"""

from __future__ import annotations

import json
import re
import sys

# name 과 content 순서가 어느 쪽이든 인정한다
MARK = re.compile(
    r"<meta\s[^>]*name\s*=\s*[\"']artifact-style[\"'][^>]*content\s*=\s*[\"'][^\"']*[\"']"
    r"|<meta\s[^>]*content\s*=\s*[\"'][^\"']*[\"'][^>]*name\s*=\s*[\"']artifact-style[\"']",
    re.I,
)
REASON = (
    "Artifact 는 ~/.claude/references/artifact-style/template.html 을 복사해 시작한다. "
    '다른 모양이 필요한 페이지면 <meta name="artifact-style" content="none"> 을 넣는다'
)


def main() -> None:
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") != "Artifact":
            return
        tool_input = data.get("tool_input") or {}
        if tool_input.get("action", "publish") != "publish":
            return
        if tool_input.get("asset") or tool_input.get("type_url"):
            return
        path = str(tool_input.get("file_path") or "")
        if not path.endswith(".html"):
            return
        with open(path, encoding="utf-8") as handle:
            html = handle.read()
        if MARK.search(html):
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
