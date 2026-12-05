#!/usr/bin/env python3
"""pr-ship-guard - PreToolUse Hook (matcher: Bash)

`gh pr create`·`gh pr merge` 직전에 아래를 본다.
  0. 포맷 (create): repo 에 scripts/fmt.sh 가 있으면 --check 를 돌려 위반이면 deny 한다.
     편집 hook 이 못 잡는 Bash 로 쓴 파일·develop 에서 섞여 온 위반이 CI fmt-check 에서야 드러났다 (11-19 사용자).
  1. 검증 증거 (create·merge): PR 브랜치의 worktree 를 가리키는 runlog 로그 중 HEAD 커밋 이후 것이 있고,
     같은 명령의 최신 실행이 모두 exit=0 인가.
     worktree 가 없는 브랜치·`.claude/plans` 가 없는 repo 는 /work 산출물이 아니라 보지 않는다.
     create 는 막지 않고 문제 목록을 모델에 알려 PR 본문 "검증" 에 적게 한다 (11-17 사용자).
     merge 도 증거 문제는 막지 않고 모델에 알린 뒤 분류기에 맡긴다.
  1-1. Red 증거 (create·merge): 이 PR worktree(lane worktree `<PR worktree>-<lane>` 포함)에서 돈 runlog Green 로그
     `<묶음>-green.txt` 마다 같은 이름의 `<묶음>-red.txt` 가 runlog 형식이고 exit≠0·SKIP 0줄·Green 보다 먼저인가.
     알림만 한다 — 판정(allow·ask·분류기)은 바꾸지 않고 모델 문맥에 목록을 붙인다.
  2. 머지 base (merge): ask 는 main 머지와 infra/terraform/ 을 바꾸는 PR 뿐이다.
     develop·phasex/* 이고 증거가 맞으면 allow (develop 은 검증 로그를 실제로 본 경우만),
     그 밖·PR 조회 실패(셸 변수 지정자 등)는 분류기에 맡긴다. 변경 파일이 100개 이상이면 ask.
     allow 는 명령 전체가 `cd <dir> && …` 와 `gh pr merge …` 하나뿐일 때만 낸다.
     다른 명령·치환·리다이렉션이 섞이면 allow 가 그 명령까지 분류기 없이 통과시키므로 분류기에 맡긴다.
  3. 세션 묶음 worker pane(제목에 `-worker-`)에서는 ask 를 deny 로 바꾼다. 확인 창이 worker pane 에 뜨면
     사용자는 그 pane 을 보지 않아 worker 가 멈춘다 (11-15: geo-ui·41-geo-pr2·sdk-worker 3건).
     deny 사유를 본 worker 가 orchestrator 에 `결정 필요` 를 보내고, 사용자가 승인한 예외는 orchestrator 가
     같은 명령을 직접 실행해 orchestrator pane 의 확인 창으로 받는다. 승인 표식(파일·환경변수)은 모델이
     스스로 쓸 수 있어 두지 않는다 (11-15 사용자).

근거 (11-14):
  - 전역 allow `Bash(gh pr merge:*)` 가 base 와 무관하게 main 머지까지 분류기 없이 통과시켰다.
    allow 규칙과 hook ask 가 겹칠 때의 우선순위는 문서에 없어 allow 규칙을 지우고 이 hook 이 allow·ask 를 모두 낸다.
  - "로그가 없으면 Ship·머지로 가지 않는다"(/work step5-code.md) 는 문장뿐이었다.
    Stop hook 은 백그라운드 implementer 를 기다리는 정상 턴까지 막아 쓰지 않는다 (사용자 결정).
  - 기존 실패(test-commands.md "알려진 기존 실패")도 exit≠0 이라, 막지 않고 모델에 알려 PR 본문에 적게 한다.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "lib"))
from shell_unwrap import nested_commands, strip_bin_dirs  # noqa: E402  # pyright: ignore[reportMissingImports]

AUTO_MERGE_PREFIX = "phasex/"
AUTO_MERGE_BASES = {"develop"}
# 이 base 로의 머지는 증거와 무관하게 사용자 확인
CONFIRM_MERGE_BASES = {"main", "master"}
# 이 경로를 바꾸는 PR 은 base 와 무관하게 사용자 확인 — apply 가 리뷰를 전제로 한다
CONFIRM_PATH_PREFIXES = ("infra/terraform/",)
# gh pr view --json files 가 돌려주는 최대 개수. 이만큼이면 뒤쪽 파일을 못 봤을 수 있어 사용자 확인
PR_FILES_LIMIT = 100
# runlog 대신 PR 검증 코멘트를 증거로 받는 repo — 시뮬레이터 검증을 코멘트로 남기는 절차라서 (11-17 사용자)
# dotfiles 가 public 이라 repo·계정 이름은 비공개 settings(claude wrapper 의 --settings) env 에 둔다. 없으면 코멘트 증거를 보지 않는다
VERIFIED_COMMENT_REPO = os.environ.get("PR_SHIP_VERIFIED_COMMENT_REPO", "")
VERIFIER_LOGIN = os.environ.get("PR_SHIP_VERIFIER_LOGIN", "")
# main 머지도 확인 창 없이 두는 개인 repo (`owner/repo` 쉼표 구분). 배포가 따르지 않는 repo 만 넣는다. 이름은 위와 같이 비공개 settings env 에 둔다
MAIN_NO_CONFIRM_REPOS = {
    name.strip()
    for name in os.environ.get("PR_SHIP_MAIN_NO_CONFIRM_REPOS", "").split(",")
    if name.strip()
}
WORKER_DENY_HINT = (
    "worker 는 이 확인 창을 사용자에게 보일 수 없다. 검증이 문제면 runlog 로 다시 돌리고, "
    "그래도 올려야 하면 orchestrator 에 `결정 필요` 로 보낸다 (승인되면 orchestrator 가 직접 실행)"
)
# 값을 따로 받는 gh pr 플래그 — 값을 PR 지정자로 오인하지 않게 함께 건너뛴다
FLAGS_WITH_VALUE = {
    "-R",
    "--repo",
    "-b",
    "--body",
    "-F",
    "--body-file",
    "-t",
    "--title",
    "--subject",
    "--match-head-commit",
    "-A",
    "--author-email",
    "-B",
    "--base",
    "-H",
    "--head",
    "-l",
    "--label",
    "-a",
    "--assignee",
    "-r",
    "--reviewer",
    "-m",
    "--milestone",
    "-p",
    "--project",
}
SHELL_OPERATORS = {"|", "||", "&&", ";", "&"}
# allow 를 낼 수 있는 명령 모양: 앞의 `cd <dir> &&` 들과 셸 구문 없는 `gh pr merge` 하나
CD_SEGMENT = re.compile(r"cd [^\s;&|<>$`'\"\\(){}]+")
PLAIN_MERGE = re.compile(r"gh pr merge(?: [^;&|<>$`\n\\(){}]*)?")
COMMAND_TIMEOUT_SECONDS = 10
# repo 의 포맷 검사 스크립트. 있으면 gh pr create 전에 돌려 위반이면 막는다 — CI fmt-check 와 같은 핀 버전이라서
FMT_CHECK_SCRIPT = "scripts/fmt.sh"
# hook timeout(settings 60s) 안에 증거 확인과 함께 끝나야 한다
FMT_CHECK_TIMEOUT_SECONDS = 40
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")
# /work implementer 의 묶음 로그 이름 `<pr>-<lane>-<묶음>-green.txt` — 짝 Red 는 `-red.txt`
GREEN_LOG = re.compile(r"(?P<batch>.+-b\d+)-green\.txt")
RUNLOG_TAIL = re.compile(r"exit=(?P<exit>\d+)(?: skip_lines=(?P<skips>\d+))?")
# 알림 문맥이 길어지지 않게 Red 문제는 이만큼만 이름을 적고 나머지는 개수로
RED_NOTICE_LIMIT = 10
# 검증 코멘트의 통과 표시 — "미통과"·"불통과" 는 통과가 아니다
PASSED = re.compile(r"(?<![미불])통과")


class Verdict(Enum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"
    # hook 은 결정을 내지 않고 일반 권한 흐름(auto mode 분류기)에 맡긴다
    DEFER = "defer"
    # 결정은 맡기고 문제만 모델 문맥에 알린다
    WARN = "warn"


@dataclass(frozen=True)
class PrInvocation:
    action: str  # "create" | "merge"
    args: list[str]
    # 같은 명령 안의 `cd <dir>` 를 따른다 — PR 번호·브랜치는 그 디렉터리의 repo 기준이다
    directory: str


@dataclass
class Evidence:
    """검증 증거 판정. problems 가 비면 통과, skipped 면 /work 산출물이 아니라 보지 않은 것."""

    skipped: bool = False
    problems: list[str] = field(default_factory=list)
    # Red 증거 문제 — 알림만 하고 판정에는 쓰지 않는다
    red_problems: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Judgement:
    verdict: Verdict
    reason: str
    red_problems: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RunlogRun:
    """runlog.sh 로그 한 개: 첫 줄 `+ <명령>`, 둘째 줄 `+ cwd=<경로> …`, 끝 줄 `exit=<n> skip_lines=<n>`."""

    cwd_line: str
    exit_code: int
    skip_lines: int


def main() -> None:
    hook_input = json.load(sys.stdin)
    command = hook_input.get("tool_input", {}).get("command", "")
    if "gh" not in command or ("merge" not in command and "create" not in command):
        return
    cwd = hook_input.get("cwd") or os.getcwd()
    invocations = [
        invocation
        for text in nested_commands(strip_bin_dirs(command))
        for invocation in _pr_invocations(text, cwd)
    ]
    if not invocations:
        return
    judged = [_judge(invocation) for invocation in invocations]
    deny_reasons = [j.reason for j in judged if j.verdict is Verdict.DENY]
    ask_reasons = [j.reason for j in judged if j.verdict is Verdict.ASK]
    warn_reasons = [j.reason for j in judged if j.verdict is Verdict.WARN]
    allow_reasons = [j.reason for j in judged if j.verdict is Verdict.ALLOW]
    red_notice = _red_notice([problem for j in judged for problem in j.red_problems])
    if deny_reasons:
        _decide("deny", " / ".join(deny_reasons), red_notice)
    elif ask_reasons:
        _decide("ask", " / ".join(ask_reasons), red_notice)
    elif allow_reasons and len(allow_reasons) == len(judged):
        if not _is_plain_merge(command):
            _warn(
                f"gh pr merge 외 명령·셸 구문이 섞여 자동 허용하지 않고 분류기에 맡긴다: {command[:200]}",
                red_notice,
            )
            return
        _decide("allow", " / ".join(allow_reasons), red_notice)
    elif warn_reasons:
        _warn(" / ".join(warn_reasons), red_notice)
    elif red_notice:
        _warn(None, red_notice)


def _is_plain_merge(command: str) -> bool:
    *cd_segments, last = strip_bin_dirs(command).strip().split("&&")
    return (
        all(CD_SEGMENT.fullmatch(segment.strip()) for segment in cd_segments)
        and PLAIN_MERGE.fullmatch(last.strip()) is not None
    )


def _judge(invocation: PrInvocation) -> Judgement:
    """create 는 증거만, merge 는 base 와 증거를 함께 본다. Red 증거 문제는 판정과 따로 담는다."""
    selector, repo, head_flag = _parse_args(invocation.args)
    if invocation.action == "create":
        fmt_verdict = _fmt_check(invocation.directory)
        if fmt_verdict is not None:
            return Judgement(*fmt_verdict)
        branch = head_flag or _git(invocation.directory, "branch", "--show-current")
        head_time = (
            _git(invocation.directory, "log", "-1", "--format=%ct", branch)
            if branch
            else None
        )
        evidence = _evidence(invocation.directory, branch, head_time)
        return Judgement(*_create_verdict(branch, evidence), evidence.red_problems)
    pr = _pr_view(selector, repo, invocation.directory)
    if pr is None:
        return Judgement(
            Verdict.WARN,
            f"gh pr merge {selector or ''}: PR 조회 실패 — base·검증을 확인하지 못해 분류기에 맡긴다",
        )
    branch, head_oid = pr["headRefName"], pr["headRefOid"]
    head_time = _git(invocation.directory, "show", "-s", "--format=%ct", head_oid)
    evidence = _evidence(invocation.directory, branch, head_time)
    label = f"gh pr merge {selector or branch} ({branch} → {pr['baseRefName']})"
    return Judgement(*_merge_verdict(pr, label, evidence), evidence.red_problems)


def _create_verdict(branch: str | None, evidence: Evidence) -> tuple[Verdict, str]:
    if evidence.problems:
        return (
            Verdict.WARN,
            f"gh pr create ({branch}): {'; '.join(evidence.problems)} → PR 본문 검증에 실패 사유(기존 실패 등)를 적는다",
        )
    return Verdict.DEFER, f"gh pr create ({branch}): 검증 로그 확인"


def _merge_verdict(pr: dict, label: str, evidence: Evidence) -> tuple[Verdict, str]:
    base = pr["baseRefName"]
    confirm_paths = [
        path for path in pr["files"] if path.startswith(CONFIRM_PATH_PREFIXES)
    ]
    if evidence.problems and _verified_by_comment(pr):
        evidence = Evidence()
        label += " 검증 코멘트 확인"
    if confirm_paths:
        return (
            Verdict.ASK,
            f"{label}: {', '.join(confirm_paths[:5])} 를 바꿔 사용자 확인이 필요하다",
        )
    if len(pr["files"]) >= PR_FILES_LIMIT:
        return (
            Verdict.ASK,
            f"{label}: 변경 파일이 {PR_FILES_LIMIT}개 이상이라 {CONFIRM_PATH_PREFIXES} 변경 여부를 다 확인하지 못했다",
        )
    if base in CONFIRM_MERGE_BASES and _repo_of(pr) in MAIN_NO_CONFIRM_REPOS:
        return Verdict.ALLOW, f"{label}: 확인 생략 repo 의 {base} 머지"
    if base in CONFIRM_MERGE_BASES:
        return Verdict.ASK, f"{label}: base={base} 머지는 사용자 확인이 필요하다"
    if evidence.problems:
        return Verdict.WARN, f"{label}: {'; '.join(evidence.problems)}"
    if base not in AUTO_MERGE_BASES and not base.startswith(AUTO_MERGE_PREFIX):
        return (
            Verdict.WARN,
            f"{label}: base={base} 는 develop·phasex/* 가 아니라 분류기에 맡긴다",
        )
    if base in AUTO_MERGE_BASES and evidence.skipped:
        return (
            Verdict.WARN,
            f"{label}: /work worktree 가 아니라 검증 로그를 보지 못해 분류기에 맡긴다",
        )
    return (
        Verdict.ALLOW,
        f"{label}: {'검증 로그 확인' if not evidence.skipped else '/work worktree 아님'}",
    )


def _fmt_check(directory: str) -> tuple[Verdict, str] | None:
    """repo 에 포맷 검사 스크립트가 있으면 --check 로 돌린다. 위반이면 DENY, 돌리지 못하면 WARN, 통과·스크립트 없음은 None."""
    root = _git(directory, "rev-parse", "--show-toplevel")
    if root is None or not (Path(root) / FMT_CHECK_SCRIPT).is_file():
        return None
    try:
        completed = subprocess.run(
            [str(Path(root) / FMT_CHECK_SCRIPT), "--check"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=FMT_CHECK_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return (
            Verdict.WARN,
            f"gh pr create ({root}): {FMT_CHECK_SCRIPT} --check 를 돌리지 못했다 ({error}) → 직접 돌려 확인한다",
        )
    if completed.returncode == 0:
        return None
    tail = ANSI_ESCAPE.sub(
        "", (completed.stdout + completed.stderr).strip()
    ).splitlines()[-8:]
    return (
        Verdict.DENY,
        f"gh pr create ({root}): {FMT_CHECK_SCRIPT} --check exit={completed.returncode} — "
        f"`{FMT_CHECK_SCRIPT}` (인자 없이) 로 정리해 새 커밋을 만든 뒤 다시 올린다. 위반이 develop 에서 온 것이면 develop 을 merge 한다: "
        + " | ".join(tail),
    )


def _pr_invocations(text: str, cwd: str) -> list[PrInvocation]:
    """`gh pr create|merge …` 마다 인자와 그 시점의 디렉터리. 따옴표가 안 닫히면 공백으로 쪼갠다."""
    try:
        tokens = shlex.split(text, posix=True)
    except ValueError:
        tokens = text.split()
    found = []
    directory = cwd
    for index, token in enumerate(tokens):
        if token == "cd" and index + 1 < len(tokens):
            directory = os.path.join(
                directory, os.path.expanduser(tokens[index + 1].rstrip(";&|"))
            )
        if token.rsplit("/", 1)[-1] != "gh" or tokens[index + 1 : index + 2] != ["pr"]:
            continue
        action = tokens[index + 2] if index + 2 < len(tokens) else ""
        if action in ("create", "merge"):
            found.append(
                PrInvocation(action, _until_operator(tokens[index + 3 :]), directory)
            )
    return found


def _until_operator(rest: list[str]) -> list[str]:
    args = []
    for token in rest:
        if token in SHELL_OPERATORS:
            break
        args.append(token.rstrip(";&|"))
    return args


def _parse_args(args: list[str]) -> tuple[str | None, str | None, str | None]:
    """(PR 지정자, --repo, --head)."""
    selector, repo, head = None, None, None
    index = 0
    while index < len(args):
        token = args[index]
        value = args[index + 1] if index + 1 < len(args) else None
        if token.startswith("--repo="):
            repo = token.split("=", 1)[1]
        if token.startswith("--head="):
            head = token.split("=", 1)[1]
        if token in ("-R", "--repo"):
            repo = value
        if token in ("-H", "--head"):
            head = value
        if token in FLAGS_WITH_VALUE:
            index += 2
            continue
        if token and not token.startswith("-") and selector is None:
            selector = token
        index += 1
    return selector, repo, head


def _pr_view(
    selector: str | None, repo: str | None, directory: str
) -> dict[str, str | list[str]] | None:
    view = [
        "gh",
        "pr",
        "view",
        *([selector] if selector else []),
        "--json",
        "baseRefName,headRefName,headRefOid,files,url,comments",
    ]
    if repo:
        view += ["--repo", repo]
    output = _run(view, directory)
    if output is None:
        return None
    pr = json.loads(output)
    if not all(pr.get(key) for key in ("baseRefName", "headRefName", "headRefOid")):
        return None
    return {  # pyright: ignore[reportReturnType]
        **pr,
        "files": [file["path"] for file in pr.get("files") or []],
        "comments": [
            (comment["author"]["login"], comment["body"])
            for comment in pr.get("comments") or []
        ],
    }


def _repo_of(pr: dict) -> str:
    """PR url(https://github.com/<owner>/<repo>/pull/<n>)에서 `owner/repo`."""
    parts = str(pr.get("url", "")).split("/")
    return "/".join(parts[3:5]) if len(parts) > 5 else ""


def _verified_by_comment(pr: dict) -> bool:
    """SDK 는 시뮬레이터 검증을 PR 코멘트로 남긴다 — 첫 3줄에 '통과', 본문에 head SHA(8자리 이상) 가 있으면 증거로 본다."""
    if (
        not VERIFIED_COMMENT_REPO
        or not VERIFIER_LOGIN
        or VERIFIED_COMMENT_REPO not in str(pr.get("url", ""))
    ):
        return False
    # 짧은 SHA·전체 SHA, 백틱 유무와 무관하게 head 앞 8자리로 시작하는 hex 를 찾는다
    head = re.compile(r"(?<![0-9a-f])" + str(pr["headRefOid"])[:8])
    return any(
        author == VERIFIER_LOGIN
        and head.search(body) is not None
        and PASSED.search("\n".join(body.splitlines()[:3])) is not None
        for author, body in pr["comments"]
    )


def _evidence(directory: str, branch: str | None, head_time: str | None) -> Evidence:
    common_dir = _git(
        directory, "rev-parse", "--path-format=absolute", "--git-common-dir"
    )
    if common_dir is None or branch is None:
        return Evidence(skipped=True)
    plans_root = Path(common_dir).parent / ".claude" / "plans"
    worktree = _worktree_of(directory, branch)
    if not plans_root.is_dir() or worktree is None:
        return Evidence(skipped=True)
    red = _red_problems(plans_root, worktree)
    if head_time is None:
        return Evidence(
            problems=["HEAD 커밋 시각을 몰라 검증 로그가 그 뒤인지 확인하지 못했다"],
            red_problems=red,
        )
    latest = _latest_runs(plans_root, worktree, int(head_time))
    if not latest:
        return Evidence(
            problems=[f"HEAD 커밋 이후 {worktree} 를 가리키는 runlog 로그가 없다"],
            red_problems=red,
        )
    failed = [f"{log.name}(exit={code})" for log, code in latest.values() if code != 0]
    if failed:
        return Evidence(
            problems=[f"최신 실행이 실패한 검사: {', '.join(sorted(failed))}"],
            red_problems=red,
        )
    return Evidence(red_problems=red)


def _red_problems(plans_root: Path, worktree: str) -> list[str]:
    """이 PR worktree·lane worktree 에서 돈 runlog Green 묶음마다 짝 Red 로그 문제를 `<plan>/<red 로그>: <사유>` 로 모은다."""
    # lane worktree 는 `<PR worktree>-<lane id>` 다 (work-base step5-code.md)
    owner = re.compile(
        r"\+ cwd=" + re.escape(worktree) + r"(?:-[A-Za-z]{1,2}\d?)?(?![\w./-])"
    )
    problems = []
    for green in sorted(plans_root.glob("*/logs/*-green.txt")):
        batch = GREEN_LOG.fullmatch(green.name)
        green_run = _runlog(green) if batch else None
        if batch is None or green_run is None or not owner.match(green_run.cwd_line):
            continue
        red = green.with_name(f"{batch.group('batch')}-red.txt")
        problem = _red_problem(red, green)
        if problem is not None:
            problems.append(f"{green.parent.parent.name}/{red.name}: {problem}")
    return problems


def _red_problem(red: Path, green: Path) -> str | None:
    if not red.is_file():
        return "Red 로그 없음"
    run = _runlog(red)
    if run is None:
        return "runlog 형식 아님 (첫 줄 `+ 명령`·둘째 줄 `+ cwd=`·끝 줄 `exit=`)"
    if run.exit_code == 0:
        return "exit=0 — 실패하지 않았다 (가드 테스트면 PR 본문에 가드로 적는다)"
    if run.skip_lines > 0:
        return f"SKIP {run.skip_lines}줄"
    if red.stat().st_mtime > green.stat().st_mtime:
        return "Green 보다 늦게 기록됐다"
    return None


def _runlog(log: Path) -> RunlogRun | None:
    lines = log.read_text(errors="replace").splitlines()
    if (
        len(lines) < 3
        or not lines[0].startswith("+ ")
        or not lines[1].startswith("+ cwd=")
    ):
        return None
    tail = RUNLOG_TAIL.fullmatch(lines[-1].strip())
    if tail is None:
        return None
    return RunlogRun(
        cwd_line=lines[1],
        exit_code=int(tail.group("exit")),
        skip_lines=int(tail.group("skips") or 0),
    )


def _red_notice(problems: list[str]) -> str | None:
    if not problems:
        return None
    shown = "; ".join(problems[:RED_NOTICE_LIMIT])
    more = (
        f" 외 {len(problems) - RED_NOTICE_LIMIT}건"
        if len(problems) > RED_NOTICE_LIMIT
        else ""
    )
    return (
        f"Red 증거(알림, 판정에 쓰지 않음): {shown}{more} "
        "→ 빠진 Red 는 runlog 로 다시 남기거나, 면제(가드 테스트·동작 불변)면 PR 본문 검증에 적는다"
    )


def _latest_runs(
    plans_root: Path, worktree: str, since: int
) -> dict[str, tuple[Path, int]]:
    """명령(첫 줄)마다 since 이후 가장 최근 runlog 실행의 (로그, exit)."""
    mentions = re.compile(re.escape(worktree) + r"(?![\w.-])")
    latest: dict[str, tuple[Path, int, float]] = {}
    for log in plans_root.glob("*/logs/*.txt"):
        mtime = log.stat().st_mtime
        if mtime < since:
            continue
        lines = log.read_text(errors="replace").splitlines()
        if (
            len(lines) < 2
            or not lines[0].startswith("+ ")
            or not mentions.search(lines[0] + lines[1])
        ):
            continue
        exit_line = re.match(r"exit=(\d+)", lines[-1])
        if exit_line is None:
            continue
        if lines[0] not in latest or latest[lines[0]][2] < mtime:
            latest[lines[0]] = (log, int(exit_line.group(1)), mtime)
    return {command: (log, code) for command, (log, code, _) in latest.items()}


def _worktree_of(directory: str, branch: str) -> str | None:
    listing = _git(directory, "worktree", "list", "--porcelain")
    if listing is None:
        return None
    path = None
    for line in listing.splitlines():
        if line.startswith("worktree "):
            path = line.split(" ", 1)[1]
        if line == f"branch refs/heads/{branch}":
            return path
    return None


def _git(directory: str, *args: str) -> str | None:
    return _run(["git", "-C", directory, *args], directory)


def _run(argv: list[str], directory: str) -> str | None:
    try:
        completed = subprocess.run(
            argv,
            cwd=directory,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    output = completed.stdout.strip()
    return output if completed.returncode == 0 and output else None


def _decide(decision: str, reason: str, context: str | None = None) -> None:
    """판정을 낸다. context 는 판정과 별개로 모델 문맥에 붙이는 알림이다."""
    if decision == "ask" and _in_worker_pane():
        decision = "deny"
        reason += f" → {WORKER_DENY_HINT}"
    output = {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason,
    }
    if context:
        output["additionalContext"] = context
    print(json.dumps({"hookSpecificOutput": output}, ensure_ascii=False))


def _warn(reason: str | None, context: str | None = None) -> None:
    """판정은 분류기에 맡기고 경고·알림만 모델 문맥에 붙인다."""
    lines = [f"pr-ship-guard 경고: {reason}"] if reason else []
    if context:
        lines.append(context)
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": "\n".join(lines),
                }
            },
            ensure_ascii=False,
        )
    )


def _in_worker_pane() -> bool:
    """pane 제목은 `<상태 아이콘> <세션 이름>` 꼴이다. tmux 밖이거나 조회가 실패하면 worker 가 아니라 보고 ask 를 유지한다."""
    pane = os.environ.get("TMUX_PANE")
    if not pane:
        return False
    title = _run(["tmux", "display", "-p", "-t", pane, "#{pane_title}"], os.getcwd())
    return title is not None and "-worker-" in title


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # 판정 실패는 통과가 아니라 사용자 확인으로 보낸다
        _decide("ask", f"pr-ship-guard 판정 실패 ({type(error).__name__}: {error})")
