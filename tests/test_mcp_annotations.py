"""MCP tool annotations (v2.6.2, clip bridge v2.9.3, MiseAtlas
bridge): all 40 tools
declare the four hints
(readOnlyHint / destructiveHint / idempotentHint / openWorldHint) with
boolean values matching each tool's real behaviour. The OpenAI MCP
directory rejects tools missing any hint; M8ven Trust Index flagged
the gap on the v2.6.1 snapshot."""
from __future__ import annotations

from promptforge.mcp_server import TOOLS, handle

HINTS = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")
# Tools that can call an external LLM provider API (provider != "local").
PROVIDER_TOOLS = {"make_storyboard", "storyboard_srt", "preview_storyboard", "share_card"}
# Clip bridge tools that write new files under the caller's out_dir
# (v2.9.3): not read-only, not idempotent, still non-destructive and
# closed-world (local ClipForge subprocess only). clip_plan only reads.
CLIP_WRITE_TOOLS = {"clip_render", "clip_publish_pack", "clip_batch"}
# MiseAtlas bridge tools fetch the public gallery index live:
# open-world, read-only, results track the gallery (not idempotent).
ATLAS_TOOLS = {"atlas_search", "atlas_random_recipe", "atlas_build_prompt"}


def test_tool_count_is_40():
    assert len(TOOLS) == 40  # 37 + MiseAtlas bridge x3


def test_every_tool_has_all_four_boolean_hints():
    for tool in TOOLS:
        ann = tool.get("annotations")
        assert isinstance(ann, dict), tool["name"]
        for hint in HINTS:
            assert hint in ann, (tool["name"], hint)
            assert isinstance(ann[hint], bool), (tool["name"], hint, ann[hint])


def test_no_tool_is_destructive():
    # Nothing deletes or overwrites inputs. Only the clip bridge write
    # tools create files (under the caller's out_dir); every other tool
    # returns text/JSON only.
    for tool in TOOLS:
        assert tool["annotations"]["destructiveHint"] is False, tool["name"]
        expect_read_only = tool["name"] not in CLIP_WRITE_TOOLS
        assert tool["annotations"]["readOnlyHint"] is expect_read_only, tool["name"]


def test_provider_tools_are_open_world_and_not_idempotent():
    for tool in TOOLS:
        ann = tool["annotations"]
        if tool["name"] in PROVIDER_TOOLS:
            assert ann["openWorldHint"] is True, tool["name"]
            assert ann["idempotentHint"] is False, tool["name"]
        elif tool["name"] in ATLAS_TOOLS:
            assert ann["openWorldHint"] is True, tool["name"]
            assert ann["idempotentHint"] is False, tool["name"]
        elif tool["name"] in CLIP_WRITE_TOOLS:
            # Local subprocess writing new files: closed world, but a
            # re-run regenerates output, so not idempotent.
            assert ann["openWorldHint"] is False, tool["name"]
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
