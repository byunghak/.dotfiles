#!/usr/bin/env python3
"""Stop hook: 1시간 캐시가 만료되기 전에 idle 세션을 /compact 한다.

캐시가 만료된 뒤 깨어나면 컨텍스트 전체를 cache write(read 의 40배 단가)로 다시 쓴다.
만료 전에 요약해 두면 깨어날 때 요약만 다시 쓴다 (10-22~30: 1시간+ 쉬고 재개한 호출 394회, cache write $436).

orchestrator pane(제목이 *-orchestrator)은 compact 대신 상태 파일 갱신을 요청하고, 갱신이 확인되면 /clear 한 뒤
상태 파일과 직전 transcript 로 이어가게 한다. compact 요약은 상태 파일보다 커서(orchestrator 실측: compact 직후 104K, 새 시작 48K) 다시 빨리 찬다.
갱신이 확인되지 않으면 compact 한다.
지난 clear 뒤 새 메시지가 없으면 정리할 것이 없으므로 건너뛴다. 건너뛰지 않으면 쉬는 내내 50분마다 clear 와 재개를 되풀이한다.
orchestrator 는 컨텍스트가 크면 5분만 idle 이어도 같은 절차로 clear 한다. 턴마다 전체를 다시 읽는 비용을 줄인다.

Stop 마다 pane 의 마지막 활동 시각만 갱신하고, 대기 프로세스는 pane 당 하나만 둔다.
출력이 없으므로 대화 컨텍스트에 아무것도 넣지 않는다.
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# Claude Code 자체 idle compact(20만 token 이상이면 약 54분)가 상태 파일 기록 전에 대화를 요약하지 않게 그보다 먼저 돈다
_IDLE_SECONDS = int(os.environ.get("IDLE_COMPACT_SECONDS", "3000"))
_CACHE_TTL_SECONDS = int(os.environ.get("IDLE_COMPACT_TTL_SECONDS", "3600"))
# orchestrator 컨텍스트가 이보다 크면 _LARGE_IDLE_SECONDS 만 기다린다. 5분은 사용자가 답을 읽고 이어 물을 시간이다
_LARGE_CONTEXT_TOKENS = int(os.environ.get("IDLE_CLEAR_LARGE_TOKENS", "400000"))
_LARGE_IDLE_SECONDS = int(os.environ.get("IDLE_CLEAR_LARGE_SECONDS", "300"))
# Mac 잠자기 동안 sleep 도 멈추므로 짧게 끊어 벽시계로 다시 잰다
_POLL_SECONDS = 60
# 이보다 작으면 다시 쓰는 비용보다 compact 비용이 커서 하지 않는다. compact 직후 반복도 이것으로 막는다
_MIN_CONTEXT_TOKENS = int(os.environ.get("IDLE_COMPACT_MIN_TOKENS", "60000"))
_TAIL_BYTES = 2_000_000
_SINCE = "@claude_idle_since"
_WAITER = "@claude_idle_waiter"
_TRANSCRIPT = "@claude_idle_transcript"
# orchestrator 가 flush 턴에서 자기 상태 파일 절대 경로를 적는 pane 옵션
_STATUS_FILE = "@claude_status_file"
# flush 턴이 이 안에 끝나지 않으면(사용자가 끼어듦 등) clear·compact 모두 하지 않는다
_FLUSH_TIMEOUT_SECONDS = 600
_FLUSH_MARK = "[idle-clear]"
_RESUME_MARK = "를 먼저 읽고 이어서 orchestrator 를 맡는다"
# 새 메시지가 아닌 user 기록. 예약 실행 지시처럼 모르는 모양은 메시지로 봐서 기록을 빠뜨리지 않는다
_NOT_MESSAGE = (
    _FLUSH_MARK,
    "Base directory for this skill",
    "<command-name>/clear<",
    "<local-command-",
    "<system-reminder>",
    "Stop hook feedback",
)
_CLEAR_SCRIPT = Path.home() / ".dotfiles/tmux/clear-claude-pane.sh"
# tmux 는 흐림 끝과 다음 꾸밈을 ESC[0;1m 처럼 합쳐 낸다. 끝을 놓치면 뒤에 쓴 글까지 지운다
_DIM_TEXT = re.compile(r"\x1b\[2m.*?(?:\x1b\[(?:0|22)(?:;[0-9;]*)?m|$)")
_ANSI_COLOR = re.compile(r"\x1b\[[0-9;]*m")


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--wait":
        _wait_and_compact(sys.argv[2])
        return
    pane = os.environ.get("TMUX_PANE")
    if not pane:
        return
    hook_input = json.load(sys.stdin)
    _set_option(pane, _SINCE, str(int(time.time())))
    _set_option(pane, _TRANSCRIPT, hook_input["transcript_path"])
    if _waiter_alive(pane):
        return
    waiter = subprocess.Popen(
        [sys.executable, __file__, "--wait", pane],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _set_option(pane, _WAITER, str(waiter.pid))


def _wait_and_compact(pane: str) -> None:
    while True:
        since = _get_option(pane, _SINCE)
        if not since:
            return
        idle = time.time() - int(since)
        if idle < _IDLE_SECONDS and not _large_orchestrator_due(pane, idle):
            time.sleep(min(_POLL_SECONDS, _IDLE_SECONDS - idle))
            continue
        # 잠자기에서 깨어 이미 TTL 이 지났으면 compact 가 전체를 다시 쓰고도 얻는 게 없다
        if idle < _CACHE_TTL_SECONDS and _ready_to_compact(pane):
            if not _is_orchestrator(pane):
                _send_line(pane, "/compact")
            elif _active_since_clear(_get_option(pane, _TRANSCRIPT)):
                _flush_then_clear(pane)
        # 판정하는 동안 새 Stop 이 왔으면 그 idle 구간을 이어서 기다린다
        if _get_option(pane, _SINCE) == since:
            _unset_option(pane, _WAITER)
            return


def _large_orchestrator_due(pane: str, idle: float) -> bool:
    return (
        idle >= _LARGE_IDLE_SECONDS
        and _is_orchestrator(pane)
        and _last_context_tokens(_get_option(pane, _TRANSCRIPT)) > _LARGE_CONTEXT_TOKENS
        and _ready_to_compact(pane)
    )


def _is_orchestrator(pane: str) -> bool:
    return _pane_title(pane).endswith("-orchestrator")


def _ready_to_compact(pane: str) -> bool:
    if _get_option(pane, "@claude_state") != "idle":
        return False
    if _get_option(pane, "@claude_agents_running") not in ("", "0"):
        return False
    if not _prompt_empty(pane):
        return False
    return _last_context_tokens(_get_option(pane, _TRANSCRIPT)) > _MIN_CONTEXT_TOKENS


def _prompt_empty(pane: str) -> bool:
    # 흐린 글씨(자동 제안)는 사용자가 쓴 글이 아니라서, 색 정보까지 읽어(-e) 지운 뒤 '❯' 만 남는지 본다
    screen = subprocess.run(
        ["tmux", "capture-pane", "-p", "-e", "-t", pane], capture_output=True, text=True
    ).stdout
    typed_lines = [
        _ANSI_COLOR.sub("", _DIM_TEXT.sub("", line)) for line in screen.splitlines()
    ]
    prompt_lines = [line for line in typed_lines if line.startswith("❯")]
    # 입력창의 '❯' 뒤에는 NBSP 가 붙는다. strip 은 NBSP 도 지운다
    return bool(prompt_lines) and prompt_lines[-1].strip() == "❯"


def _last_context_tokens(transcript: str) -> int:
    path = Path(transcript)
    if not transcript or not path.is_file():
        return 0
    with path.open("rb") as transcript_file:
        transcript_file.seek(max(0, path.stat().st_size - _TAIL_BYTES))
        tail = transcript_file.read().decode(errors="ignore").splitlines()
    for line in reversed(tail):
        # compact 뒤 응답이 없으면 그 앞의 usage 는 지금 크기가 아니다
        if _is_compact_boundary(line):
            return 0
        if '"usage"' not in line:
            continue
        try:
            usage = json.loads(line)["message"]["usage"]
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
        return (
            usage.get("input_tokens", 0)
            + usage.get("cache_creation_input_tokens", 0)
            + usage.get("cache_read_input_tokens", 0)
        )
    return 0


def _is_compact_boundary(line: str) -> bool:
    if "compact_boundary" not in line:
        return False
    try:
        return json.loads(line).get("subtype") == "compact_boundary"
    except json.JSONDecodeError:
        return False


def _active_since_clear(transcript: str) -> bool:
    """idle-clear 로 이어받은 뒤 새 메시지·명령·선택 창이 있었는지 본다. 이어받은 대화가 아니면 True."""
    resumed = False
    with Path(transcript).open(errors="ignore") as transcript_file:
        for line in transcript_file:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if entry.get("isSidechain"):
                continue
            if not resumed:
                resumed = entry.get("type") == "user" and _RESUME_MARK in _text(entry)
                if not resumed and _is_activity(entry):
                    return True
            elif _is_activity(entry):
                return True
    return not resumed


def _is_activity(entry: dict) -> bool:
    if entry.get("type") == "assistant":
        # 선택 창 답은 메시지가 아니라 도구 결과로 남는다
        return any(
            isinstance(block, dict) and block.get("name") == "AskUserQuestion"
            for block in entry["message"]["content"]
        )
    # 작업 도중 들어온 메시지는 user 가 아니라 queued_command attachment 로 남는다
    queued = entry.get("attachment", {}).get("type") == "queued_command"
    if entry.get("type") != "user" and not queued:
        return False
    # 도구 결과는 text 가 없어 빈 글이 된다
    text = _text(entry).strip()
    return bool(text) and not text.startswith(_NOT_MESSAGE)


def _text(entry: dict) -> str:
    content = (
        entry.get("message", {}).get("content")
        or entry.get("attachment", {}).get("prompt")
        or ""
    )
    if isinstance(content, str):
        return content
    return " ".join(
        block.get("text", "") for block in content if isinstance(block, dict)
    )


def _flush_then_clear(pane: str) -> None:
    flush_sent_at = time.time()
    since_before_flush = _get_option(pane, _SINCE)
    _send_line(pane, _flush_prompt(pane))
    flush_end_since = _wait_turn_end(pane, since_before_flush)
    if flush_end_since is None:
        return
    status_file = _get_option(pane, _STATUS_FILE)
    if not _modified_after(status_file, flush_sent_at):
        _send_line(pane, "/compact")
        return
    # flush 턴 뒤 다른 턴(worker 메시지 처리)이 돌았으면 그 내용은 상태 파일에 없다. 다음 idle 에 다시 flush 한다
    if _get_option(pane, _SINCE) != flush_end_since:
        return
    subprocess.run(
        [str(_CLEAR_SCRIPT), pane, _resume_prompt(pane, status_file)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _flush_prompt(pane: str) -> str:
    # send-keys 로 한 줄에 넣으므로 줄바꿈 없이 쓴다 (줄바꿈은 제출로 처리된다)
    return (
        f"{_FLUSH_MARK} 이 세션을 /clear 한다. 상태 파일을 지금 상태로 갱신하고"
        "(진행 중 질문·사용자와 논의 중인 내용과 사용자 답 원문·기다리는 worker·다음 확인할 것, 바뀐 것이 없으면 touch), "
        "끝난 항목은 같은 폴더의 <group>-status-archive.md 끝에 옮겨 상태 파일을 150줄 안으로 줄이고, "
        f"`tmux set -p -t {pane} {_STATUS_FILE} <상태 파일 절대 경로>` 를 실행한 뒤 다른 일 없이 턴을 끝낼 것."
    )


def _resume_prompt(pane: str, status_file: str) -> str:
    status_written_at = time.strftime(
        "%H:%M:%S", time.localtime(Path(status_file).stat().st_mtime)
    )
    return (
        f"{status_file} {_RESUME_MARK}. "
        f"직전 대화 transcript: {_get_option(pane, _TRANSCRIPT)} — "
        f"상태 파일 갱신({status_written_at}) 뒤 도착한 cross-session-message 가 그 transcript 에 있으면 그것부터 처리한다."
    )


def _wait_turn_end(pane: str, since_before: str) -> str | None:
    # Stop hook 이 _SINCE 를 새로 적고 pane 이 idle 이 되면 턴이 끝난 것이다
    deadline = time.time() + _FLUSH_TIMEOUT_SECONDS
    while time.time() < deadline:
        time.sleep(2)
        since = _get_option(pane, _SINCE)
        if since != since_before and _get_option(pane, "@claude_state") == "idle":
            return since
    return None


def _modified_after(path: str, timestamp: float) -> bool:
    status_path = Path(path)
    return (
        bool(path)
        and status_path.is_file()
        and status_path.stat().st_mtime >= timestamp
    )


def _send_line(pane: str, text: str) -> None:
    subprocess.run(["tmux", "send-keys", "-t", pane, "-l", text], check=True)
    time.sleep(1)
    subprocess.run(["tmux", "send-keys", "-t", pane, "Enter"], check=True)


def _waiter_alive(pane: str) -> bool:
    pid = _get_option(pane, _WAITER)
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)  # signal 0: 보내지 않고 살아 있는지만 확인
    except (ProcessLookupError, PermissionError, ValueError):
        return False
    return True


def _pane_title(pane: str) -> str:
    title = subprocess.run(
        ["tmux", "display", "-p", "-t", pane, "#{pane_title}"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    # Claude 가 pane 제목 앞에 붙이는 상태 기호(✳ 등) 제거
    return title.split(" ", 1)[-1] if " " in title else title


def _get_option(pane: str, name: str) -> str:
    return subprocess.run(
        ["tmux", "show-options", "-p", "-v", "-t", pane, name],
        capture_output=True,
        text=True,
    ).stdout.strip()


def _set_option(pane: str, name: str, value: str) -> None:
    subprocess.run(
        ["tmux", "set-option", "-p", "-t", pane, name, value], capture_output=True
    )


def _unset_option(pane: str, name: str) -> None:
    subprocess.run(
        ["tmux", "set-option", "-p", "-u", "-t", pane, name], capture_output=True
    )


if __name__ == "__main__":
    main()
