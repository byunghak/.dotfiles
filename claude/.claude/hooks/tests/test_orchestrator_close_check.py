#!/usr/bin/env python3
"""orchestrator-close-check 의 닫음 보고 판정 회귀 테스트. 실행: python3 <이 파일>"""

import importlib.util
import json
import os
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(__file__), "..", "orchestrator-close-check.py")
spec = importlib.util.spec_from_file_location("close_check", HOOK)
close_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(close_check)


def transcript(*bodies: tuple[str, str]) -> str:
    # worker 메시지를 user 항목으로 담은 transcript 파일을 만든다
    fd, path = tempfile.mkstemp(suffix=".jsonl")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        for name, body in bodies:
            text = f'<cross-session-message from="x" from-name="{name}">{body}</cross-session-message>'
            f.write(json.dumps({"type": "user", "message": {"content": text}}) + "\n")
    return path


class DoneReportTest(unittest.TestCase):
    def done(self, body: str) -> bool:
        return "g-worker-1" in close_check.reported_done_workers(transcript(("g-worker-1", body)))

    def test_standard_lines(self):
        self.assertTrue(self.done("#123 닫음 · 남은 일 없음"))
        self.assertTrue(self.done("진척: 끝\n#topic 정리 끝 · 남은 일 없음"))

    def test_variants_missed_before(self):
        # 12-09 조사에서 놓친 변형: # 없음·# 뒤 공백·번호 여럿·줄 중간·다른 동사
        self.assertTrue(self.done("topic-audit 닫음 · 남은 일 없음"))
        self.assertTrue(self.done("#topic 조사 정리 끝 · 남은 일 없음"))
        self.assertTrue(self.done("#1·#2·#3 정리 끝 · 남은 일 없음"))
        self.assertTrue(self.done("변경 0건). #5200 정리 끝 · 남은 일 없음"))
        self.assertTrue(self.done("조사 끝 · 남은 일 없음"))
        self.assertTrue(self.done("보고 끝 · 남은 일 없음"))

    def test_not_done(self):
        self.assertFalse(self.done("결정 필요: 무엇을 할지"))
        self.assertFalse(self.done("닫음 보고하겠습니다"))
        # 규칙을 인용한 inline code 는 보고가 아니다
        self.assertFalse(self.done("보고 줄(`#N 닫음 · 남은 일 없음`)을 보낸 것은 0개"))

    def test_later_message_reopens(self):
        path = transcript(("g-worker-1", "#1 닫음 · 남은 일 없음"), ("g-worker-1", "결정 필요: 새 일"))
        self.assertEqual(close_check.reported_done_workers(path), set())


class AlreadyBlockedTest(unittest.TestCase):
    def setUp(self):
        self.store = {}
        close_check.read_blocked = lambda pane: self.store.get(pane, "")
        close_check.write_blocked = lambda pane, value: self.store.__setitem__(pane, value)

    def test_same_set_blocks_once(self):
        self.assertFalse(close_check.already_blocked("%1", ["a-worker-1"]))
        self.assertTrue(close_check.already_blocked("%1", ["a-worker-1"]))

    def test_new_worker_blocks_again(self):
        close_check.already_blocked("%1", ["a-worker-1"])
        self.assertFalse(close_check.already_blocked("%1", ["a-worker-1", "b-worker-2"]))
        self.assertTrue(close_check.already_blocked("%1", ["a-worker-1", "b-worker-2"]))


if __name__ == "__main__":
    unittest.main()
