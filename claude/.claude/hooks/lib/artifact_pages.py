"""Artifact 게시 hook 이 함께 쓰는 입력 해석: 게시 도구마다 다른 입력에서 .html 경로를 꺼낸다."""

from __future__ import annotations


def published_pages(data: dict) -> list[str]:
    """이번 호출이 게시하는 페이지 .html 의 로컬 경로. 게시가 아니면 빈 목록."""
    tool_name = str(data.get("tool_name") or "")
    tool_input = data.get("tool_input") or {}
    if tool_name == "Artifact":
        if tool_input.get("action", "publish") != "publish":
            return []
        if tool_input.get("asset") or tool_input.get("type_url"):
            return []
        paths = [tool_input.get("file_path")]
    elif tool_name.endswith("__publish_files"):
        # type 으로 만든 Artifact 는 index.html 이 type 의 것이라 하위 파일만 올린다. 그 파일은 우리 틀의 대상이 아니다
        paths = [
            item.get("path")
            for item in tool_input.get("files") or []
            if item.get("as") == "index.html"
        ]
    else:
        return []
    return [path for path in paths if path and str(path).endswith(".html")]
