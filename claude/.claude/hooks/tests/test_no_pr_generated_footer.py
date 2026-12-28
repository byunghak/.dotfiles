import json
import os
import subprocess
import sys
import tempfile

# no-pr-generated-footer 회귀 테스트: (명령, 막혀야 하는지). 실행: python3 claude/.claude/hooks/tests/test_no_pr_generated_footer.py
HOOK = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "no-pr-generated-footer.sh"
)
WORK = tempfile.mkdtemp()
CLEAN = os.path.join(WORK, "clean.md")
MARKED = os.path.join(WORK, "marked.md")
with open(CLEAN, "w") as f:
    f.write("본문\n")
with open(MARKED, "w") as f:
    f.write("본문\nGenerated with Claude Code\n")

CASES = [
    # 오탐이던 것 — 허용돼야 함 (grep·rg 인자의 marker, 따옴표 안의 | 포함)
    (
        f"grep -nE 'internal\\|localhost\\|Generated with' {CLEAN}; gh pr create --title t --body-file {CLEAN}",
        False,
    ),
    (f'grep -c "Generated with" {CLEAN} && gh pr edit 12 --body-file {CLEAN}', False),
    (
        f"rg -n 'x\\|Generated with' {CLEAN} || gh pr create --title t --body-file {CLEAN}",
        False,
    ),
    # $( ) 안의 grep 검색어 — 따옴표로 감싸도 허용
    (
        f"echo \"n=$(grep -c 'Generated with' {CLEAN})\"; gh pr create --title t --body-file {CLEAN}",
        False,
    ),
    (
        f"[ \"$(grep -c 'Generated with' {CLEAN})\" = 0 ] && gh pr edit 12 --body-file {CLEAN}",
        False,
    ),
    (
        f'echo "n=$(grep -cE "a|Generated with" {CLEAN} | head -1)"; gh pr create --title t --body-file {CLEAN}',
        False,
    ),
    # 원래 막던 것 — 계속 막혀야 함
    ('gh pr create --title t --body "본문 Generated with Claude Code"', True),
    (f"gh pr create --title t --body-file {MARKED}", True),
    ('grep -q x b.md; gh pr create --title t --body "Generated with X"', True),
    # $(grep …) 를 지워도 같은 치환 안의 뒤 명령과 본문은 계속 본다
    (
        'gh pr create --title t --body "$(grep -v x b.md; echo Generated with X)"',
        True,
    ),
    (
        'gh pr create --title t --body "$(grep -c x b.md) Generated with X"',
        True,
    ),
    ("gh pr create --title t --body \"$(printf 'Generated with X')\"", True),
    ("gh pr create --title t --body \"$(grep . <<<'Generated with X')\"", True),
    ("gh pr create --title t --body 'use $(grep -c x b.md Generated with X'", True),
    ("gh pr create --title t --body \"$(grep-x 'Generated with X')\"", True),
    (
        f"echo \"$(grep -c 'Generated with' {MARKED})\"; gh pr create --title t --body-file {MARKED}",
        True,
    ),
]


def run_hook(command):
    return subprocess.run(
        ["bash", HOOK],
        input=json.dumps({"tool_input": {"command": command}}),
        capture_output=True,
        text=True,
    )


failed = 0
for command, should_block in CASES:
    blocked = run_hook(command).returncode == 2
    if blocked != should_block:
        failed += 1
        print(f"FAIL want_block={should_block} got={blocked}: {command}")
print(f"{len(CASES) - failed}/{len(CASES)} pass")
sys.exit(1 if failed else 0)
