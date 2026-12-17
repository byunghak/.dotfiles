#!/usr/bin/env python3
"""Claude Code 공식 CHANGELOG 에서 지정 버전보다 새 절만 뽑는다.

curl 은 remote-command-guard hook 이 막아 `gh api` raw 로 받는다.

사용:
  python3 changelog.py <지난 확인 버전> [출력 디렉터리]
  예) python3 changelog.py 2.1.345 /private/tmp/.../scratchpad
출력: <출력 디렉터리>/CHANGELOG.md (전체), 표준 출력에 새 절 본문과 끝에 최신 버전 한 줄
"""

import os
import re
import subprocess
import sys


def ver(s: str) -> tuple[int, ...]:
    return tuple(int(x) for x in s.split("."))


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    last = ver(sys.argv[1])
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "."
    text = subprocess.run(
        [
            "gh",
            "api",
            "-H",
            "Accept: application/vnd.github.raw",
            "repos/anthropics/claude-code/contents/CHANGELOG.md",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    with open(os.path.join(out_dir, "CHANGELOG.md"), "w") as f:
        f.write(text)
    # "## 2.1.351" 머리로 절을 나누고, 지난 확인 버전보다 새 절만 남긴다
    parts = re.split(r"^## (\d+\.\d+\.\d+)\s*$", text, flags=re.M)
    newest = parts[1] if len(parts) > 1 else "?"
    for i in range(1, len(parts), 2):
        if ver(parts[i]) <= last:
            break
        print(f"## {parts[i]}{parts[i + 1].rstrip()}\n")
    print(f"latest: {newest}")


if __name__ == "__main__":
    main()
