"""MCP tool annotations (v2.6.2): all 33 tools declare the four hints
(readOnlyHint / destructiveHint / idempotentHint / openWorldHint) with
boolean values matching each tool's real behaviour. The OpenAI MCP
directory rejects tools missing any hint; M8ven Trust Index flagged
the gap on the v2.6.1 snapshot."""
from __future__ import annotations

from promptforge.mcp_server import TOOLS, handle

HINTS = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")
# Tools that can call an external LLM provider API (provider != "local").
PROVIDER_TOOLS = {"make_storyboard", "storyboard_srt", "preview_storyboard", "share_card"}


def test_tool_count_is_33():
    assert len(TOOLS) == 33


def test_every_tool_has_all_four_boolean_hints():
    for tool in TOOLS:
        ann = tool.get("annotations")
        assert isinstance(ann, dict), tool["name"]
        for hint in HINTS:
            assert hint in ann, (tool["name"], hint)
            assert isinstance(ann[hint], bool), (tool["name"], hint, ann[hint])


def test_no_tool_is_destructive_or_writing():
    # No MCP tool writes files or modifies the environment; generation
    # and checks return text/JSON only.
    for tool in TOOLS:
        assert tool["annotations"]["readOnlyHint"] is True, tool["name"]
        assert tool["annotations"]["destructiveHint"] is False, tool["name"]


def test_provider_tools_are_open_world_and_not_idempotent():
    for tool in TOOLS:
        ann = tool["annotations"]
        if tool["name"] in PROVIDER_TOOLS:
            assert ann["openWorldHint"] is True, tool["name"]
            assert ann["idempotentHint"] is False, tool["name"]
        else:
            # Pure local computation / local file reads: closed world,
            # same input gives the same result.
            assert ann["openWorldHint"] is False, tool["name"]
            assert ann["idempotentHint"] is True, tool["name"]


def test_annotations_survive_tools_list():
    listed = handle({"method": "tools/list", "id": 1})["result"]["tools"]
    assert len(listed) == len(TOOLS)
    for tool in listed:
        for hint in HINTS:
            assert isinstance(tool["annotations"][hint], bool), (tool["name"], hint)
