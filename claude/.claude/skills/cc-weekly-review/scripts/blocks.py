#!/usr/bin/env python3
"""세션 기록에서 hook 차단·auto mode 거부·권한 거부·timeout 사례를 뽑는다.

hook 을 완화·강화한 뒤 같은 차단이 줄었는지 보는 용도다.

사용:
  python3 blocks.py 2026-12-10            # 행 단위 TSV: 날짜, 종류, 사유 앞부분, 명령 앞 120자
  python3 blocks.py 2026-12-10 --table    # 종류 × 날짜 건수 표와 최근 2일 사유 상위
"""

import collections
import glob
import json
import os
import re
import sys
from multiprocessing import Pool

ROOT = os.path.expanduser("~/.claude/projects")


def kind_of(t: str) -> tuple[str, str]:
    # 도구 오류 본문으로 차단 종류와 사유를 가른다
    m = re.search(r"hook error: \[([^\]]+)\]:?\s*(.{0,140})", t, re.S)
    if m:
        name = os.path.basename(m.group(1).split()[-1]).strip("\"'")
        return "hook:" + name, m.group(2).replace("\n", " ")
    if "auto mode classifier" in t and "denied" in t:
        m = re.search(r"Reason: (.{0,160})", t, re.S)
        return "automode-deny", (m.group(1) if m else t[:160]).replace("\n", " ")
    if "has been denied" in t[:300] or "safety check" in t[:300]:
        return "perm-deny", t[:140].replace("\n", " ")
    if "timed out" in t[:300].lower():
        return "timeout", ""
    return "", ""


def scan(args: tuple[str, str]) -> list[tuple[str, str, str, str]]:
    path, since = args
    rows = []
    uses: dict[str, str] = {}
    try:
        for line in open(path, errors="replace"):
            m = re.search(r'"timestamp":"([^"]+)"', line)
            if not m or m.group(1) < since:
                continue
            d = json.loads(line)
            if d.get("type") == "assistant":
                for b in d["message"].get("content", []) or []:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        inp = b.get("input") or {}
                        what = (
                            inp.get("command")
                            or inp.get("skill")
                            or inp.get("description")
                            or ""
                        )
                        uses[b["id"]] = f"{b['name']}: {str(what)[:120]}"
            elif d.get("type") == "user":
                c = d["message"].get("content")
                if not isinstance(c, list):
                    continue
                for b in c:
                    if not (
                        isinstance(b, dict)
                        and b.get("type") == "tool_result"
                        and b.get("is_error")
                    ):
                        continue
                    t = b.get("content")
                    t = t if isinstance(t, str) else json.dumps(t, ensure_ascii=False)
                    tur = d.get("toolUseResult")
                    if isinstance(tur, str) and "hook error" in tur:
                        t = tur
                    k, why = kind_of(t)
                    if k:
                        cmd = (
                            uses.get(str(b.get("tool_use_id")), "")
                            .replace("\n", " ")
                            .replace("\t", " ")
                        )
                        rows.append((d["timestamp"][:10], k, why[:140], cmd))
    except (OSError, json.JSONDecodeError, KeyError):
        pass
    return rows


def collect(since: str) -> list[tuple[str, str, str, str]]:
    files = glob.glob(f"{ROOT}/*/*.jsonl") + glob.glob(f"{ROOT}/*/*/subagents/*.jsonl")
    out = []
    with Pool(10) as p:
        for rows in p.imap_unordered(scan, [(f, since) for f in files], chunksize=8):
            out.extend(rows)
    return out


def table(rows: list[tuple[str, str, str, str]]) -> None:
    cnt = collections.Counter((k, d) for d, k, _, _ in rows)
    days = sorted({d for d, _, _, _ in rows})
    kinds = sorted({k for _, k, _, _ in rows})
    print("| 종류 | " + " | ".join(d[5:] for d in days) + " |")
    print("|---|" + "---|" * len(days))
    for k in kinds:
        print(f"| {k} | " + " | ".join(str(cnt[(k, d)]) for d in days) + " |")
    # 최근 2일 hook 차단 사유 상위: 완화 뒤에도 남은 패턴을 찾는다
    recent = days[-2:]
    why = collections.Counter(
        f"{k}\t{w[:90]}" for d, k, w, _ in rows if d in recent and k.startswith("hook:")
    )
    print(f"\n최근 {', '.join(recent)} hook 차단 사유 상위")
    for w, n in why.most_common(10):
        print(f"{n}\t{w}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    rows = collect(sys.argv[1])
    if "--table" in sys.argv:
        table(rows)
    else:
        for r in sorted(rows):
            print("\t".join(r))
