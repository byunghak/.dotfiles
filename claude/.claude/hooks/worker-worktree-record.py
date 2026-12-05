#!/usr/bin/env python3
"""PostToolUse(Bash) hook: worker 가 `git worktree add` 로 만든 경로를 자기 pane 옵션 `@claude_worktrees` 에 적는다.

`orchestrator-exit-guard.py` 가 kill-pane 전에 이 목록 중 아직 남은 worktree 를 찾아 닫기를 거부한다.
경로는 `|` 로 잇고, 명령이 실패해 디렉터리가 없으면 적지 않는다.
새 worktree 에 원 저장소의 `.claude/settings.local.json` (git 무시 파일 — plugin·permissions·hooks) 이 없으면 복사한다.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys

WORKTREES_OPTION = "@claude_worktrees"
PATH_SEPARATOR = "|"
LOCAL_SETTINGS = os.path.join(".claude", "settings.local.json")
# 값을 하나 더 받는 `git worktree add` 옵션 (경로 위치 인자를 찾을 때 건너뛴다)
OPTIONS_WITH_VALUE = {"-b", "-B", "--orphan", "--reason"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree"}
# git 앞에 붙어도 git 을 그대로 실행하는 단어 — rtk hook 은 `git …` 을 `rtk git …` 으로 다시 쓴다
GIT_WRAPPERS = {"rtk", "command"}
ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)")
VARIABLE_REFERENCE = re.compile(
    r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))"
)


def main() -> None:
    pane = os.environ.get("TMUX_PANE")
    if not pane:
        return
    event = json.load(sys.stdin)
    command = event.get("tool_input", {}).get("command", "")
    if "worktree" not in command or "add" not in command:
        return
    if "-worker-" not in pane_title(pane):
        return
    cwd = event.get("cwd") or os.getcwd()
    added = [path for path in added_worktree_paths(command, cwd) if os.path.isdir(path)]
    if not added:
        return
    for path in added:
        copy_local_settings(path)
    recorded = read_paths(pane)
    merged = recorded + [path for path in added if path not in recorded]
    subprocess.run(
        [
            "tmux",
            "set",
            "-p",
            "-t",
            pane,
            WORKTREES_OPTION,
            PATH_SEPARATOR.join(merged),
        ],
        check=True,
    )


def added_worktree_paths(command: str, cwd: str) -> list[str]:
    """명령 안의 `git [-C dir] worktree add [옵션] <경로>` 마다 절대 경로를 돌려준다."""
    paths = []
    variables: dict[str, str] = {}
    for segment in re.split(r"&&|\|\||;|\n", command):
        tokens = [expand_variables(token, variables) for token in split_tokens(segment)]
        # 대입만 있는 조각(`S=/path`)은 뒤 조각의 `$S` 를 펼치는 데 쓴다
        if tokens and all(ASSIGNMENT.fullmatch(token) for token in tokens):
            for token in tokens:
                name, value = token.split("=", 1)
                variables[name] = value
            continue
        # 같은 명령 안의 `cd <dir>` 는 뒤 조각의 상대 경로 기준을 바꾼다
        if len(tokens) >= 2 and tokens[0] == "cd":
            cwd = os.path.join(cwd, os.path.expanduser(tokens[1]))
            continue
        path = worktree_add_path(tokens, cwd)
        if path:
            paths.append(path)
    return paths


def worktree_add_path(tokens: list[str], cwd: str) -> str | None:
    # 명령 자리(앞 변수 대입 뒤 첫 단어)가 git 인 조각만 본다 — echo 본문 속 글은 건너뜀
    git_index = 0
    while git_index < len(tokens) and re.fullmatch(
        r"[A-Za-z_][A-Za-z0-9_]*=.*", tokens[git_index]
    ):
        git_index += 1
    while git_index < len(tokens) and tokens[git_index] in GIT_WRAPPERS:
        git_index += 1
    if git_index >= len(tokens) or tokens[git_index].rsplit("/", 1)[-1] != "git":
        return None
    base_dir = cwd
    index = git_index + 1
    # git 전역 옵션(-C 등)을 읽으며 worktree 하위 명령까지 간다
    while index < len(tokens) and tokens[index].startswith("-"):
        if tokens[index] == "-C" and index + 1 < len(tokens):
            base_dir = os.path.join(cwd, os.path.expanduser(tokens[index + 1]))
        index += 2 if tokens[index] in GIT_OPTIONS_WITH_VALUE else 1
    if tokens[index : index + 2] != ["worktree", "add"]:
        return None
    index += 2
    while index < len(tokens):
        token = tokens[index]
        if token == "--":
            index += 1
            break
        if not token.startswith("-"):
            break
        index += 2 if token in OPTIONS_WITH_VALUE else 1
    if index >= len(tokens):
        return None
    return os.path.realpath(os.path.join(base_dir, os.path.expanduser(tokens[index])))


def copy_local_settings(worktree: str) -> None:
    """worktree 에 settings.local.json 이 없고 원 저장소(main worktree)에 있으면 복사한다."""
    target = os.path.join(worktree, LOCAL_SETTINGS)
    if os.path.exists(target):
        return
    common_dir = subprocess.run(
        ["git", "-C", worktree, "rev-parse", "--path-format=absolute", "--git-common-dir"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    source = os.path.join(os.path.dirname(common_dir), LOCAL_SETTINGS)
    if not os.path.isfile(source):
        return
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(source, target)


def expand_variables(token: str, variables: dict[str, str]) -> str:
    # 모르는 변수는 그대로 둔다 — 그런 경로는 디렉터리 확인에서 걸러진다
    return VARIABLE_REFERENCE.sub(
        lambda match: variables.get(match.group(1) or match.group(2), match.group(0)),
        token,
    )


def split_tokens(segment: str) -> list[str]:
    # 따옴표 짝이 안 맞는 조각(heredoc 본문 등)은 shlex 가 못 푸니 공백으로 나눈다
    try:
        return shlex.split(segment)
    except ValueError:
        return segment.split()


def read_paths(pane: str) -> list[str]:
    value = subprocess.run(
        ["tmux", "display", "-p", "-t", pane, f"#{{{WORKTREES_OPTION}}}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return [path for path in value.split(PATH_SEPARATOR) if path]


def pane_title(pane: str) -> str:
    title = subprocess.run(
        ["tmux", "display", "-p", "-t", pane, "#{pane_title}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return title.split(" ", 1)[-1] if " " in title else title


if __name__ == "__main__":
    main()
