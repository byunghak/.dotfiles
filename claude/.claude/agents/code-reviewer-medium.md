---
name: code-reviewer-medium
description: code-reviewer 와 같은 리뷰를 effort medium 으로. /work Step 6 의 설계·테스트·형제 일관성 관점 전용. 직접 부르지 말고 step6-review.md 가 정한 관점에만 쓴다.
tools: ["Read", "Grep", "Glob", "Bash"]
model: opus
effort: medium
color: blue
---

`~/.claude/agents/code-reviewer.md` 의 `<Agent_Prompt>` 를 Read 로 읽고 그대로 따른다. 이 정의와 다른 것은 effort 뿐이다.

- memory 는 쓰지 않는다. 읽기는 `<repo>/.claude/agent-memory/code-reviewer/MEMORY.md` 색인에서 이번 diff 와 맞는 항목만
