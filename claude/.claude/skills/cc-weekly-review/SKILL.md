---
name: cc-weekly-review
description: Claude Code 설정 주간 점검 — 지난 7일 설정 변경 히스토리·효과(차단 건수)·공식 새 기능을 모아 지금 설정과 대조한 제안 목록을 쓴다. 지난 점검의 제안이 반영됐는지 이어 본다. 측정·보고만 하고 설정은 고치지 않는다.
disable-model-invocation: true
---

# cc-weekly-review — Claude Code 설정 주간 점검

```
지난 산출물 ─▶ ① 지난 제안 반영 여부
                ② 7일 변경 히스토리 (git log·미커밋)
                ③ 효과 측정 (scripts/blocks.py)
                ④ 공식 새 기능 (scripts/changelog.py, 지난 확인 버전 이후)
                ⑤ 지금 설정과 대조 → 제안 5~10개
                ─▶ ~/.dotfiles/.claude/plans/cc-weekly-review-<MMDD>.md ─▶ 보고
```

- 설정 파일(settings·CLAUDE.md·rules·hooks·skills)은 고치지 않는다. 제안은 수정안까지만 쓴다
- 세션 묶음 worker 로 돌면 `session-worker`, 조사 원칙은 `research` (compare 갈래 + check loop) 를 함께 따른다
- 산출물은 public repo 밖(`.claude/` 는 gitignore)이지만, 제안이 public 파일로 옮겨질 때를 위해 회사 저장소 이름·내부 도메인은 `~/.dotfiles-work` 쪽 제안으로 따로 적는다

## ① 지난 제안 반영 여부

1. `ls -t ~/.dotfiles/.claude/plans/cc-weekly-review-*.md | head -1` 로 지난 산출물을 찾는다. 없으면 첫 실행이다
2. 그 산출물 `## 4. 제안` 표의 행마다 `바뀌는 파일` 을 `git log --since=<지난 실행일> -- <파일>` 로 보고 판정한다

   | 판정  | 기준                                                          |
   | ----- | ------------------------------------------------------------- |
   | 반영  | 해당 파일 커밋이 있고 커밋 메시지·diff 가 제안과 같은 내용    |
   | 일부  | 커밋은 있으나 제안 일부만                                     |
   | 안 됨 | 커밋 없음. 지금도 유효한지 한 줄 (그대로 다시 올릴지 뺄지)    |
   | 기각  | orchestrator·사용자가 안 하기로 한 기록이 있음 (상태 파일·PR) |

3. 지난 산출물 머리의 `확인한 최신 버전` 을 ④ 에 쓴다

## ② 7일 변경 히스토리

- `git -C ~/.dotfiles log --since=<7일 전> --format='%h %ad %s' --date=short -- claude/ tmux/`
- `git -C ~/.dotfiles-work log --since=<7일 전> ...` (claude 관련만)
- 미커밋: 두 저장소 `git status --short`·`git diff --stat`. untracked 파일에 회사 정보가 있으면 따로 표시
- 커밋을 목적별 3~6 묶음으로 나누고, 묶음마다 "왜" 를 커밋 본문·PR 본문에서 한 줄로

## ③ 효과 측정

- `python3 <skill>/scripts/blocks.py <7일 전 날짜> --table` — 종류(hook 이름·automode-deny·perm-deny·timeout) × 날짜 건수와 최근 2일 hook 차단 사유 상위
- 이번 주에 hook 을 고친 커밋이 있으면 그 시각 앞뒤로 같은 hook 의 건수를 비교하고, 고친 뒤에도 남은 사유 패턴을 적는다
- 세션 수로 나누지 않는다는 한계를 같이 적는다. 무거운 측정(세션별 token·비용 집계)은 하지 않는다

## ④ 공식 새 기능

- `claude --version` 으로 설치본을 적는다
- `python3 <skill>/scripts/changelog.py <지난 확인 버전 또는 설치본에서 7개 아래> <scratchpad>` — 새 절만 출력. 첫 실행이면 설치본 기준 4주(약 10개 버전)
- 새 절에서 `Added`·`Changed (breaking)`·settings·hook·skill·agent·permission·auto mode·scheduled·memory·worktree 줄을 고른다
- 문서 확인이 필요한 항목은 `claude-code-guide` agent 에 URL(https://code.claude.com/docs/en/<page>.md)과 질문을 묶어 한 번에 맡긴다. 잘려서 못 읽은 범위는 "미확인" 으로
- 사용 현황 재료: `/insights`·`skill-doctor` 결과가 이번 주에 있으면 미사용 skill·hook 을 제안 근거로 쓴다 (대화형 명령이라 직접 돌리지 못하면 생략하고 적는다)

## ⑤ 대조·제안

- 새 기능·breaking 변경마다 지금 설정에 걸리는지 원본으로 확인한다 (grep 한 줄로 "영향 없음" 을 닫는다. 예: skill 의 `$N` 사용 0건)
- 제안 표: `# | 무엇을 | 왜 | 바뀌는 파일 | 되돌리기 | 근거(파일:줄·URL)` 우선순위 순 5~10개
- 우선순위: 보안·정보 노출 > 업데이트하면 동작이 바뀌는 것 > 반복 차단·실패를 줄이는 것 > 정리

## 산출물

`~/.dotfiles/.claude/plans/cc-weekly-review-<MMDD>.md`

```
# Claude Code 설정 주간 점검 — <날짜> (대상 <시작>~<끝>)
확인한 최신 버전: <x.y.z> · 설치본: <x.y.z>

## 결론            (2~3줄)
## 0. 지난 제안 반영  (① 표, 첫 실행이면 생략)
## 1. 지난 7일 변경   (묶음 표 + 미커밋)
## 2. 효과 측정       (③ 표 + 남은 패턴)
## 3. 공식 새 기능    (버전 | 내용 | 지금 설정과의 관계)
## 4. 제안            (⑤ 표)
## 확인 못 한 것
check: ...         (research check 줄)
```

- 보고는 결론 3줄 + 제안 상위 3개 + 산출물 경로. 제안 채택은 받는 쪽(orchestrator·사용자)이 정한다

## 주기 실행 (launchd)

```
launchd 월 10:00 ─▶ scripts/run.sh ─▶ ~/.local/bin/claude -p "/cc-weekly-review …" (cwd ~/.dotfiles)
                                  ─▶ 산출물 .claude/plans/cc-weekly-review-<MMDD>.md
                                  ─▶ 한 줄 .claude/plans/cc-weekly-review-runs.log (orchestrator 가 읽고 보고)
```

- tmux pane·Claude.app 없이 돈다. Mac 이 잠들어 놓친 실행은 깨어난 뒤 1회 돈다 (launchd `StartCalendarInterval`)
- 같은 날 산출물이 있으면 `-<MMDD>-<HHMM>.md` 로 쓴다. 상한: 90분(`timeout`)·$20(`--max-budget-usd`)
- 로그 `~/.claude/state/cc-weekly-review/run.log`, 마지막 결과 JSON `last-run.json`
- 설치: plist 를 `~/Library/LaunchAgents/` 로 복사한 뒤 `launchctl bootstrap gui/501 ~/Library/LaunchAgents/local.personal.cc-weekly-review.plist`
- 수동 1회: `launchctl kickstart gui/501/local.personal.cc-weekly-review`
