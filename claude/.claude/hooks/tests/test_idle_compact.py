"""idle-compact.py 가 clear·compact 를 시작하는 조건 시험. 실행: uv run --no-project --with pytest pytest <이 파일>"""

import importlib.util
import json
import subprocess
import time
from pathlib import Path
from types import ModuleType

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
        (_ORCHESTRATOR, 450_000, 6, {}, _FLUSH),
        (_ORCHESTRATOR, 450_000, 4, {}, _WAIT),
        (_ORCHESTRATOR, 350_000, 6, {}, _WAIT),
        (_ORCHESTRATOR, 350_000, 56, {}, _FLUSH),
        (_ORCHESTRATOR, 450_000, 61, {}, []),
        (_ORCHESTRATOR, 450_000, 6, {"prompt_empty": False}, _WAIT),
        (_ORCHESTRATOR, 450_000, 6, {"state": "busy"}, _WAIT),
        (_ORCHESTRATOR, 450_000, 6, {"compacted": True}, _WAIT),
        (_WORKER, 450_000, 6, {}, _WAIT),
        (_WORKER, 450_000, 56, {}, ["/compact"]),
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


_RESUME = {
    "type": "user",
    "origin": {"kind": "human"},
    "message": {
        "content": "/a/status.md 를 먼저 읽고 이어서 orchestrator 를 맡는다. 직전 대화"
    },
}
_CLEAR = {
    "type": "user",
    "message": {"content": "<command-name>/clear</command-name>"},
}


@pytest.mark.parametrize(
    ("entries", "expected"),
    [
        ([], False),
        (
            [
                {
                    "type": "user",
                    "isMeta": True,
                    "message": {"content": "Base directory for this skill: /a"},
                }
            ],
            False,
        ),
        ([{"type": "user", "message": {"content": [{"type": "tool_result"}]}}], False),
        (
            [
                {
                    "type": "user",
                    "origin": {"kind": "human"},
                    "message": {"content": "[idle-clear] 정리"},
                }
            ],
            False,
        ),
        (
            [
                {
                    "type": "user",
                    "origin": {"kind": "human"},
                    "message": {"content": "네"},
                }
            ],
            True,
        ),
        (
            [
                {
                    "type": "user",
                    "isMeta": True,
                    "origin": {"kind": "peer"},
                    "message": {"content": "보고"},
                }
            ],
            True,
        ),
        (
            [
                {
                    "type": "attachment",
                    "attachment": {
                        "type": "queued_command",
                        "origin": {"kind": "human"},
                        "prompt": "추가",
                    },
                }
            ],
            True,
        ),
        (
            [
                {
                    "type": "assistant",
                    "message": {
                        "content": [{"type": "tool_use", "name": "AskUserQuestion"}]
                    },
                }
            ],
            True,
        ),
        (
            [
                {
                    "type": "user",
                    "message": {"content": "<command-name>/work</command-name>"},
                }
            ],
            True,
        ),
        (
            [
                {
                    "type": "user",
                    "isMeta": True,
                    "message": {"content": "[예약 확인] 보고"},
                }
            ],
            True,
        ),
    ],
)
def test_active_since_clear(
    tmp_path: Path, entries: list[dict[str, object]], expected: bool
) -> None:
    hook = _load_hook()
    resumed = tmp_path / "resumed.jsonl"
    resumed.write_text(
        "\n".join(json.dumps(entry) for entry in [_CLEAR, _RESUME, *entries])
    )

    assert hook._active_since_clear(str(resumed)) is expected


def test_active_when_not_resumed_by_idle_clear(tmp_path: Path) -> None:
    transcript = tmp_path / "session.jsonl"
    transcript.write_text(json.dumps(_CLEAR))

    assert _load_hook()._active_since_clear(str(transcript)) is True


def test_unchanged_orchestrator_is_left_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hook = _load_hook()
    transcript = tmp_path / "session.jsonl"
    usage = {
        "type": "assistant",
        "message": {"content": [], "usage": {"input_tokens": 95_000}},
    }
    transcript.write_text("\n".join(json.dumps(e) for e in [_CLEAR, _RESUME, usage]))
    options = {
        "@claude_idle_since": str(int(time.time() - 51 * 60)),
        "@claude_idle_transcript": str(transcript),
        "@claude_state": "idle",
    }
    actions: list[str] = []
    monkeypatch.setattr(hook, "_get_option", lambda _pane, name: options.get(name, ""))
    monkeypatch.setattr(hook, "_unset_option", lambda _pane, name: actions.append(name))
    monkeypatch.setattr(hook, "_pane_title", lambda _pane: _ORCHESTRATOR)
    monkeypatch.setattr(hook, "_prompt_empty", lambda _pane: True)
    monkeypatch.setattr(hook, "_send_line", lambda _pane, text: actions.append(text))

    hook._wait_and_compact("%0")

    assert actions == ["@claude_idle_waiter"]


@pytest.mark.parametrize(
    ("prompt_line", "expected"),
    [
        ("❯\u00a0", True),
        ("\x1b[39m❯\u00a0\x1b[2m이어서 진행해줘\x1b[0m", True),
        ("❯\u00a0\x1b[2m색을 닫지 않은 자동 제안", True),
        ("❯\u00a0사용자가 쓰던 글", False),
        ("\x1b[39m❯\u00a0쓰던 글\x1b[2m 자동 완성\x1b[22m", False),
        ("❯\u00a0\x1b[2m자동 제안\x1b[0;1m굵게 쓴 글", False),
        ("❯\u00a0쓰던 글\n  ❯ \x1b[2m들여쓴 줄\x1b[0m", False),
    ],
)
def test_prompt_empty_ignores_dim_suggestion(
    monkeypatch: pytest.MonkeyPatch, prompt_line: str, expected: bool
) -> None:
    spec = importlib.util.spec_from_file_location("idle_compact", _HOOK)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    screen = f"❯ 앞서 보낸 글\n답변\n{prompt_line}\n상태줄"
    monkeypatch.setattr(
        hook.subprocess,
        "run",
        lambda *_args, **_kwargs: subprocess.CompletedProcess([], 0, stdout=screen),
    )

    assert hook._prompt_empty("%0") is expected


def _load_hook() -> ModuleType:
    spec = importlib.util.spec_from_file_location("idle_compact", _HOOK)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    return hook


def _transcript(tokens: int, compacted: bool) -> str:
    entries: list[dict[str, object]] = [
        {"message": {"usage": {"input_tokens": tokens}}}
    ]
    if compacted:
        entries.append({"type": "system", "subtype": "compact_boundary"})
    entries.append({"type": "user", "text": "본문에 나온 compact_boundary"})
    return "\n".join(json.dumps(entry) for entry in entries)
