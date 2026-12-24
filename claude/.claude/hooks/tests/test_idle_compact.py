"""idle-compact.py 가 clear·compact 를 시작하는 조건 시험. 실행: uv run --no-project --with pytest pytest <이 파일>"""

import importlib.util
import json
import time
from pathlib import Path

import pytest

_HOOK = Path(__file__).parent.parent / "idle-compact.py"
_ORCHESTRATOR = "a-orchestrator"
_WORKER = "a-worker-1-topic"
_WAIT = ["wait"]
_FLUSH = ["flush"]


class _Slept(Exception):
    """대기 프로세스가 다음 확인까지 잠든 시점에서 시험을 끝낸다."""


@pytest.mark.parametrize(
    ("title", "tokens", "idle_minutes", "overrides", "expected"),
    [
        (_ORCHESTRATOR, 250_000, 6, {}, _FLUSH),
        (_ORCHESTRATOR, 250_000, 4, {}, _WAIT),
        (_ORCHESTRATOR, 150_000, 6, {}, _WAIT),
        (_ORCHESTRATOR, 150_000, 56, {}, _FLUSH),
        (_ORCHESTRATOR, 250_000, 61, {}, []),
        (_ORCHESTRATOR, 250_000, 6, {"prompt_empty": False}, _WAIT),
        (_ORCHESTRATOR, 250_000, 6, {"state": "busy"}, _WAIT),
        (_ORCHESTRATOR, 250_000, 6, {"compacted": True}, _WAIT),
        (_WORKER, 250_000, 6, {}, _WAIT),
        (_WORKER, 250_000, 56, {}, ["/compact"]),
    ],
)
def test_start_condition(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    title: str,
    tokens: int,
    idle_minutes: int,
    overrides: dict[str, bool | str],
    expected: list[str],
) -> None:
    spec = importlib.util.spec_from_file_location("idle_compact", _HOOK)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    transcript = tmp_path / "session.jsonl"
    transcript.write_text(_transcript(tokens, bool(overrides.get("compacted"))))
    options = {
        "@claude_idle_since": str(int(time.time() - idle_minutes * 60)),
        "@claude_idle_transcript": str(transcript),
        "@claude_state": overrides.get("state", "idle"),
    }
    actions: list[str] = []

    def stop_at_sleep(_seconds: float) -> None:
        actions.append("wait")
        raise _Slept

    monkeypatch.setattr(hook, "_get_option", lambda _pane, name: options.get(name, ""))
    monkeypatch.setattr(hook, "_unset_option", lambda _pane, _name: None)
    monkeypatch.setattr(hook, "_pane_title", lambda _pane: title)
    monkeypatch.setattr(
        hook, "_prompt_empty", lambda _pane: overrides.get("prompt_empty", True)
    )
    monkeypatch.setattr(hook, "_send_line", lambda _pane, text: actions.append(text))
    monkeypatch.setattr(
        hook, "_flush_then_clear", lambda _pane: actions.append("flush")
    )
    monkeypatch.setattr(hook.time, "sleep", stop_at_sleep)

    try:
        hook._wait_and_compact("%0")
    except _Slept:
        pass

    assert actions == expected


def _transcript(tokens: int, compacted: bool) -> str:
    entries: list[dict[str, object]] = [
        {"message": {"usage": {"input_tokens": tokens}}}
    ]
    if compacted:
        entries.append({"type": "system", "subtype": "compact_boundary"})
    entries.append({"type": "user", "text": "본문에 나온 compact_boundary"})
    return "\n".join(json.dumps(entry) for entry in entries)
