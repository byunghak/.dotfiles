#!/bin/bash
# PostToolUse hook: LazyVim conform.nvim과 동일한 formatter 적용
# Mason 바이너리를 우선 사용

# Mason 경로를 PATH 앞에 추가하여 우선 탐색
export PATH="$HOME/.local/share/nvim/mason/bin:$PATH"

FILE_PATH=$(jq -r '.tool_input.file_path // empty')
[ -z "$FILE_PATH" ] || [ ! -f "$FILE_PATH" ] && exit 0

# 파일 위 폴더에서 biome.json 을 찾는다 — 있으면 그 repo 는 prettier 대신 biome 이 포맷 기준이다
find_biome_dir() {
	local dir
	# .. 와 symlink 를 푼 실제 경로로 올라간다 — 아래 ~/work 검사를 경로 문자열로 우회하지 못하게
	dir=$(cd "$(dirname "$FILE_PATH")" && pwd -P) || return
	while [ "$dir" != "/" ]; do
		[ -f "$dir/biome.json" ] && {
			echo "$dir"
			return
		}
		[ -e "$dir/.git" ] && return
		dir=$(dirname "$dir")
	done
}

case "$FILE_PATH" in
*.js | *.jsx | *.ts | *.tsx | *.json | *.jsonc | *.css)
	BIOME_DIR=$(find_biome_dir)
	WORK_DIR=$(cd "$HOME/work" 2>/dev/null && pwd -P)
	if [ -z "$BIOME_DIR" ]; then
		prettier --write "$FILE_PATH" 2>/dev/null
	# repo 의 node_modules 바이너리는 내 작업 폴더(~/work) 아래에서만 실행한다 — 받은 repo 의 실행 파일이 돌지 않게
	elif [ -n "$WORK_DIR" ] && [[ "$BIOME_DIR" == "$WORK_DIR/"* ]] && [ -x "$BIOME_DIR/node_modules/.bin/biome" ]; then
		# 설정 탐색이 cwd 기준이라 biome.json 폴더에서 실행한다 (repo 의 fmt.sh 와 같은 biome format)
		(cd "$BIOME_DIR" && ./node_modules/.bin/biome format --write --no-errors-on-unmatched "$FILE_PATH" >/dev/null 2>&1)
	fi
	;;
*.scss | *.html | *.yaml | *.yml | *.md | *.mdx | *.graphql)
	prettier --write "$FILE_PATH" 2>/dev/null
	;;
*.tf | *.tfvars)
	terraform fmt "$FILE_PATH" >/dev/null 2>&1
	;;
*.lua)
	stylua "$FILE_PATH" 2>/dev/null
	;;
*.go)
	gofmt -w "$FILE_PATH" 2>/dev/null
	;;
*.java)
	google-java-format --replace "$FILE_PATH" 2>/dev/null
	;;
*.py)
	# repo 의 scripts/fmt.sh 가 RUFF_VERSION 을 고정하면 CI 와 같은 버전으로 포맷한다
	REPO_ROOT=$(git -C "$(dirname "$FILE_PATH")" rev-parse --show-toplevel 2>/dev/null)
	RUFF_PIN=$([ -n "$REPO_ROOT" ] && sed -n 's/^RUFF_VERSION="\([0-9.]*\)".*/\1/p' "$REPO_ROOT/scripts/fmt.sh" 2>/dev/null | head -n 1)
	if [ -n "$RUFF_PIN" ]; then
		uvx "ruff@$RUFF_PIN" format "$FILE_PATH" 2>/dev/null
	else
		ruff format "$FILE_PATH" 2>/dev/null
	fi
	;;
*.rs)
	rustfmt "$FILE_PATH" 2>/dev/null
	;;
*.c | *.cpp | *.h | *.hpp)
	clang-format -i "$FILE_PATH" 2>/dev/null
	;;
*.kt | *.kts)
	ktlint --format "$FILE_PATH" 2>/dev/null
	;;
*.toml)
	taplo fmt "$FILE_PATH" 2>/dev/null
	;;
*.sh | *.bash | *.zsh)
	shfmt -w "$FILE_PATH" 2>/dev/null
	;;
esac

exit 0
