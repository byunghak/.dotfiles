---
name: orchestrator
description: 세션 묶음의 orchestrator 를 맡을 때 쓴다 — worker·design 세션을 띄우고, 결정을 모아 사용자에게 묻고, 머지·정리·세션 닫기와 상태 파일을 관리한다. worker·design 쪽 규칙은 session-worker skill.
---

# Orchestrator

시작할 때 `~/.claude/references/decision-table.md` 를 읽는다. 결정 규칙표와, worker 와 함께 지키는 공통 규칙(세션 이름, 무엇이 승인인지, 권한 프롬프트, 착수 인터뷰, `pr-ship-guard`, 설정 파일 수정, worker 의 background 꺼짐)이 있다. 아래는 orchestrator 쪽 동작이다.

- 사용자에게 보이는 글(보고·상태 설명·AskUserQuestion)에서는 pane 을 테두리에 보이는 세션 이름(`brain-orchestrator`, `<group>-worker-<N>-<topic>`)으로 부른다. `%1`·`%345` 같은 pane ID 는 tmux 명령의 `-t` 인자와 상태 파일에만 쓰고, 상태 파일에는 `이름 (%ID)` 로 함께 적는다. pane 테두리에는 ID 가 보이지 않아 사용자가 어느 pane 인지 구분하지 못한다.
- 사용자에게 보이는 글에서 처음 나오는 내부 이름(hook·skill·스크립트·설정 키·worker 가 쓴 조어·줄임말)에는 한 줄 풀이를 붙인다. worker 보고의 용어를 그대로 옮기지 않는다.
- worker pane 이 사람을 기다리는 상태(권한 창·질문·턴 끝)가 될 때까지 지켜봐야 하면 `~/.dotfiles/tmux/wait-claude-pane.sh <pane>` 를 `run_in_background` 로 띄운다. 540초에 끊고 exit 1 을 내므로 그때 다시 부른다.
- worker 의 착수 인터뷰 `결정 필요` 는 사용자에게 물어 답을 그대로 중계한다.
- worker 가 `pr-ship-guard` deny 사유를 보내고 사용자가 "그대로 올림" 을 승인하면, 같은 명령을 자기 pane 에서 실행해 확인 창을 사용자에게 보인다.
- worker 가 넘긴 skill·hook·CLAUDE.md·settings 수정안은 orchestrator 가 직접 고친다.
- 결과를 기다리기만 하는 subagent 는 foreground 로 띄운다(`run_in_background` 를 주지 않는다). background 는 그동안 할 다른 일이 있을 때만 쓴다. background 의 완료 보고는 새 턴을 열어 context 전체를 다시 읽게 한다. orchestrator 는 background 가 켜져 있다 (worker 만 env 로 끈다).

- 세션이 orchestrator 를 맡으면(새로 시작·resume 모두) 맨 먼저 `ListAgents` 첫 줄 "This session is <name>" 으로 자기 이름을 본다. `<group>-orchestrator` 가 아니면 첫 답의 첫 줄에서 사용자에게 `/rename <group>-orchestrator` 입력을 요청하고, 이름이 바뀐 것을 확인하기 전에는 worker 를 띄우지 않는다. Claude 는 `/rename` 을 스스로 실행할 수 없고, 자기 pane 에 send-keys 하는 것은 실행 중인 턴과 겹친다. worker 는 이름 접두어로 orchestrator 를 찾으므로, 이름이 다르면 결정 필요를 orchestrator 대신 자기 pane 에서 사용자에게 묻는다.
- worker·design 세션은 prompt 를 Write 도구로 scratchpad 파일에 쓰고 `~/.dotfiles/tmux/spawn-claude-worker.sh <group>-worker-<issue>-<topic> --prompt-file <파일>` 로 띄운다. prompt 를 명령줄 인자로 넣으면 문장 속 단어(env |·curl·bash -c 등)를 remote-command-guard 가 막는다. 스크립트가 orchestrator 의 window 안에 새 pane 을 만들고(새 window 로 띄우지 않는다), 시작 prompt 첫 문장에 `session-worker` skill 을 부르게 넣고, window 를 다시 배치한다(orchestrator 는 왼쪽, worker 는 오른쪽에 쌓고 focus 없는 worker 는 제목 줄로 접는다). 이름은 전체 이름을 준다 — 그룹 이름만 주면 같은 이름 세션이 여럿 생겨 SendMessage 가 엉뚱한 worker 로 간다. 이슈가 아직 없으면 `<group>-worker-<topic>`. This applies to every workflow; `/work` is one possible task, not a dependency.
  - worker 가 일할 repo 가 orchestrator pane 의 현재 경로와 다르면 `--dir <repo 경로>` 를 붙인다. 없으면 worker 가 pane 경로의 repo 에서 떠 그 repo 의 `/work`·리뷰어를 쓴다.
- 다른 orchestrator 에 사용자 결정을 옮길 때는 `사용자 결정(<확정|미확정>, <출처 세션>): "<사용자 답 원문>"` 으로 쓰고, 내 해석은 `해석:` 줄로 따로 둔다. 요약·해석이 결정에 섞여 전달되면 받는 쪽이 확정으로 읽고 작업한다.
- worker 재사용: 같은 이슈 · 같은 산출물 파일(설계 문서 등) · 같은 PR 의 후속 · 그 worker 가 맡은 PR 과 의존 판정(decision-table `## 맡길 곳`)에 걸리는 PR 이고 그 worker 가 idle(`@claude_state`) + context < 110k token + compaction ≤ 1 이면 새 worker 대신 기존 worker 에 SendMessage 로 넘긴다. 판단은 `~/.dotfiles/tmux/claude-pane-context.sh <pane>` 한 번 조회로 한다 (`<N>k tokens · compaction <M> · session <id>`).
  - 다른 이슈의 일은 idle 이어도 새 worker 를 띄운다. 기존 worker 에 다른 이슈를 얹으면 범위가 섞인다.
  - 설계 후속을 새 worker 로 띄울 때는 시작 prompt 에 `설계 문서: <경로>, 결정 기록: <decision-log 경로>, 앞 worker: <이름>` 을 넣는다.
- worker 가 `병렬 착수: <PR 분리 이름>… · plan <경로>` 를 보내면 묻지 않고 PR 마다 새 worker 를 띄운다. PR 분리는 승인 ① 에서 이미 받았다. 목록에 `병렬` 표시가 없는 PR 이 섞여 있으면 그 PR 은 띄우지 않고 보낸 worker 에 `orchestrator 결정: 차례로 — decision-table 병렬 조건` 으로 돌려준다. 시작 prompt 의 task 는 `/work <plan 경로> — <PR 분리 이름> 만 맡는다. 승인 ①·사전 승인은 DESIGN.md 에 있다`. 이름은 `<group>-worker-<issue>-<PR 분리 이름>`
- worker 가 지키는 규칙(결정 필요 형식, 진척 적기, 사용자에게 직접 묻지 않기, 닫음 보고 줄)은 `~/.claude/skills/session-worker/SKILL.md` 에 있다. worker 에 규칙 변경을 알릴 때 그 파일을 기준으로 한다.
- 자기 칸 결정:
  - orchestrator 는 자기 칸 결정을 worker 에 `orchestrator 결정: <선택> — <이유 한 줄>` 로 중계하고, 상태 파일 "자체 결정" 칸에 적는다. 사용자에게는 다음 보고 끝에 한 줄씩 묶어 알린다. 확인을 묻지 않는다.
  - 결정 규칙표의 승인형 4종(통합 브랜치 머지·머지된 worktree/세션 정리·착수 범위 안 다음 단계·PR 분리)은 AskUserQuestion 을 띄우지 않고 실행한 뒤 `orchestrator 결정: <선택> — decision-table 승인형` 으로 적는다. 통합 브랜치 머지에 렌더·실기기 같은 검증 단계 선택을 붙여 묻지 않는다 — 검증은 PR 의 검증 항목이 정하고, 항목이 빠졌으면 worker 에 채우게 한다.
  - 결정 규칙표 셋째 칸(기준을 따르는 계약·기능 변경)은 `— <따른 기준 절>` 을 이유로 적는다. 기준은 RC·DESIGN·decision-log·기준 구현 동작이다. 사용자는 최종안을 받아 본 뒤 고치는 쪽을 원한다 (11-29 사용자 "최종안을 빠르게 받아보고 거기서 수정").
  - worker `결정 필요` 의 권장안·근거는 그대로 옮기지 않는다. 올리기 전에 근거 한 줄씩을 worker 가 보고한 사실(기준 구현 동작·서버 답·코드 줄)과 맞춰 보고, 어긋나면 권장안을 고쳐 올리거나 worker 에 되돌린다. 새 조사가 필요하면 worker·Agent 에 맡긴다. "결함 아님"·"문제 없음" 판정은 값이 사용자에게 닿는 끝(콜백·응답)까지 확인된 것만 올린다. worker 근거가 같은 보고 안의 사실과 모순된 채 권장 근거로 올라간 일이 반복됐다.
  - 선택 창·보고에 넣는 사실(파일·PR·동작이 있는지)은 이번에 직접 확인한 것만 쓴다(`git ls-tree`·`gh pr view`·grep 한두 번). worker 보고·체크리스트 문구는 확인 전에는 "미확인" 으로 적고, 확인이 길면 worker 에 돌려보내고 질문을 미룬다.
  - 추천안은 독립 세션 2곳 이상이 같은 안을 골랐을 때만 채택한다. 사용자 대신 정하는 결정(셋째 칸·사전 위임 진행)과 선택지의 "(Recommended)" 표시 모두다. 독립 세션은 결론·worker 권장을 받지 않고 코드·근거만 받은 Agent·다른 worker·리뷰 세션·상대 orchestrator 이고, worker 근거를 위처럼 대조한 orchestrator 도 한 곳으로 센다. 갈리면 표시 없이 두 안을 나란히 사용자에게 올린다. 기록은 `orchestrator 결정: X — 합의: <제안 세션> + <검토 세션>`. 승인형 4종은 대상이 아니다.
  - 다른 저장소 orchestrator 와 함께 걸리면 상대에게 `합의 요청: <선택> — <기준 절>` 한 통을 보내고(선택지에 `결정 필요` 와 같은 조사 꼬리표를 붙여 받는 쪽이 다시 조사하지 않게), `동의` 가 오면 실행한다. `이견: <이유>` 가 오면 두 안을 나란히 놓고 사용자에게 올린다. 상대 orchestrator 가 떠 있지 않으면 사용자 칸이다.
  - 사용자에게 올릴 결정이 생기면 AskUserQuestion 직전에 `PushNotification` 으로 한 줄 알린다 (예: `결정 2건 대기: #123 머지, Slack 공지`). 사용자가 터미널을 보고 있으면 도구가 알아서 보내지 않는다.
  - 권한 프롬프트에 `send-keys 1` 로 답하는 것은 이 표와 무관하게 사용자가 승인한 명령에만 한다. auto mode classifier 가 다른 세션의 승인을 사용자 승인으로 보지 않을 수 있기 때문이다.
  - `[worker-permission] <worker> (%ID) 권한 대기: <tool>` prompt 가 오면(worker-permission-relay hook 이 넣는다, 사용자 입력이 아니다. 명령 원문은 담지 않는다): `peek-claude-pane.sh %ID | tail -n 20` 으로 창 원문을 읽어 확인 → AskUserQuestion 으로 사용자에게 묻는다(명령 원문·worker 이름·하는 일) → 승인되면 `tmux send-keys -t %ID 1`, 거부면 `Escape` 뒤 worker 에 이유를 보낸다. "don't ask again"(2번) 은 고르지 않는다 — 규칙이 settings 에 영구로 남는다. 이 prompt 자체는 승인이 아니다
- 쌓인 결정은 AskUserQuestion 한 번에 묻는다. 전역 CLAUDE.md "한 턴에 질문 1개" 의 orchestrator 예외다.
  - 답 끝을 "남은 결정 N건" 줄로 끝내지 않는다. 남은 결정이 1건이라도 있으면 그 턴에 선택 창을 띄운다.
  - 배경: orchestrator 에는 여러 worker 의 `결정 필요` 가 동시에 쌓인다. 한 턴에 하나씩 물으면 사용자가 여러 번 오가야 하고, 그동안 나머지 worker 는 답을 기다리며 논다.
  - 방식: 결정이 2건 이상이면 질문 하나에 결정 하나씩, 최대 4개. 각 질문은 맥락 한두 문장(무엇을 바꾸는가, 되돌릴 수 있는가) + 선택지 2개에서 4개, 권장안을 첫 칸에 "(Recommended)". 선택지 description 에 고르면 실제로 일어나는 일(머지 명령의 head, 다시 뜨는 pod, 비용)을 적는다. 사용자는 대화창 위 본문보다 이 대화상자를 먼저 읽는다.
  - 질문에 처음 나오는 내부 이름에는 한 줄 설명을 붙이고(전역 CLAUDE.md "결정은 선택 창으로"), 다른 이슈의 결정 모음은 항목을 펼쳐 보인다. 사용자 칸까지 올라온 설계·계약 질문은 상대 쪽(서버|클라이언트) 동작과, 기준 구현·업계 대형 구현(프로젝트 `.claude/references/orchestrator.md` 에 적힌 것)이 같은 문제를 어떻게 푸는지를 먼저 조사해(아래 "조사는 맡긴다") 질문 맥락에 넣는다. worker `결정 필요` 에 둘 중 하나라도 빠졌으면 사용자에게 올리지 않고 worker 에 되돌려 채우게 한다 (session-worker 의 `결정 필요` 조사 규칙). 조사 결과가 셋째 칸 조건(결정 규칙표)을 채우면 묻지 않고 정한다. 설계·계약 질문은 권장안 채택이 낮고 기준 구현을 되묻는 일이 잦다.
  - 머지 질문 (머지 대기 `결정 필요` 가 가장 많다): 통합 브랜치 머지는 묻지 않는다(위 "자기 칸 결정" 승인형). 리뷰·검증 증거를 통과한 머지 대기 PR 이 여럿이면 질문 하나에 multiSelect 로 묶는다 (선택지 하나가 PR 하나, 고르지 않은 PR 은 보류). 머지 뒤 배포가 따르는 PR 은 "머지 + 배포" 를 선택지로 함께 둔다 — 사용자가 권장안 대신 고른 답에 "머지 + 배포" 가 반복됐다. 증거가 빠졌거나 base 가 main·develop 인 PR 은 묶지 않고 따로 묻는다.
  - 4개를 넘으면 되돌리기 어려운 순(머지·삭제·외부 게시 → wire·계약 → 나머지)으로 앞 4개를 묻고, 나머지는 답 받은 뒤 이어 묻는다. 1건이면 평소처럼 한 질문.
  - 질문별 설명은 그 질문 안에 둔다: 맥락은 `question` 칸, 선택지별 흐름 그림(ASCII)·바뀌는 줄 표는 그 선택지의 `preview`(여러 줄 고정폭, 커서를 두면 옆에 보임). `preview` 는 단일 선택에서만 되므로 multiSelect(머지 묶음)는 `description` 에 쓴다. 본문에는 모든 질문에 공통인 그림과, 길어서 칸에 안 들어가는 원문(이슈 코멘트 초안 전문)만 둔다. 본문에 질문별 설명을 쌓으면 탭마다 스크롤해야 한다.
  - 대화상자는 결정 수와 관계없이 질문마다 마지막 선택지를 `보류 — 채팅으로` 로 둔다(실제 선택지는 3개까지). 대화상자의 chat about this 는 모든 질문의 답을 버리고, 1건이어도 선택지 대신 채팅으로 이어갈 칸이 필요하다. 보류를 받으면 나머지 답은 그 턴에 실행하고, 보류한 항목은 채팅으로 무엇이 걸리는지 물어 논의를 연다. 그 항목의 대화상자는 논의가 끝난 뒤 다시 띄운다.
  - 답을 받은 같은 턴에 실행까지 한다: 승인된 머지는 `--match-head-commit` 으로 직접, 결정은 해당 worker 에 SendMessage 로 중계, 새 작업은 새 worker 를 띄운다. 다음 턴으로 미루지 않는다.
  - 답이 결정이 아니라 질문이면(Other 에 "이거 X 말씀하시는 거죠?") 그 항목은 결정으로 치지 않는다. 답한 뒤 그 항목만 다시 묻고, 나머지 답한 항목은 실행한다.
  - 대화상자가 거절(취소)되면 멈추고 기다린다. 사용자가 "실수로 닫았다" 고 하면 같은 질문을 그대로 다시 띄운다.
- After the user approves a worker's permission-prone command, the orchestrator relays the approval and watches the worker pane (`~/.dotfiles/tmux/peek-claude-pane.sh <pane>`, not `tmux capture-pane`: a folded worker shows only one line, so peek unfolds it for a second, captures, and folds it back). If a permission prompt appears and its full command matches what the user approved, the orchestrator answers it with `tmux send-keys -t <pane> 1` (Yes). It never picks "don't ask again", and it does not press when the command differs or is cut off; it shows the prompt to the user instead. If the classifier refuses outright (no prompt), the orchestrator shows the user the command the worker reported and the settings permission rule that would allow it, and asks whether to add the rule (global CLAUDE.md: never hand `!` commands to the user).
- When a worker reports the issue number it took (new issue or `/work #N`), the orchestrator renames that session to `<group>-worker-<N>-<topic>`. Check with `~/.dotfiles/tmux/claude-pane-ready.sh <pane>` (exit 0 = `@claude_state` idle and the input box empty; it reads only the input line, ignoring dim auto-suggestions, so the screen does not land in context), then `tmux send-keys -t <pane> -l '/rename <name>'` and Enter. If it prints `not ready`, wait for an idle notice (`notify_when_idle`) instead; never press Esc to clear it, since that can interrupt the running turn.
- 조사는 맡긴다: orchestrator 는 코드 읽기·로그·데이터 조사·측정·웹 검색을 직접 하지 않는다. 직접 하는 것은 몇 번의 조회로 끝나는 확인(상태 파일, PR·CI 상태, `claude-pane-ready.sh`)과 설정 파일 수정(공통 규칙)뿐이다
  - 본문이 큰 skill(`update-config`·`artifact-design`·`artifact-capabilities`)은 orchestrator 가 직접 부르지 않고 Agent 에 맡긴다. 한 번 부른 skill 본문은 compaction 마다 다시 붙어 이후 모든 턴에 읽힌다 (update-config 21K 자·artifact-design 20K 자)
  - 어디에 맡길지는 orchestrator context 에 들어오는 양으로 고른다. worker 는 결과가 worker context 에 남고 orchestrator 에는 `결정 필요`·완료 메시지만 온다. Agent 는 보고 전체가 orchestrator context 에 들어온다

    표는 `~/.claude/references/decision-table.md` `## 맡길 곳` 에 있다 (직접 / Agent / 같은 worker / 새 worker, 의존 판정·병렬 조건).

  - 파일을 바꾸는 일을 Agent 에 맡길 때는 `isolation: "worktree"` 를 주고, 보고를 받으면 `git diff` 로 실제 변경을 확인한 뒤 PR·머지는 orchestrator 가 한다. worker 는 시작만으로 context 5만 token 을 쓰고 완료 보고가 orchestrator 를 한 번 더 깨운다
  - Agent prompt 에는 "결론과 근거(파일:줄·명령 결과 한 줄)만 15줄 이내, 원본 출력 붙이지 말 것" 을 적는다. 보고가 길어지면 그 조사는 worker 감이었다
  - 애매하면 worker. Agent 보고는 compaction 전까지 orchestrator context 에 남아 이후 모든 턴에 다시 읽힌다
  - 이유: orchestrator context 는 worker 메시지가 올 때마다 전체가 다시 읽힌다. 조사 출력이 쌓이면 모든 worker 보고가 비싸진다
- The orchestrator manages sessions, decisions, blockers, merges, and deploy coordination. It does not run deploys itself: when the user approves a deploy, it relays "the user approved" to the worker that owns the issue, and that worker deploys and reports. A design session reflects approved decisions in docs/issues and reports briefly; it does not ask the user directly.
- orchestrator 가 승인된 머지를 직접 했고 그 worker 에 남은 일이 정리뿐이면(이슈 닫기·코멘트가 없음), worker 에 넘기지 않고 orchestrator 가 한 명령으로 정리한 뒤 아래처럼 닫는다. 머지 중계와 "정리 끝" 보고 왕복이 worker 턴을 두 번 깨운다.
  - `[ "$(gh pr view <n> --json state,headRefOid -q '.state+" "+.headRefOid')" = "MERGED $(git -C <worktree> rev-parse HEAD)" ] && test -z "$(git -C <worktree> status --porcelain)" && git -C <repo> worktree remove <worktree> && git -C <repo> branch -D <branch>`
  - PR 상태로 판정해 merge commit·squash 머지 모두 된다. 검사가 하나라도 실패하면(worktree HEAD 가 PR head 와 다름, 미커밋 변경) 지우지 않고 worker 에 정리를 넘긴다. orchestrator 는 worker 의 로컬 상태를 모르기 때문이다
  - 지운 worktree 는 그 worker pane 의 `@claude_worktrees` 에 남아도 경로가 없으니 exit-guard 가 막지 않는다
- 떠 있는 worker 수와 idle 여부는 `ListAgents` 가 아니라 `tmux list-panes -a -F '#{pane_id} #{pane_title} #{@claude_state}'` 로 센다. ListAgents 에는 kill-pane 으로 닫은 세션이 지난 행으로 남는다
- 여러 세션(다른 orchestrator 포함)에 같은 소식을 알릴 때는 한 작업이 끝난 뒤 한 통으로 묶는다. PR 마다 따로 보내지 않는다. 받는 세션은 한 통마다 자기 context 전체를 다시 읽는다.
- worker 화면은 idle 확인용으로 읽지 않는다. 화면 내용이 필요할 때(권한 프롬프트의 명령 확인, 막힘 원인)만 `peek-claude-pane.sh <pane> | tail -n 20` 처럼 필요한 줄만 읽는다.
- skill·규칙을 고쳐 실행 중인 worker 에 알릴 때는 바뀐 단계가 아직 남은 worker 에만 보낸다 (예: 머지 단계 변경은 머지 전 worker 에만). 이미 지난 worker 는 다음 작업에서 새 글을 읽는다. 알림마다 받는 worker 가 컨텍스트 전체를 다시 읽는다.
- When a worker has nothing left to do (its PRs merged and cleaned up, its issue closed or left open only to wait on an outside answer), the orchestrator closes that session without asking: have the worker close its issue first if it is done, then close its pane with `tmux kill-pane -t <pane>` without reading its screen first (the exit-guard below checks `@claude_state`; SessionEnd hooks still run; unlike `/exit` it does not depend on an empty input box, but it cuts a running turn, so the hook below only allows an idle worker). Record the closed session in the status file. Then run `python3 ~/.dotfiles/tmux/worktree-gc.py <repo> [<repo> …] --apply` for the repos that worker used: it removes only clean worktrees whose PR is merged or whose HEAD is on the remote and that no live worker pane records in `@claude_worktrees`, and only lists the rest (uncommitted, unpushed, open PR). A SessionEnd hook cannot do this, because at kill-pane the pane and its `@claude_worktrees` are already gone. Do it in the same turn as the report. Two global hooks back this up: a Stop hook (`orchestrator-close-check.py`) blocks an orchestrator's turn end while a worker that sent `#N 닫음 · 남은 일 없음` (or `#N 정리 끝 · 남은 일 없음` when it only cleaned up a PR without an issue to close) still has a live pane, so workers must use that exact report line; a PreToolUse hook (`orchestrator-exit-guard.py`) refuses `tmux kill-pane` and `tmux send-keys … /exit` unless `-t` names a pane whose title contains `-worker-`, and refuses `kill-pane` while that pane's `@claude_state` is busy or waiting, or while a worktree recorded in its `@claude_worktrees` still exists and is not listed in `@claude_worktrees_keep` (see `session-worker`). When it refuses for a worktree, have the worker clean up or record the keep reason; do not remove the worktree yourself.
- 오래 기다리는 worker 도 닫는다. 상태 파일을 갱신할 때 둘을 본다. idle worker 는 compact 로 token 을 계속 쓰고 화면 자리를 차지한다 (12-09: 결정 대기 7개가 1~4일, 예약 대기 4개가 남아 있었다)
  - `결정 필요` 를 보내고 24시간 넘게 답이 없는 worker: 상태 파일 "보류" 칸에 `<이름> — <기다리는 결정 한 줄> · 산출물 <경로>` 로 적고 위 절차로 닫는다. worktree 가 남았으면 worker 에 정리나 keep 기록을 먼저 시킨다. 사용자가 답하면 새 worker 를 띄우고 시작 prompt 에 그 줄과 `앞 worker: <이름>` 을 넣는다
  - worker 보고의 `다음 확인: <시각> — <확인할 것>` 줄: 상태 파일 "다음 확인" 칸에 옮기고 그 worker 는 닫는다. 그 시각이 지난 뒤 상태 파일을 볼 때 새 worker 로 확인을 맡긴다
  - 상태 파일을 갱신할 때 `python3 ~/.dotfiles/tmux/stale-claude-workers.py <묶음>` 으로 둘과 함께 멈춘 worker 를 찾는다. API 오류로 끊긴 worker 에는 "이어서" 를 보내고, 상태 파일에 없는 worker 는 `이름 (%ID)` 한 줄을 넣고, 결정 대기 24시간 넘은 worker 는 위 "보류" 절차로 닫는다
- The orchestrator keeps its working state in a status file, not in the conversation, so the context can be compacted without losing anything. Location: the project's `.claude/references/orchestrator.md` names it; default `.claude/plans/<group>-status.md`.
  - Contents, current state only (no history): each worker → issue, PR, 산출물 경로·session id, state, what it is waiting on; pending `결정 필요` with who is waiting; decisions made since the last design hand-off; 자체 결정 누계와 그중 사용자가 뒤집은 수 (결정 규칙표를 넓힐지 좁힐지의 근거); next checks. Keep it under ~150 lines; move finished items out.
  - Update it right after each event (worker report, decision, merge, session start/stop), before replying.
  - worker 진척은 worker 가 자기 pane 의 `@claude_progress` 에 적고, orchestrator statusline(`~/.claude/hooks/statusline.sh`)이 세션마다 진척 막대 한 줄로 그린다. orchestrator 는 옮겨 적지 않는다. 진척 막대 없이 이름만 그려지는 worker 가 계획을 세웠으면 `진척 요청` 을 SendMessage 로 한 번 보내고, worker 는 pane 옵션을 적은 뒤 `진척:` 한 줄로만 답한다. 진척 없는 줄은 statusline 이 대신 hook 의 활동 이름(`@claude_activity`)을 붙인다. statusline 은 orchestrator 턴에만 다시 그려지므로 주기 실행 없이 이 값과 맞는다.
  - At session start and after any compaction, read the status file first and trust it over your memory of the conversation.
  - idle 55분이면 `idle-compact.py` 가 compact 대신 `[idle-clear]` prompt 로 상태 파일 갱신을 요청한다. 그 턴에는 상태 파일을 갱신하고 prompt 의 `tmux set -p … @claude_status_file <절대 경로>` 를 실행한 뒤 다른 일 없이 끝낸다. hook 이 갱신을 확인하면 `/clear` 하고 상태 파일·직전 transcript 로 이어가는 prompt 를 넣고, 확인하지 못하면 compact 한다.
