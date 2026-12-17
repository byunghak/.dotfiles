# dotfiles

- **public repo**: 회사 정보(org·내부 도메인·버킷·namespace)는 커밋하지 말고 `~/.dotfiles-work` (로컬 private repo, claude 설정은 `~/.config/claude-private/settings.json`) 에 둘 것
- **codex 리뷰 생략**: github-ship Phase 4 의 codex 리뷰를 돌리지 않는다
- **PR 머지는 묻지 않음**: 이 저장소 PR 은 리뷰·검증 뒤 묻지 않고 바로 머지한다 (decision-table 의 "dotfiles 예외")
- **머지된 브랜치 삭제**: 머지된 PR 브랜치는 묻지 않고 원격·로컬 모두 지운다. 머지 안 된 브랜치는 그대로 물을 것
- **`~/.dotfiles` 는 늘 main**: 여러 세션이 쓰므로 checkout 은 최신 main 으로 두고, 브랜치 작업은 `git worktree add` 로 따로 연다
