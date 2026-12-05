import os
import runpy
import sys
import tempfile

# worker-worktree-record 의 경로 추출 회귀 테스트. 실행: python3 claude/.claude/hooks/tests/test_worker_worktree_record.py
# 경로 추출(added_worktree_paths)만 부르므로 tmux 에 닿지 않는다
HOOK = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "worker-worktree-record.py"
)
added_worktree_paths = runpy.run_path(HOOK, run_name="worker_worktree_record")[
    "added_worktree_paths"
]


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
    for failure in failures:
        print("FAIL", failure)
    print(f"{len(cases) - len(failures)}/{len(cases)} passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
