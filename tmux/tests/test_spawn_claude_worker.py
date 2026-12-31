import os
import shutil
import subprocess
import sys
import tempfile

# spawn-claude-worker.sh 의 prompt 인자 회귀 테스트. 실행: python3 tmux/tests/test_spawn_claude_worker.py
# 가짜 tmux·claude 를 PATH 앞에 두어 실제 pane 을 만들지 않는다. split-window 에 넘긴 셸 명령을 실행해 claude 가 받는 prompt 를 비교한다
SCRIPT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "spawn-claude-worker.sh"
)
WORKER = "dotfiles-worker-test"
FIRST_SENTENCE = f"Skill 도구로 session-worker skill 을 불러 따른다. 과제가 조사·측정·원인 확인이면 research skill 도 불러 따른다. 이 세션은 {WORKER}. "
# guard 에 막히던 단어(env |·curl·shutdown·bash -c·xargs)와 작은따옴표·줄바꿈을 담는다
TRICKY_PROMPT = "env | 파이프·curl·shutdown 은 막는다.\nbash -c 나 xargs 로 감싼 것도 'quoted' 그대로."
FAKE_TMUX = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$WORK/tmux.log"
case "$1" in
display-message) case "$*" in *window_id*) echo @1 ;; *) echo "$WORK" ;; esac ;;
split-window) printf '%s' "${@: -1}" > "$WORK/split-command"; echo %99 ;;
esac
"""
FAKE_CLAUDE = """#!/usr/bin/env bash
printf '%s' "${@: -1}" > "$WORK/claude-prompt"
printf '%s\\n' "${@:1:$#-1}" > "$WORK/claude-options"
printf '%s\\n' "$CLAUDE_CODE_EFFORT_LEVEL" > "$WORK/claude-effort-env"
"""


def make_work_dir():
    work = tempfile.mkdtemp()
    os.mkdir(os.path.join(work, ".claude"))
    shutil.copyfile(SCRIPT, os.path.join(work, "spawn-claude-worker.sh"))
    for name, body in (
        ("tmux", FAKE_TMUX),
        ("claude", FAKE_CLAUDE),
        ("layout-claude-window.sh", "#!/bin/sh\n"),
    ):
        path = os.path.join(work, name)
        with open(path, "w") as fh:
            fh.write(body)
        os.chmod(path, 0o755)
    return work


def run_spawn(work, args):
    env = {
        "PATH": f"{work}:{os.environ['PATH']}",
        # 실제 ~/.claude/worker-effort-ab.tsv 에 시험 줄이 쌓이지 않게 한다
        "HOME": work,
        "TMUX_PANE": "%1",
        "WORK": work,
    }
    result = subprocess.run(
        ["sh", os.path.join(work, "spawn-claude-worker.sh"), WORKER, *args],
        capture_output=True,
        text=True,
        env=env,
    )
    return result, env


def received_prompt(work, env):
    """split-window 에 넘긴 셸 명령을 실행해 가짜 claude 가 받은 prompt 를 돌려준다"""
    with open(os.path.join(work, "split-command")) as fh:
        split_command = fh.read()
    subprocess.run(["sh", "-c", split_command], env=env, check=True)
    with open(os.path.join(work, "claude-prompt")) as fh:
        return fh.read()


def split_called(work):
    return os.path.exists(os.path.join(work, "split-command"))


def write_prompt_file(work, text):
    path = os.path.join(work, "prompt.txt")
    with open(path, "w") as fh:
        fh.write(text)
    return path


def check_prompt_file():
    work = make_work_dir()
    result, env = run_spawn(
        work, ["--prompt-file", write_prompt_file(work, TRICKY_PROMPT + "\n")]
    )
    assert result.returncode == 0, result.stderr
    assert received_prompt(work, env) == FIRST_SENTENCE + TRICKY_PROMPT


def check_prompt_file_with_dir():
    work = make_work_dir()
    repo = tempfile.mkdtemp()
    result, env = run_spawn(
        work, ["--prompt-file", write_prompt_file(work, "task"), "--dir", repo]
    )
    assert result.returncode == 0, result.stderr
    with open(os.path.join(work, "tmux.log")) as fh:
        assert f"-c {repo} " in fh.read()
    assert received_prompt(work, env) == FIRST_SENTENCE + "task"


def check_positional_prompt():
    work = make_work_dir()
    result, env = run_spawn(work, [TRICKY_PROMPT])
    assert result.returncode == 0, result.stderr
    assert received_prompt(work, env) == FIRST_SENTENCE + TRICKY_PROMPT


def check_worker_effort_flag():
    """worker 는 --effort high 로 뜬다 — env 로 주면 subagent 정의의 effort 까지 덮는다"""
    work = make_work_dir()
    result, env = run_spawn(work, ["task"])
    assert result.returncode == 0, result.stderr
    received_prompt(work, env)
    with open(os.path.join(work, "claude-effort-env")) as fh:
        assert fh.read().strip() == ""
    with open(os.path.join(work, "claude-options")) as fh:
        options = fh.read().split("\n")
    assert options[options.index("--effort") + 1] == "high"


def check_missing_prompt_file():
    work = make_work_dir()
    result, _ = run_spawn(work, ["--prompt-file", os.path.join(work, "nope.txt")])
    assert result.returncode == 1 and "nope.txt" in result.stderr, result.stderr
    assert not split_called(work)


def check_empty_prompt_file():
    work = make_work_dir()
    result, _ = run_spawn(work, ["--prompt-file", write_prompt_file(work, "\n")])
    assert result.returncode == 1 and "empty" in result.stderr, result.stderr
    assert not split_called(work)


CHECKS = [
    check_prompt_file,
    check_prompt_file_with_dir,
    check_positional_prompt,
    check_worker_effort_flag,
    check_missing_prompt_file,
    check_empty_prompt_file,
]
failed = 0
for check in CHECKS:
    try:
        check()
    except AssertionError as error:
        failed += 1
        print(f"FAIL {check.__name__}: {error}")
print(f"{len(CHECKS) - failed}/{len(CHECKS)} pass")
sys.exit(1 if failed else 0)
