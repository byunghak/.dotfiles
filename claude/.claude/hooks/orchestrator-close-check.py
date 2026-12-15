#!/usr/bin/env python3
"""Stop hook: orchestrator 가 끝난 worker 세션을 닫지 않고 턴을 끝내지 못하게 한다.

worker 의 표준 보고 `#N 닫음 · 남은 일 없음`(이슈 없이 끝나면 `#<N|주제> 정리 끝 · 남은 일 없음`)을 transcript 에서 직접 찾는다.
상태 파일에 orchestrator 가 손으로 적게 하면 그 기록 자체를 잊을 수 있어서다 (10-27: 닫기 규칙이 skill 에 있었지만 지켜지지 않음).
"""

import json
import os
import re
import subprocess
import sys

# 보고 줄은 메시지 어느 줄에 와도 되고, 이슈 없는 조사 worker 는 번호 대신 `#<주제>` 를 쓴다
WORKER_MESSAGE = re.compile(
    r'<cross-session-message[^>]*from-name="([^"]+-worker-[^"]+)"[^>]*>(.*?)</cross-session-message>',
    re.DOTALL,
)
# 보고 줄은 `#` 유무·번호 개수·줄 안 위치가 worker 마다 달라 끝맺음 구절만 본다 (12-09: 변형 약 18건을 놓침)
DONE_REPORT = re.compile(r"(?:닫음|정리 끝|조사 끝|보고 끝) · 남은 일 없음")
# 규칙을 인용한 `#N 닫음 · 남은 일 없음` 같은 inline code 는 보고가 아니다
INLINE_CODE = re.compile(r"`[^`\n]*`")


def main() -> None:
    hook_input = json.load(sys.stdin)
    # 같은 턴에 한 번만 막는다 — 닫기가 실패해도 무한 반복하지 않게
    if hook_input.get("stop_hook_active"):
        return
    pane = os.environ.get("TMUX_PANE")
    if not pane or not pane_title(pane).endswith("-orchestrator"):
        return
    open_workers = sorted(reported_done_workers(hook_input["transcript_path"]) & live_pane_titles())
    if not open_workers or already_blocked(pane, open_workers):
        return
    reason = (
        "작업이 끝났다고 보고한 worker 세션이 아직 열려 있다: "
        + ", ".join(open_workers)
        + ". orchestrator skill 대로 pane 이 idle 인 것을 확인하고 `tmux kill-pane -t <pane>` 으로 닫은 뒤 상태 파일에 적을 것. "
        "busy 면 이유를 사용자에게 말하고 턴을 끝내도 된다."
    )
    print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))


def already_blocked(pane: str, open_workers: list[str]) -> bool:
    # 같은 worker 집합을 이미 한 번 막았으면 다시 막지 않는다 — worker 가 더해지면 집합이 달라 다시 막는다
    recorded = read_blocked(pane)
    current = "|".join(open_workers)
    if recorded == current:
        return True
    write_blocked(pane, current)
    return False


def read_blocked(pane: str) -> str:
    return subprocess.run(
        ["tmux", "display", "-p", "-t", pane, "#{@claude_close_blocked}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def write_blocked(pane: str, value: str) -> None:
    subprocess.run(["tmux", "set", "-p", "-t", pane, "@claude_close_blocked", value], check=True)


def reported_done_workers(transcript_path: str) -> set[str]:
    names: set[str] = set()
    with open(transcript_path, encoding="utf-8") as transcript:
        for line in transcript:
            # unicode escape 된 줄이라 cross-session 표식으로 먼저 거른다
            if "cross-session-message" not in line:
                continue
            entry = json.loads(line)
            if entry.get("type") != "user":
                continue
            for name, body in WORKER_MESSAGE.findall(message_text(entry.get("message", {}))):
                # 닫음 보고 뒤 같은 이름이 다시 연락하면 같은 이름으로 새로 띄운 세션이다
                if DONE_REPORT.search(INLINE_CODE.sub("", body)):
                    names.add(name)
                else:
                    names.discard(name)
    return names


def message_text(message: dict) -> str:
    # content 는 문자열이거나 text 블록 목록이다
    content = message.get("content", "")
    if isinstance(content, str):
        return content
    return "\n".join(block.get("text", "") for block in content if isinstance(block, dict))


def live_pane_titles() -> set[str]:
    listing = subprocess.run(
        ["tmux", "list-panes", "-a", "-F", "#{pane_title}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return {strip_status_glyph(title) for title in listing.splitlines()}


def pane_title(pane: str) -> str:
    title = subprocess.run(
        ["tmux", "display", "-p", "-t", pane, "#{pane_title}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return strip_status_glyph(title.strip())


def strip_status_glyph(title: str) -> str:
    # Claude 가 pane 제목 앞에 붙이는 상태 기호(✳ 등) 제거
    return title.split(" ", 1)[-1] if " " in title else title


if __name__ == "__main__":
    main()
