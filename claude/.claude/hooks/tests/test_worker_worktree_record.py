import os
import runpy
import subprocess
import sys
import tempfile

# worker-worktree-record 의 경로 추출 회귀 테스트. 실행: python3 claude/.claude/hooks/tests/test_worker_worktree_record.py
# 경로 추출(added_worktree_paths)만 부르므로 tmux 에 닿지 않는다
HOOK = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "worker-worktree-record.py"
)
HOOK_GLOBALS = runpy.run_path(HOOK, run_name="worker_worktree_record")
added_worktree_paths = HOOK_GLOBALS["added_worktree_paths"]
copy_local_settings = HOOK_GLOBALS["copy_local_settings"]
LOCAL_SETTINGS = os.path.join(".claude", "settings.local.json")


def main() -> None:
    root = os.path.realpath(tempfile.mkdtemp())
    repo = os.path.join(root, "repo")
    cases = [
        # 기존 동작
        (
            f"cd {repo} && git worktree add -q --detach {root}/wt-plain HEAD",
            [f"{root}/wt-plain"],
        ),
        (f"git -C {repo} worktree add ../wt-dash-c", [f"{root}/wt-dash-c"]),
        (f"echo git worktree add {root}/wt-echo", []),
        # rtk hook 이 앞에 rtk 를 붙여 다시 쓴 명령
        (
            f"cd {repo} && rtk git fetch -q origin main && rtk git worktree add -q --detach {root}/wt-rtk origin/main",
            [f"{root}/wt-rtk"],
        ),
        (f"rtk git -C {repo} worktree add ../wt-rtk-dash-c", [f"{root}/wt-rtk-dash-c"]),
        # 셸 builtin command 를 앞에 붙인 명령
        (
            f"command git worktree add -b topic {root}/wt-command",
            [f"{root}/wt-command"],
        ),
        # 같은 명령 안에서 대입한 변수로 만든 경로
        (f"S={root}; git worktree add -q --detach $S/wt-var 37c4", [f"{root}/wt-var"]),
        (f'S={root} && git worktree add "${{S}}/wt-brace"', [f"{root}/wt-brace"]),
        (
            f"D={root}/nested; S={root}; rtk git worktree add $S/wt-var-rtk && git -C $D status",
            [f"{root}/wt-var-rtk"],
        ),
    ]
    failures = []
    for command, expected in cases:
        actual = added_worktree_paths(command, repo)
        if actual != expected:
            failures.append(
                f"command={command!r}\n  expected={expected}\n  actual={actual}"
            )
    failures += local_settings_failures(root)
    total = len(cases) + LOCAL_SETTINGS_CASES
    for failure in failures:
        print("FAIL", failure)
    print(f"{total - len(failures)}/{total} passed")
    sys.exit(1 if failures else 0)


LOCAL_SETTINGS_CASES = 3


def local_settings_failures(root: str) -> list[str]:
    """원 저장소의 .claude/settings.local.json 을 새 worktree 로 복사하는지 본다 (로컬 git 만 씀)."""
    repo = os.path.join(root, "settings-repo")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run(git + ["init", "-q", repo], check=True)
    subprocess.run(git + ["-C", repo, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
    os.makedirs(os.path.join(repo, ".claude"))
    with open(os.path.join(repo, LOCAL_SETTINGS), "w") as source:
        source.write('{"enabledPlugins": {"p@m": true}}')
    failures = []

    # 1) 대상에 없으면 원 저장소 내용 그대로 복사
    copied = os.path.join(root, "wt-settings-copy")
    subprocess.run(["git", "-C", repo, "worktree", "add", "-q", "--detach", copied], check=True)
    copy_local_settings(copied)
    if read_text(os.path.join(copied, LOCAL_SETTINGS)) != '{"enabledPlugins": {"p@m": true}}':
        failures.append(f"copy: {copied} 에 settings.local.json 이 복사되지 않음")

    # 2) 대상에 이미 있으면 덮어쓰지 않음
    kept = os.path.join(root, "wt-settings-keep")
    subprocess.run(["git", "-C", repo, "worktree", "add", "-q", "--detach", kept], check=True)
    os.makedirs(os.path.join(kept, ".claude"), exist_ok=True)
    with open(os.path.join(kept, LOCAL_SETTINGS), "w") as existing:
        existing.write("{}")
    copy_local_settings(kept)
    if read_text(os.path.join(kept, LOCAL_SETTINGS)) != "{}":
        failures.append(f"keep: {kept} 의 기존 settings.local.json 을 덮어씀")

    # 3) 원 저장소에 없으면 만들지 않음
    os.remove(os.path.join(repo, LOCAL_SETTINGS))
    absent = os.path.join(root, "wt-settings-absent")
    subprocess.run(["git", "-C", repo, "worktree", "add", "-q", "--detach", absent], check=True)
    copy_local_settings(absent)
    if os.path.exists(os.path.join(absent, LOCAL_SETTINGS)):
        failures.append(f"absent: 원본이 없는데 {absent} 에 settings.local.json 이 생김")
    return failures


def read_text(path: str) -> str | None:
    if not os.path.exists(path):
        return None
    with open(path) as handle:
        return handle.read()


if __name__ == "__main__":
    main()
