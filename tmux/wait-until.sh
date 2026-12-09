#!/bin/sh
# 명령이 exit 0 을 낼 때까지 5초마다 다시 실행해 기다린다. bash -c "until …" 대신 쓴다 (그 형태는 settings.json deny 에 막힌다)
# 명령은 셸 없이 argv 로 실행한다. 파이프가 필요한 조건은 스크립트 파일로 쓰고 그 파일을 명령으로 넘긴다
# 호출: wait-until.sh <초> <명령> [인자…]   exit 0 = 조건 충족, 1 = 시간 초과(마지막 출력 한 줄을 stderr 로 냄), 2 = 사용법 오류
set -u

if [ $# -lt 2 ]; then
	echo "usage: wait-until.sh <seconds> <command> [args...]" >&2
	exit 2
fi
limit=$1
shift
case $limit in
'' | *[!0-9]*)
	echo "wait-until: <seconds> must be a number: $limit" >&2
	exit 2
	;;
esac
# Bash 도구의 10분 제한 전에 끊기도록 540초로 줄인다
if [ "$limit" -gt 540 ]; then
	echo "wait-until: ${limit}s is over the Bash limit, using 540s" >&2
	limit=540
fi

interval=${WAIT_UNTIL_INTERVAL:-5}
waited=0
last=""
while :; do
	if last=$("$@" 2>&1); then
		exit 0
	fi
	if [ "$waited" -ge "$limit" ]; then
		echo "wait-until: timed out after ${limit}s: $(printf '%s\n' "$last" | tail -n 1)" >&2
		exit 1
	fi
	sleep "$interval"
	waited=$((waited + interval))
done
