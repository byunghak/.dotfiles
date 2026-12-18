#!/usr/bin/env bash
# worktree 안에서 codex review 를 돌려 결과를 파일로 남긴다 — codex 에 -C 가 없어 `cd <wt> &&` 를 붙이면 allow 규칙에 안 맞아 막히기 때문
# 사용: codex-review.sh <worktree> <base 브랜치> <PR 번호>
set -euo pipefail

if [ $# -ne 3 ]; then
	echo "usage: codex-review.sh <worktree> <base> <pr>" >&2
	exit 2
fi
wt=$1
base=$2
pr=$3

git_dir=$(git -C "$wt" rev-parse --absolute-git-dir)
out="$git_dir/codex-review-$pr.txt"
cd "$wt"
codex review --base "origin/$base" >"$out" 2>&1 && rc=0 || rc=$?
echo "$out (exit $rc)"
exit "$rc"
