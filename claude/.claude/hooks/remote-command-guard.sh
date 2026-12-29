#!/bin/bash
# Remote Command Guard - PreToolUse Hook
# Bash 실행 전 위험 명령 7개 카테고리를 검사하여 차단
#
# Hook trigger: PreToolUse, matcher: Bash
# Exit codes: 0 = 허용, 2 = 차단
#
# 차단 범주:
#   1. 파괴적 삭제 (rm -rf /, rm -rf ~, rm -rf *)
#   2. 환경변수/시크릿 유출 (env, printenv, echo $SECRET 등)
#   3. 경로 순회 (/etc/passwd, /etc/shadow 등)
#   4. 외부 통신 (curl, wget, nc, ncat 등)
#   5. 권한 변경 (chmod 777, chown, mount 등)
#   6. 프로세스 종료 (kill -9, pkill 등)
#   7. 명령 주입 (eval, exec 등)

# stdin에서 JSON 읽기
INPUT=$(cat)

# 명령어 추출. 파싱 실패·python3 없음은 막는다 (fail-closed): 검사하지 못한 명령을 통과시키지 않는다
if ! command -v python3 &>/dev/null; then
	echo "BLOCKED: remote-command-guard cannot inspect the command (python3 not found)" >&2
	exit 2
fi
if ! COMMAND=$(printf '%s' "$INPUT" | python3 -c '
import sys, json
data = json.load(sys.stdin)
print(data.get("tool_input", {}).get("command", ""))
' 2>/dev/null); then
	echo "BLOCKED: remote-command-guard cannot parse the hook input JSON" >&2
	exit 2
fi

if [[ -z "$COMMAND" ]]; then
	exit 0
fi

# 환경변수로 명령어 전달 → Python 검사 로직
export _GUARD_CMD="$COMMAND"
export _HOOK_LIB="${0%/*}/lib"
python3 <<'GUARD_SCRIPT'
import ipaddress
import json
import os
import sys
import re

sys.path.insert(0, os.environ.get("_HOOK_LIB", ""))
try:
    from shell_unwrap import strip_bin_dirs
except ImportError as error:
    print(f"BLOCKED: remote-command-guard cannot load hooks/lib/shell_unwrap.py ({error})", file=sys.stderr)
    sys.exit(2)

command = os.environ.get("_GUARD_CMD", "")
if not command:
    sys.exit(0)


QUOTED_HEREDOC = re.compile(r"<<-?\s*(['\"]|\\)(\w+)['\"]?([^\n]*)\n(.*?)(?:\n[ \t]*\2[ \t]*(?=\n|$)|$)", re.S)


def strip_quoted_heredocs(text):
    """따옴표 heredoc(<<'EOF', <<"EOF", <<\\EOF) 본문을 지운다.

    따옴표 heredoc 은 $( · ` 치환이 일어나지 않는 데이터라, python 코드의 set( · 문서 속 `env` · pkill 이란
    단어에 막히던 오탐을 없앤다. 본문을 셸 명령으로 실행하는 경우(셸·source·eval·exec, 그리고 받은 입력을
    다시 셸에 넘기는 xargs·parallel·su·ssh·docker·kubectl 로 넘김)는 그대로 둔다.
    python·node 같은 인터프리터 본문은 지운다 — urllib 처럼 셸 없이 나가는 경로는 이 hook 이 원래 못 막고,
    본문을 검사하면 set( 같은 오탐이 돌아온다 (11-03 사용자 결정).
    """
    def replace(found):
        line_start = text.rfind("\n", 0, found.start()) + 1
        launcher = text[line_start:found.start()] + found.group(3)
        shell_launchers = r"\b(?:ba|z|da|k|fi)?sh\b|\bsource\b|\beval\b|\bexec\b|\bxargs\b|\bparallel\b|\bsu\b|\bssh\b|\bdocker\b|\bkubectl\b"
        if re.search(shell_launchers, launcher):
            return found.group(0)
        return found.group(0)[: found.start(4) - found.start()] + "\n" + found.group(2)

    return QUOTED_HEREDOC.sub(replace, text)


DATA_ONLY_COMMAND = re.compile(
    r"\s*(?:git\s+(?:commit|tag)|gh\s+(?:pr|issue)\s+(?:create|edit|comment)|grep|rg|echo|printf)\b"
)
QUOTED_ARG = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")


def split_pieces(text):
    """따옴표 밖의 ; & | ( ) 줄바꿈에서 나눈 조각과 구분자를 순서대로 돌려준다. 이어 붙이면 원문이다."""
    pieces, current, quote, index = [], [], None, 0
    while index < len(text):
        char = text[index]
        if char == "\\" and quote != "'" and index + 1 < len(text):
            current.append(text[index:index + 2])
            index += 2
            continue
        if quote:
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        elif char in ";&|()\n":
            pieces.append("".join(current))
            pieces.append(char)
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    pieces.append("".join(current))
    return pieces


def strip_data_args(text):
    """데이터만 받는 명령(git commit·gh pr create·grep·echo 등)의 따옴표 인자를 지운다.

    커밋 메시지·PR 제목·검색어 안의 `| bash`·`/etc/passwd` 같은 글자가 문자열 전체 검사에 걸리는 오탐을 없앤다.
    bash -c·ssh·eval 처럼 인자를 실행하는 명령은 대상이 아니라 그대로 둔다. 큰따옴표 안의 $( 와 ` 는 실행되므로 지우지 않는다.
    """
    def strip_piece(piece):
        if not DATA_ONLY_COMMAND.match(piece):
            return piece
        return QUOTED_ARG.sub(lambda found: found.group(0) if re.search(r"\$\(|`", found.group(0)) and found.group(0)[0] == '"' else '""', piece)

    return "".join(strip_piece(piece) for piece in split_pieces(text))


def strip_literal_backticks(text):
    """bq 명령 조각에서 치환이 일어나지 않는 backtick(작은따옴표 안, \\` )을 지운다. SQL 표 이름을 감싼 backtick 이다.

    다른 명령은 받은 문자열을 셸로 실행할 수 있어(trap·tmux send-keys) 그대로 둔다. heredoc·주석·$'…' 가 있으면
    그 안의 ' 때문에 따옴표 짝을 믿을 수 없어 원문을 돌려준다.
    """
    if re.search(r"<<|(?:^|\s)#|\$'", text):
        return text
    return "".join(
        without_unexpanded_backticks(piece) if re.match(r"\s*bq\s", piece) else piece for piece in split_pieces(text)
    )


def without_unexpanded_backticks(text):
    """작은따옴표 안의 backtick 과 \\` 를 뺀 문자열. 따옴표 짝이 맞지 않으면 원문을 돌려준다."""
    kept, quote, index = [], None, 0
    while index < len(text):
        char = text[index]
        if char == "\\" and quote != "'" and index + 1 < len(text):
            if text[index + 1] != "`":
                kept.append(text[index:index + 2])
            index += 2
            continue
        if quote:
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        if char != "`" or quote != "'":
            kept.append(char)
        index += 1
    return text if quote else "".join(kept)


def split_scratchpad_script_bodies(text):
    """scratchpad 파일에 쓰는 따옴표 heredoc(cat > <scratchpad>/x.sh <<'EOF') 본문을 떼어 (본문을 지운 명령, 본문 목록) 으로 돌려준다.

    본문은 파일에 쓰는 데이터라 이 명령에서 실행되지 않는다. 외부 통신 검사만 이 본문의 curl 을 경고로 낮추고,
    다른 검사는 본문까지 그대로 본다. heredoc 출력을 파이프로 넘기면(tee … | bash) 본문이 실행되므로 떼지 않는다.
    """
    bodies = []

    def replace(found):
        line_start = text.rfind("\n", 0, found.start()) + 1
        before = re.split(r"[;&|]", text[line_start:found.start()])[-1]
        after = re.split(r"[;&]", found.group(3))[0]
        if "|" in after:
            return found.group(0)
        writer = re.fullmatch(r"\s*(?:cat\s*>>?|tee(?:\s+-a)?)\s*(\S+)\s*", before + " " + after)
        if not writer or not is_scratchpad_file(writer.group(1), text[:found.start()]):
            return found.group(0)
        bodies.append(found.group(4))
        return found.group(0)[: found.start(4) - found.start()] + "\n" + found.group(2)

    return QUOTED_HEREDOC.sub(replace, text), bodies


def is_scratchpad_file(target, preceding):
    """쓰기 대상이 세션 scratchpad 안의 파일이면 True. 앞에서 대입한 $VAR·${VAR} 하나는 값으로 바꿔 본다"""
    target = target.strip("'\"")
    variable = re.match(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?", target)
    if variable:
        values = re.findall(
            r"(?:^|[\s;&(])" + variable.group(1) + r"=(['\"]?)([^\s;&|'\"]+)\1", preceding
        )
        if not values:
            return False
        target = values[-1][1] + target[variable.end():]
    if ".." in target.split("/"):
        return False
    return bool(re.fullmatch(r"(?:/private)?/tmp/claude-\d+/[^/\s]+/[^/\s]+/scratchpad/(?:[^/\s]+/)*[^/\s]+", target))


command = strip_quoted_heredocs(command)
# /usr/bin/curl·| /bin/bash 처럼 경로를 붙이면 명령 이름 패턴이 맞지 않던 우회를 막는다 (11-14 재현)
command = strip_bin_dirs(command)
command_outside_scratchpad_scripts, scratchpad_script_bodies = split_scratchpad_script_bodies(command)

# 명령어 정규화 (여러 공백 → 단일 공백)
cmd = re.sub(r'\s+', ' ', command.strip())
# 데이터 인자의 따옴표 안 글자는 문자열 전체 검사(cmd_lower)에서 뺀다
cmd_lower = re.sub(r'\s+', ' ', strip_data_args(command).strip()).lower()


def command_segments(text):
    """명령 위치(맨 앞, ; & | ( ) 뒤, 줄바꿈 뒤, $( 와 ` 안)에서 시작하는 조각을 돌려준다.

    명령 이름 패턴은 이 조각의 맨 앞에서만 맞춘다. 문자열 어디든 맞추면 커밋 메시지·PR 제목·따옴표 안의
    단어(nc, env, reboot 등)에도 막힌다. 따옴표 안의 ; | & 는 경계로 보지 않지만, $( 와 ` 는 따옴표 안에서도
    실행되므로 경계로 본다. heredoc 본문의 각 줄도 조각이 되므로 본문 줄이 명령 이름으로 시작하면 여전히 걸린다.
    """
    segments, current, quote, index = [], [], None, 0
    while index < len(text):
        char = text[index]
        if quote == "'":
            if char == "'":
                quote = None
            current.append(char)
            index += 1
            continue
        if char == "\\" and index + 1 < len(text):
            current.append(text[index:index + 2])
            index += 2
            continue
        if text.startswith("$(", index) or char == "`":
            segments.append("".join(current))
            current = []
            index += 2 if char == "$" else 1
            continue
        if quote == '"':
            if char == '"':
                quote = None
            current.append(char)
            index += 1
            continue
        if char in "'\"":
            quote = char
            current.append(char)
            index += 1
            continue
        if char in ";&|()\n":
            segments.append("".join(current))
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    segments.append("".join(current))
    # 명령 앞에 붙는 환경변수 대입·감싸는 명령은 건너뛰고 실제 명령 이름부터 보게 한다 (sudo 는 그 자체가 차단 대상이라 두지 않음)
    wrapper = re.compile(
        r'^\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+|rtk\s+|command\s+|nohup\s+|time\s+|doas\s+|exec\s+(?=[A-Za-z_/~.])'
        # 뒤에 실제 명령이 올 때만 감싸는 env 로 본다. 단독 env(환경변수 덤프)는 지우지 않아야 secret 패턴이 잡는다
        r'|env\s+(?:-\S+\s+)*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*(?=\S)'
        r'|timeout\s+(?:-\S+\s+)*\S+\s+|nice\s+(?:-n\s+\S+\s+|-\S+\s+)*|xargs\s+(?:-\S+\s+)*)*'
    )
    return [re.sub(r'\s+', ' ', wrapper.sub('', seg)).strip() for seg in segments if seg.strip()]


# python 의 set(...) 은 괄호에서 잘려 단독 set(환경변수 덤프)으로 보인다. 셸 명령 set 뒤에는 괄호가 붙지 않으므로 이름만 지운다
# 괄호는 남겨 안쪽 글자가 전처럼 별도 조각으로 검사되게 한다
segments = command_segments(re.sub(r'(?<!\\)\bset\(', '(', command))

# 다른 명령을 문자열로 받아 실행하는 구조가 있으면 조각 맨 앞만 봐서는 안쪽 명령을 놓친다
# (bash -c "curl …", find -exec rm …, eval, parallel, watch, su -c). 이때는 예전처럼 문자열 전체에서 맞춘다 — 오탐보다 우회가 더 나쁘다
launches_nested_command = bool(re.search(
    r'\b(?:ba|z|da|k|fi)?sh\s+(?:-\S+\s+)*-\S*c\b|\s-exec(?:dir)?\s|\beval\b|\bparallel\b|\bwatch\b|\bsu\b.*\s-c\b|\bxargs\b',
    command, re.IGNORECASE,
))


matched_pattern = None


def record_match(pat, text, matcher=re.search, flags=re.IGNORECASE):
    """맞으면 차단 메시지에 낼 '패턴 ← 맞은 부분' 을 남긴다 — 오탐을 고칠 때 어느 패턴이 걸었는지 바로 보려는 것"""
    global matched_pattern
    found = matcher(pat, text, flags)
    if found:
        matched_pattern = f"{pat} ← {found.group(0)[:80]!r}"
    return bool(found)


def runs_at_command(patterns):
    """패턴이 어느 조각의 맨 앞에서 맞으면 True. 안쪽 명령을 실행하는 구조가 있으면 문자열 전체에서 맞춘다"""
    if launches_nested_command:
        return any(record_match(pat, cmd) for pat in patterns)
    return any(record_match(pat, seg, re.match) for seg in segments for pat in patterns)


COMMAND_PREFIX_WORDS = {
    "env", "command", "exec", "nohup", "time", "doas", "sudo", "rtk", "nice", "xargs", "timeout",
    "!", "do", "then", "else", "elif", "{",
}


def is_command_position(text, position):
    """position 의 sh/bash 가 명령 자리(조각 처음, 또는 VAR=val·env·command 같은 접두 뒤)인지. 따옴표 안이면 안쪽 명령일 수 있어 True."""
    quote, start, index = None, 0, 0
    while index < position:
        char = text[index]
        if char == "\\" and quote != "'":
            index += 2
            continue
        if quote:
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        elif char in ";&|()`\n":
            start = index + 1
        index += 1
    if quote:
        return True
    return all(
        word in COMMAND_PREFIX_WORDS
        or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=\S*|-\S+|\d+[smhd]?", word)
        for word in text[start:position].split()
    )


def shell_c_runs_substitution(text):
    """sh -c 가 받는 인자 범위(따옴표 밖의 ; & | 줄바꿈 전까지)에 $( 나 ` 가 있으면 True.

    따옴표를 따라가므로 이어 붙인 인자('a'"$(id)")·-- ·$'…' 도 한 범위로 본다. 뒤에 오는 다른 명령의 $( 는 보지 않는다.
    """
    # macOS 는 대소문자를 가리지 않아 BASH 도 bash 로 실행된다
    for found in re.finditer(r"\b(?:ba|z|da|k)?sh\s+(?:-\S+\s+)*-\S*c\b", text, re.IGNORECASE):
        # grep 인자·wait-until.sh 인자처럼 명령 자리가 아닌 sh 는 실행하는 셸이 아니다
        if not is_command_position(text, found.start()):
            continue
        quote, index = None, found.end()
        while index < len(text):
            char = text[index]
            if text.startswith("$(", index) or char == "`":
                return True
            if char == "\\" and quote != "'":
                # 큰따옴표 안의 \$( 는 안쪽 셸에 $( 로 넘어가 실행된다
                if text.startswith("$(", index + 1):
                    return True
                index += 2
                continue
            if quote:
                if char == quote[-1]:
                    quote = None
            elif text.startswith("$'", index):
                # $'…' 안에서는 \' 가 따옴표를 닫지 않는다 — 위 escape 처리가 적용되게 ' 와 다른 값으로 둔다
                quote = "$'"
                index += 1
            elif char in "'\"":
                quote = char
            elif char in ";&|\n":
                break
            index += 1
    return False


blocked_reason = None
scratchpad_script_curls = []

# === 1. 파괴적 삭제 ===
destructive_patterns = [
    r'\brm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s',
    r'\brm\s+-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*\s',
    r'\brm\b.*\s+/$',
    r'\brm\b.*\s+/\s',
    r'\brm\b.*\s+~/?(\s|$)',
    r'\brm\b.*\s+\*(\s|$)',
    r'\bmkfs\b',
    r'\bdd\s+.*of=/dev/',
]
# fork bomb 은 ( ) | & 로 쪼개면 모양이 사라지므로 문자열 전체에서 본다
# ':' 는 단어 문자가 아니라 앞에 \b 를 두면 맨 앞의 ':' 에서 절대 맞지 않는다 (예전 패턴이 막지 못하던 이유)
fork_bomb_pattern = r':\s*\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;'
if runs_at_command(destructive_patterns) or record_match(fork_bomb_pattern, cmd_lower, flags=0):
    blocked_reason = "파괴적 삭제 명령 감지"

# === 2. 환경변수/시크릿 유출 ===
if not blocked_reason:
    secret_patterns = [
        r'\b(env|printenv|set)\s*$',
        r'\b(env|printenv|set)\s*\|',
        r'\becho\s+.*\$[A-Z_]*KEY\b',
        r'\becho\s+.*\$[A-Z_]*SECRET\b',
        r'\becho\s+.*\$[A-Z_]*TOKEN\b',
        r'\becho\s+.*\$[A-Z_]*PASSWORD\b',
        r'\becho\s+.*\$[A-Z_]*PASSWD\b',
        r'\becho\s+.*\$[A-Z_]*API\b',
        r'\becho\s+.*\$[A-Z_]*CREDENTIAL\b',
        r'\becho\s+.*\$(AWS_|OPENAI_|ANTHROPIC_|TELEGRAM_|GITHUB_|SUPABASE_)',
        # cat > x.env 는 파일에 쓰는 것이라 읽기가 아니다. .env.example 은 값이 없는 예시 파일이다
        r'\bcat\s+(?!>).*\.env\b(?!\.example(?:\s|$))',
        r'\bcat\s+.*\.netrc\b',
        r'\bcat\s+.*credentials\b',
        r'\bcat\s+.*/\.ssh/',
        r'\bexport\s+-p\s*$',
        r'\bexport\s+-p\s*\|',
    ]
    # 조각은 | 에서 끊기므로 "env | …" 는 조각 "env" 로 남는다 → \s*$ 패턴이 잡는다
    if runs_at_command(secret_patterns):
        blocked_reason = "시크릿/환경변수 유출 시도 감지"

# === 3. 경로 순회 ===
if not blocked_reason:
    path_traversal_patterns = [
        r'/etc/passwd',
        r'/etc/shadow',
        r'/etc/sudoers',
        r'/etc/master\.passwd',
        r'\.\./(\.\./)*(etc|proc|sys|dev)/',
        r'/proc/self/',
        r'/proc/\d+/',
        r'/sys/class/',
        # bash 의 /dev/tcp·/dev/udp 는 curl 없이 바로 외부 소켓을 연다
        r'/dev/(?:tcp|udp)/',
    ]
    for pat in path_traversal_patterns:
        if record_match(pat, cmd_lower, flags=0):
            blocked_reason = "민감 시스템 경로 접근 감지"
            break

# === 4. 외부 통신 ===
if not blocked_reason:
    network_patterns = [
        r'\bcurl(\s|$)',
        r'\bwget(\s|$)',
        r'\bnc(\s|$)',
        r'\bncat(\s|$)',
        r'\bnetcat(\s|$)',
        r'\btelnet(\s|$)',
        # colima ssh 는 로컬 VM 셸이다 (외부 접속 아님)
        r'(?<!colima )\bssh(\s|$)',
        r'\bscp(\s|$)',
        r'\brsync\s.*:',
        r'\bftp(\s|$)',
        r'\bsftp(\s|$)',
        r'\bsocat(\s|$)',
        r'\bpython3?\s+-m\s+http\.server',
        r'\bphp\s+-S\s',
        r'\bnpm\s+publish\b',
        r'\bnpx\s.*ngrok',
    ]
    local_hosts = {"localhost", "127.0.0.1", "0.0.0.0"}
    # 인증 API·패키지 받기처럼 WebFetch 로 못 바꾸는 공개 호스트. 접미사가 아니라 정확히 같은 호스트만 허용
    allowed_hosts = {
        "monitoring.googleapis.com",
        "storage.googleapis.com",
        "repo1.maven.org",
        "unity.applovin.com",
        "raw.githubusercontent.com",
    }
    private_networks = [ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]

    def is_local_host(host):
        """localhost 와 같이 사설 대역(10/8·172.16/12·192.168/16)의 IP 도 외부가 아니다. 도메인 이름은 IP 가 아니라 제외"""
        if host in local_hosts or host in allowed_hosts:
            return True
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return False
        return any(address in net for net in private_networks)

    def is_local_http_server(seg):
        """http.server 가 --bind/-b 로 로컬 주소에만 묶이면 True (bind 가 없으면 모든 인터페이스에 열린다)"""
        if not re.match(r'python3?\s+-m\s+http\.server\b', seg, re.IGNORECASE):
            return False
        binds = re.findall(r'(?:--bind|-b)[\s=]+(\S+)', seg)
        return bool(binds) and all(addr in ("127.0.0.1", "localhost") for addr in binds)

    def without_output_names(seg):
        """curl -o·--output 의 파일 이름을 뺀 문자열. `-o a.md` 의 a.md 를 호스트로 세지 않기 위해서다.

        바로 앞이 값을 받을 수 있는 옵션이면 -o 가 그 값일 수 있어(`-H -o evil.com`) 빼지 않는다.
        escape·변수·리다이렉트·glob 이 있으면 공백으로 나눈 결과가 셸의 인자와 달라 그대로 돌려준다.
        """
        if re.search(r'[\\$<>{}\[*?`]', seg):
            return seg
        no_value_option = r'-[fgkLsSv]+|--(?:fail|silent|show-error|location|compressed)'
        kept, previous, after_output = [], '', False
        for token in seg.split():
            if after_output and re.fullmatch(r'[A-Za-z0-9._-]+', token):
                previous, after_output = '', False
                continue
            can_be_option = not re.match(r'[\'"]*-', previous)
            after_output = bool(re.fullmatch(r'-[fgkLsSv]*o|--output', token)) and (
                can_be_option or bool(re.fullmatch(no_value_option, previous))
            )
            kept.append(token)
            previous = token
        return ' '.join(kept)

    def without_redirect_targets(seg):
        """`> a.json`·`2>> err.log` 를 뺀 문자열. 쓰는 파일 이름을 호스트로 세지 않기 위해서다.

        앞이 공백이 아니면(`\\>`·`'>'`) 리다이렉트가 아닐 수 있어 빼지 않는다.
        """
        return re.sub(r'(?<!\S)\d*>>?\s*[A-Za-z0-9._/-]+(?=\s|$)', '', seg)

    def is_local_curl(seg):
        """curl 이 가리키는 호스트가 전부 로컬일 때만 True (개발용 예외).

        문자열 어딘가에 localhost 가 있기만 하면 통과시키면 `curl https://evil/?x=localhost` 가 빠져나간다.
        scheme URL 의 호스트, scheme 없는 host[:port] 인자를 모두 모아 하나라도 로컬이 아니면 False.
        """
        if not re.match(r'curl(\s|$)', seg, re.IGNORECASE):
            return False
        url_hosts = re.findall(r'\b[a-z][a-z0-9+.-]*://(?:[^\s/@]*@)?([^\s/:?#]+)', seg, re.IGNORECASE)
        bare_hosts = [
            m.group(1)
            for m in re.finditer(r'(?:^|\s)([A-Za-z0-9.-]+\.[A-Za-z0-9-]+|localhost)(?::\d+)?(?:/\S*)?(?=\s|$)', without_output_names(without_redirect_targets(seg)))
            if not m.group(0).strip().startswith('-')
        ]
        hosts = [h.lower() for h in url_hosts + bare_hosts]
        return bool(hosts) and all(is_local_host(h) for h in hosts)

    # 안쪽 명령을 실행하는 구조면 문자열 전체에서 맞추고 localhost 예외를 두지 않는다 (bash -c "curl localhost; curl evil")
    if launches_nested_command:
        if any(record_match(pat, cmd) for pat in network_patterns):
            blocked_reason = "외부 네트워크 통신 시도 감지"
    for seg in ([] if launches_nested_command else command_segments(command_outside_scratchpad_scripts)):
        if is_local_curl(seg) or is_local_http_server(seg):
            continue
        if any(record_match(pat, seg, re.match) for pat in network_patterns):
            blocked_reason = "외부 네트워크 통신 시도 감지"
            break
    # scratchpad 스크립트 본문의 curl 은 경고만 낸다. 다른 네트워크 명령은 막는다
    script_segments = [seg for body in scratchpad_script_bodies for seg in command_segments(body)]
    for seg in ([] if launches_nested_command or blocked_reason else script_segments):
        if is_local_curl(seg) or not any(re.match(pat, seg, re.IGNORECASE) for pat in network_patterns):
            continue
        if re.match(r'curl(\s|$)', seg, re.IGNORECASE):
            scratchpad_script_curls.append(seg)
            continue
        record_match(r'|'.join(network_patterns), seg, re.match)
        blocked_reason = "외부 네트워크 통신 시도 감지"
        break

# === 5. 권한 변경 ===
if not blocked_reason:
    permission_patterns = [
        r'\bchmod\s+777\b',
        r'\bchmod\s+666\b',
        r'\bchmod\s+[0-7]*[67][0-7]{2}\b.*/(etc|usr|var|sys)',
        r'\bchown\s',
        r'\bmount\s',
        r'\bumount\s',
        r'\bsudo\s',
        r'\bsu\s+-?\s',
        r'\bdscl\s',
    ]
    if runs_at_command(permission_patterns):
        blocked_reason = "권한 변경 명령 감지"

# === 6. 프로세스 종료 ===
if not blocked_reason:
    process_patterns = [
        r'\bkill\s+-9\b',
        r'\bkill\s+-KILL\b',
        r'\bkill\s+-SIGKILL\b',
        r'\bkillall\s',
        r'\bpkill\s',
        r'\bxkill\b',
        # xcrun simctl shutdown 은 iOS 시뮬레이터를 끈다 (시스템 종료 아님)
        r'(?<!\bxcrun simctl )\bshutdown\b',
        r'\breboot\b',
        r'\bhalt\b',
        r'\binit\s+[06]\b',
    ]
    if runs_at_command(process_patterns):
        blocked_reason = "프로세스 종료/시스템 제어 명령 감지"

# === 7. 명령 주입 ===
if not blocked_reason:
    # 명령 이름(eval·exec·source)은 명령 위치에서만, 나머지는 파이프·치환 구조라 문자열 전체에서 본다
    # exec 는 명령 위치(맨 앞·구분자·따옴표 뒤)에서만 본다. 문자열 전체 검사 때 docker/kubectl/pnpm exec 에 걸리지 않게
    injection_commands = [
        r'\beval\s',
        # exec <명령 이름> 만 감싸는 명령으로 벗겨 뒤 명령을 검사한다. 그 밖의 모양(fd 열기 exec 3<>…, 옵션·따옴표·\ 로 시작)은 막는다
        r'(?:^|[;&|(`\'"]|\$\()\s*exec\s+(?![A-Za-z_/~.])',
        r'\bsource\s+/dev/',
    ]
    if runs_at_command(injection_commands):
        blocked_reason = "명령 주입 패턴 감지"
if not blocked_reason:
    backtick_substitution = r'`[^`]*\$\([^)]+\)[^`]*`'
    injection_patterns = [
        # 뒤에 따옴표·| 가 붙으면 정규식 alternation('a|bash') 이지 셸로의 파이프가 아니다
        # 뒤에 따옴표·|·\| 가 붙으면 정규식 alternation 이다. | bash <스크립트 파일> 은 stdin 이 아니라 파일을 실행한다 (-s·-c 는 stdin·문자열 실행이라 제외)
        r'\|\s*(?:ba|z|da|k)?sh\b(?![\'"|\w-])(?!\\\|)(?!(?:\s+-[abd-rt-z]+)*\s+[\w./~][\w./~-]*\.(?:sh|bash|zsh)(?:\s|$))',
        r'>\s*/dev/sd[a-z]',
        r'>\s*/dev/nvme',
        r'\bbase64\s+-d\s*\|\s*(sh|bash|zsh)',
    ]
    # 안쪽 명령을 실행하는 구조(bash -c "curl x | bash")면 따옴표가 닫히기 직전의 | bash 도 셸로의 파이프다
    if launches_nested_command:
        injection_patterns.append(r'\|\s*(?:ba|z|da|k)?sh[\'"]')
    if shell_c_runs_substitution(command):
        blocked_reason = "명령 주입 패턴 감지"
        matched_pattern = "sh -c 인자 안의 $( 또는 `"
    # 안쪽 셸에 넘긴 문자열은 작은따옴표 안의 backtick 도 실행되므로 원문을 본다
    backtick_text = cmd_lower if launches_nested_command else strip_literal_backticks(strip_data_args(command))
    if not blocked_reason and record_match(backtick_substitution, backtick_text, flags=0):
        blocked_reason = "명령 주입 패턴 감지"
    for pat in ([] if blocked_reason else injection_patterns):
        if record_match(pat, cmd_lower, flags=0):
            blocked_reason = "명령 주입 패턴 감지"
            break

if blocked_reason:
    safe_cmd = cmd[:200]
    print(f"BLOCKED: {blocked_reason}", file=sys.stderr)
    print(f"Pattern: {matched_pattern}", file=sys.stderr)
    print(f"Command: {safe_cmd}", file=sys.stderr)
    # curl 차단은 대부분 공개 파일 받기라 같은 명령 재시도를 줄이려고 대안을 함께 알린다
    if re.search(r'\bcurl(\s|$)', cmd):
        print("Hint: GitHub 파일은 gh api -H \"Accept: application/vnd.github.raw\" repos/<owner>/<repo>/contents/<path>, 웹 페이지는 WebFetch 도구를 쓸 것", file=sys.stderr)
    sys.exit(2)

if scratchpad_script_curls:
    listed = "\n".join(f"- {seg[:200]}" for seg in scratchpad_script_curls)
    context = f"remote-command-guard 경고: scratchpad 스크립트 안의 curl 은 막지 않고 통과시켰다. 외부로 보내는 값이 없는지 확인할 것\n{listed}"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": context}}, ensure_ascii=False))

sys.exit(0)
GUARD_SCRIPT
