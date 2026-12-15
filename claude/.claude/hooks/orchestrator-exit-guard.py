#!/usr/bin/env python3
"""PreToolUse(Bash) hook: tmux 로 세션을 닫는 명령(`kill-pane`, send-keys 로 보내는 `/exit`)은 worker pane 에만 허용한다.

orchestrator·design·다른 묶음 세션을 실수로 닫지 않게 대상 pane 제목을 확인한다.
kill-pane 은 진행 중인 턴을 끊으므로 @claude_state 가 busy·waiting 이면 막는다.
worker 가 만든 worktree(@claude_worktrees, worker-worktree-record.py 가 적음)가 남아 있으면 막는다 — 지우지는 않는다.
"""

import json
import os
import re
import shlex
import subprocess
import sys

RUNNING_STATES = ("busy", "waiting")
SHELL_PREFIXES = (
    "",
    "do",
    "then",
    "else",
    "elif",
    "!",
    "time",
    "command",
    "exec",
    "sudo",
    "env",
    "xargs",
)


def main() -> None:
    command = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    if "kill-pane" not in command and not (
        "send-keys" in command and "/exit" in command
    ):
        return
    loops = literal_loop_values(command)
    # 같은 명령 안의 리터럴 대입(P=%123)도 펼친다 — 루프 변수와 이름이 겹치면 루프가 우선
    loop_names = set(re.findall(r"\bfor\s+([A-Za-z_]\w*)\s+in\b", command))
    for name, values in literal_assignments(command).items():
        if name not in loop_names:
            loops.setdefault(name, values)
    for action, raw_target in close_targets(command):
        for target in resolve_target(raw_target, loops):
            check_target(action, target)


def check_target(action: str, target: str) -> None:
    # 변수 target 은 hook 이 값을 모른다 — "not a worker" 로만 막으면 원인을 몰라 같은 명령을 다시 보내므로 따로 알린다
    if "$" in target:
        block(
            f"{action} target {target} is a shell variable — the hook cannot resolve it. "
            "Write each pane id literally (e.g. -t %123), or loop over literal ids only (for p in %1 %2)"
        )
    title, state = pane_info(target)
    if "-worker-" not in title:
        block(f"{action} target pane {target} is not a worker (title: {title!r})")
    if action == "kill-pane" and state in RUNNING_STATES:
        block(
            f"kill-pane target pane {target} is {state} — wait until it is idle (title: {title!r})"
        )
    leftover = leftover_worktrees(target)
    if leftover:
        block(
            f"{action} target pane {target} still has worktrees it created: {', '.join(leftover)} "
            f"(title: {title!r}). Have the worker remove them, or record kept paths in "
            f"@claude_worktrees_keep with a reason (session-worker skill)"
        )


def literal_loop_values(command: str) -> dict[str, list[str]]:
    """`for p in %1 %2; do` 의 변수 → pane id 목록. 목록이 모두 리터럴 pane id 일 때만 담는다."""
    loops: dict[str, list[str]] = {}
    for name, items in re.findall(
        r"\bfor\s+([A-Za-z_]\w*)\s+in\s+([^;\n]*?)\s*[;\n]\s*do\b", command
    ):
        values = [value.strip("'\"") for value in items.split()]
        # 루프 안에서 같은 변수에 다시 대입하면 값이 바뀔 수 있으니 펼치지 않는다
        reassigned = re.search(rf"(?<![\w$]){name}=", command)
        if values and not reassigned and all(re.fullmatch(r"%\d+", v) for v in values):
            loops.setdefault(name, []).extend(values)
    return loops


def literal_assignments(command: str) -> dict[str, list[str]]:
    """`P=%123`·`P="%123"` 처럼 pane id 를 리터럴로 한 번만 대입한 변수 → [pane id]. 여러 번 대입하면 값을 모르니 뺀다."""
    found = re.findall(r"(?<![\w$])([A-Za-z_]\w*)=([^\s;&|]*)", command)
    names = [name for name, _ in found]
    return {
        name: [value.strip("'\"")]
        for name, value in found
        if names.count(name) == 1 and re.fullmatch(r"%\d+|'%\d+'|\"%\d+\"", value)
    }


def resolve_target(target: str, loops: dict[str, list[str]]) -> list[str]:
    # 루프 변수($p·${p})면 목록의 pane 을 하나씩 검사한다 — 하나라도 걸리면 명령 전체를 막는다
    match = re.fullmatch(r"\$\{?([A-Za-z_]\w*)\}?", target)
    if match and match.group(1) in loops:
        return loops[match.group(1)]
    return [target]


def close_targets(command: str) -> list[tuple[str, str]]:
    targets = []
    for segment in re.split(r"&&|\|\||;|\n", command):
        tokens = split_tokens(segment)
        # 명령 자리가 tmux 인 조각만 본다 (글 본문에 나온 "tmux kill-pane" 은 건너뜀)
        if not runs_tmux(tokens):
            continue
        if "kill-pane" in tokens:
            action = "kill-pane"
        elif "send-keys" in tokens and "/exit" in segment:
            action = "/exit"
        else:
            continue
        if "-t" not in tokens:
            block(f"{action} without explicit -t target: {segment.strip()!r}")
        targets.append((action, tokens[tokens.index("-t") + 1]))
    return targets


def runs_tmux(tokens: list[str]) -> bool:
    # 앞의 변수 대입·셸 키워드(for 의 do 등)·괄호는 건너뛰고 첫 명령 이름을 본다
    command_words = [
        token
        for token in tokens
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", token)
        and token.lstrip("({") not in SHELL_PREFIXES
    ]
    return bool(command_words) and command_words[0].rsplit("/", 1)[-1] == "tmux"


def split_tokens(segment: str) -> list[str]:
    # heredoc 본문처럼 따옴표 짝이 안 맞는 조각은 shlex 가 못 푸니 공백으로 나눈다
    try:
        return shlex.split(segment)
    except ValueError:
        return segment.split()


def pane_info(target: str) -> tuple[str, str]:
    output = subprocess.run(
        ["tmux", "display", "-p", "-t", target, "#{pane_title}\t#{@claude_state}"],
        capture_output=True,
        text=True,
    ).stdout.rstrip("\n")
    title, _, state = output.partition("\t")
    title = title.split(" ", 1)[-1] if " " in title else title
    return title, state


def leftover_worktrees(target: str) -> list[str]:
    """worker-worktree-record 가 적은 경로 중 아직 있고 보존 목록에 없는 것."""
    output = subprocess.run(
        [
            "tmux",
            "display",
            "-p",
            "-t",
            target,
            "#{@claude_worktrees}\t#{@claude_worktrees_keep}",
        ],
        capture_output=True,
        text=True,
    ).stdout.rstrip("\n")
    recorded, _, kept = output.partition("\t")
    kept_paths = {os.path.realpath(path) for path in kept.split("|") if path}
    return [
        path
        for path in recorded.split("|")
        if path and os.path.isdir(path) and os.path.realpath(path) not in kept_paths
    ]


def block(reason: str) -> None:
    print(f"BLOCKED: orchestrator-exit-guard — {reason}", file=sys.stderr)
    sys.exit(2)


if __name__ == "__main__":
    main()
