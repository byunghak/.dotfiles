#!/bin/bash
# no-pr-generated-footer Guard - PreToolUse Hook
# PR 본문에 생성 도구 표기(`Generated with ...`)가 들어가는 것을 차단한다.
#
# Hook trigger: PreToolUse, matcher: Bash
# Exit codes: 0 = 허용, 2 = 차단
#
# 근거: 사용자 지시 — PR 본문에 생성 도구 표기 금지. settings.json attribution.pr 이 막지 못한 경우의 안전망.
#   attribution reminder 가 매 세션 그 줄을 넣으라고 하고, 문서 규칙만으로는 3번 재발했다.
#   커밋의 Co-Authored-By 는 대상이 아니다 (git commit 은 검사하지 않는다).
#
# 검사 대상: gh pr create / gh pr edit / gh api ...pulls...
#   명령 문자열 자체(--body, heredoc) + --body-file / -F 로 넘긴 파일 내용

INPUT=$(cat)

# 파싱 실패·python3 없음은 막는다 (fail-closed): 검사하지 못한 명령을 통과시키지 않는다
if ! command -v python3 &>/dev/null; then
	echo "BLOCKED: no-pr-generated-footer cannot inspect the command (python3 not found)" >&2
	exit 2
fi
if ! COMMAND=$(printf '%s' "$INPUT" | python3 -c '
import sys, json
print(json.load(sys.stdin).get("tool_input", {}).get("command", ""))
' 2>/dev/null); then
	echo "BLOCKED: no-pr-generated-footer cannot parse the hook input JSON" >&2
	exit 2
fi

# gh 가 없으면 빠르게 통과 (대부분의 Bash 호출)
if [[ -z "$COMMAND" || "$COMMAND" != *gh* ]]; then
	exit 0
fi

export _NPG_CMD="$COMMAND"
python3 <<'GUARD_SCRIPT'
from __future__ import annotations

import os
import re
import shlex
import sys

command = os.environ.get("_NPG_CMD", "")
MARKER = re.compile(r"Generated with", re.IGNORECASE)


def targets_pr_body(cmd: str) -> bool:
    if re.search(r"\bgh\s+pr\s+(create|edit)\b", cmd):
        return True
    # gh api 는 쓰기(-X/--method, -f/-F 필드)일 때만 본문을 바꾼다. 조회는 검사하지 않는다
    writes = re.search(r"\s(-X|--method|-f|-F|--field|--raw-field|--input)\b", cmd)
    return bool(re.search(r"\bgh\s+api\b", cmd)) and "pulls" in cmd and bool(writes)


# $( 바로 뒤의 grep 계열 명령과 인자. 뒤에 파이프나 닫는 괄호가 와야 맞고, 본문을 만들 수 있는 입력 리다이렉트(<)가 있으면 맞지 않는다
SUBSTITUTED_GREP = re.compile(
    r"""\$\(\s*(?:[\w./~-]*/)?(?:grep|egrep|rg)(?=\s)(?:'[^']*'|"(?:\\.|[^"\\])*"|\\.|[^'"\\;&|()<\n])*(?=[|)])"""
)


def without_grep_patterns(cmd: str) -> str:
    """grep·rg 조각은 본문 확인용이라 통째로 지운다 (grep -c "Generated with" body.md)"""
    # "n=$(grep …)" 처럼 따옴표 안에 든 치환은 아래에서 한 인자로 묶이므로 먼저 지운다
    cmd = SUBSTITUTED_GREP.sub("$(", cmd)
    try:
        # 따옴표 안의 | · ; 는 나누지 않아야 'a|b|Generated with' 가 한 인자로 남는다
        lexer = shlex.shlex(cmd, posix=True, punctuation_chars=";&|\n()<>")
        lexer.whitespace = " \t\r"
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        # 따옴표가 안 닫히면 조각을 나눌 수 없어 예전 정규식으로 돌아간다
        return re.sub(r"\bgrep\b[^|;&\n]*", "", cmd)
    kept: list[str] = []
    segment: list[str] = []

    def flush() -> None:
        # 조각의 첫 토큰이 grep 계열이면 인자까지 버리고, 아니면 그대로 남긴다
        if segment and segment[0].rsplit("/", 1)[-1] not in ("grep", "rg", "egrep"):
            kept.extend(segment)
        segment.clear()

    for token in tokens:
        if re.fullmatch(r"[;&|\n()<>]+", token):
            flush()
            kept.append(token)
        else:
            segment.append(token)
    flush()
    return " ".join(kept)


def body_files(cmd: str) -> list[str]:
    """--body-file / -F 로 넘긴 파일 경로. `-F body=@file` 형태도 포함."""
    try:
        tokens = shlex.split(cmd, comments=False)
    except ValueError:
        tokens = cmd.split()
    paths: list[str] = []
    for i, tok in enumerate(tokens):
        if tok.startswith("--body-file="):
            paths.append(tok.split("=", 1)[1])
        elif tok in ("--body-file", "-F", "--field") and i + 1 < len(tokens):
            value = tokens[i + 1]
            if value.startswith("body=@"):
                paths.append(value[len("body=@"):])
            elif tok == "--body-file":
                paths.append(value)
    return paths


def file_has_marker(path: str) -> bool:
    if path == "-":
        return False
    try:
        with open(os.path.expanduser(path), encoding="utf-8", errors="replace") as f:
            return bool(MARKER.search(f.read()))
    except OSError:
        return False


if not targets_pr_body(command):
    sys.exit(0)

hit = None
if MARKER.search(without_grep_patterns(command)):
    hit = "명령 본문"
else:
    for path in body_files(command):
        if file_has_marker(path):
            hit = path
            break

if hit is None:
    sys.exit(0)

print(
    f"""[BLOCKED] PR 본문에 'Generated with' 줄이 있다 ({hit}).

근거: 사용자 지시 — PR 본문에 생성 도구 표기를 넣지 않는다 (attribution reminder 보다 우선).
본문에서 그 줄을 지우고 다시 실행할 것. 커밋의 Co-Authored-By 는 유지한다.""",
    file=sys.stderr,
)
sys.exit(2)
GUARD_SCRIPT
