import os
import subprocess
import sys
import tempfile
import time

# wait-until.sh 회귀 테스트. 실행: python3 tmux/tests/test_wait_until.py
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "wait-until.sh")
env = {**os.environ, "WAIT_UNTIL_INTERVAL": "1"}
failed = 0
total = 0


def run(*args):
    return subprocess.run([SCRIPT, *args], capture_output=True, text=True, env=env)


def check(name, ok, detail=""):
    global failed, total
    total += 1
    if not ok:
        failed += 1
        print(f"FAIL {name}: {detail}")


# (1) 곧 생기는 파일을 test -f 로 기다리면 0
path = os.path.join(tempfile.mkdtemp(), "ready")
creator = subprocess.Popen(["sh", "-c", f"sleep 2; touch {path}"])
result = run("10", "test", "-f", path)
creator.wait()
check("file appears", result.returncode == 0, result.stderr)

# (2) 2초 제한에 false 면 1, 마지막 출력이 stderr 에 남는다
start = time.time()
result = run("2", "false")
check("timeout", result.returncode == 1 and "timed out" in result.stderr, result.stderr)
check("timeout duration", time.time() - start < 6, str(time.time() - start))

# (3) 600 을 주면 540 으로 줄어든 값이 출력된다 (명령이 바로 성공하므로 기다리지 않는다)
result = run("600", "true")
check("clamp to 540", result.returncode == 0 and "using 540s" in result.stderr, result.stderr)
result = run("540", "true")
check("no clamp at 540", "using 540s" not in result.stderr, result.stderr)

# 사용법 오류
check("usage", run("5").returncode == 2)
check("not a number", run("abc", "true").returncode == 2)

print(f"{total - failed}/{total} pass")
sys.exit(1 if failed else 0)
