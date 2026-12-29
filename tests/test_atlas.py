"""MiseAtlas bridge tools: atlas_search / atlas_random_recipe /
atlas_build_prompt. All tests run offline against an injected fixture
index shaped like the gallery's data/meta.json; the live fetch is
exercised manually, never in the suite."""
from __future__ import annotations

import json

import pytest

from promptforge import atlas
from promptforge.atlas import (AtlasError, atlas_build_prompt,
                               atlas_random_recipe, atlas_search)
from promptforge.mcp_server import TOOLS, handle

ENTRIES = [
    {"kind": "pose", "name": "坐姿弹古筝拨弦", "season": "通用",
     "src": "fixture", "full": "full/pose-000.json#0", "type": "坐姿",
     "chunk": 0},
    {"kind": "pose", "name": "姿势 P01", "season": "通用",
     "src": "fixture", "full": "full/pose-000.json#1", "chunk": 0},
    {"kind": "costume", "name": "象牙白针织+牛仔裙+风衣", "season": "春",
     "src": "fixture", "full": "full/costume-000.json#0",
     "type": "日常通勤", "chunk": 0},
    {"kind": "costume", "name": "法式条纹风衣套装", "season": "秋",
     "src": "fixture", "full": "full/costume-000.json#1", "type": "法式",
     "chunk": 0},
    {"kind": "costume", "name": "韩系柠檬黄短开衫碎花吊带裙套装",
     "season": "春", "src": "fixture", "full": "full/costume-000.json#2",
     "type": "韩系", "chunk": 0},
    {"kind": "portrait", "name": "中国·齐刘海长直发", "season": "通用",
     "src": "fixture", "full": "full/portrait-000.json#0",
     "type": "长直发", "chunk": 0},
    {"kind": "portrait", "name": "人像 F33", "season": "通用",
     "src": "fixture", "full": "full/portrait-000.json#1", "chunk": 0},
    {"kind": "accessory", "name": "银色缎带珍珠耳环", "season": "通用",
     "src": "fixture", "full": "full/accessory-000.json#0",
     "type": "耳环", "chunk": 0},
    {"kind": "accessory", "name": "奶油缎面蝴蝶结发饰", "season": "通用",
     "src": "fixture", "full": "full/accessory-000.json#1",
     "type": "发饰", "chunk": 0},
]
ATLAS_NAMES = {"atlas_search", "atlas_random_recipe", "atlas_build_prompt"}


def test_atlas_tools_registered_with_honest_annotations():
    names = [t["name"] for t in TOOLS]
    assert ATLAS_NAMES <= set(names)
    assert len(names) == 40  # 37 + MiseAtlas bridge x3
    for tool in TOOLS:
        if tool["name"] in ATLAS_NAMES:
            # Live gallery fetch: open-world, read-only, not idempotent.
            assert tool["annotations"] == {
                "readOnlyHint": True, "destructiveHint": False,
                "idempotentHint": False, "openWorldHint": True}


def test_search_keyword_kind_type_season():
    out = atlas_search(query="风衣", entries=ENTRIES)
    assert out["matched"] == 2
    assert {i["name"] for i in out["items"]} == {
        "象牙白针织+牛仔裙+风衣", "法式条纹风衣套装"}
    item = out["items"][0]
    assert item["kind"] == "costume" and item["kind_zh"] == "服装"
    assert item["url"].startswith("https://promptforge.kdns.fr/own/?q=")

    assert atlas_search(kind="costume", season="春",
                        entries=ENTRIES)["matched"] == 2
    # 通用 cards match any season filter.
    assert atlas_search(kind="pose", season="冬",
                        entries=ENTRIES)["matched"] == 2
    assert atlas_search(type="韩系", entries=ENTRIES)["matched"] == 1
    assert atlas_search(kind="服装", query="风衣",
                        entries=ENTRIES)["matched"] == 2
    limited = atlas_search(limit=1, entries=ENTRIES)
    assert limited["matched"] == len(ENTRIES)
    assert limited["returned"] == 1
    with pytest.raises(AtlasError):
        atlas_search(kind="shoes", entries=ENTRIES)


def test_random_recipe_four_kinds_and_seed():
    out = atlas_random_recipe(seed=7, entries=ENTRIES)
    assert out["portrait"]["kind"] == "portrait"
    assert out["costume"]["kind"] == "costume"
    assert out["pose"]["kind"] == "pose"
    assert 1 <= len(out["accessories"]) <= 2
    assert all(a["kind"] == "accessory" for a in out["accessories"])
    # Descriptive names preferred over auto-numbered batch cards.
    assert out["portrait"]["name"] == "中国·齐刘海长直发"
    assert out["pose"]["name"] == "坐姿弹古筝拨弦"
    again = atlas_random_recipe(seed=7, entries=ENTRIES)
    assert again["costume"]["name"] == out["costume"]["name"]
    assert "三参考合成" in out["prompt_zh"]
    assert "Three-reference synthesis" in out["prompt_en"]


def test_build_prompt_named_random_and_remix():
    out = atlas_build_prompt(
        portrait="中国·齐刘海长直发", costume="象牙白针织+牛仔裙+风衣",
        pose="坐姿弹古筝拨弦", accessories=["银色缎带珍珠耳环"],
        entries=ENTRIES)
    assert "人像参考「中国·齐刘海长直发」" in out["prompt_zh"]
    assert "服装参考「象牙白针织+牛仔裙+风衣」（日常通勤）" in out["prompt_zh"]
    assert "饰品共1件：「银色缎带珍珠耳环」" in out["prompt_zh"]
    assert 'portrait reference "中国·齐刘海长直发"' in out["prompt_en"]
    assert "(日常通勤 style)" in out["prompt_en"]
    assert "bright creamy daylight" in out["prompt_en"]

    # Unique substring resolves; ambiguous and unknown names error.
    sub = atlas_build_prompt(costume="柠檬黄", entries=ENTRIES)
    assert sub["costume"]["name"] == "韩系柠檬黄短开衫碎花吊带裙套装"
    assert sub["portrait"] is None
    assert "原创中日韩清纯显小面孔" in sub["prompt_zh"]
    with pytest.raises(AtlasError, match="matches 2"):
        atlas_build_prompt(costume="风衣", entries=ENTRIES)
    with pytest.raises(AtlasError, match="no 服装 entry"):
        atlas_build_prompt(costume="不存在的衣服", entries=ENTRIES)
    with pytest.raises(AtlasError, match="nothing to build"):
        atlas_build_prompt(entries=ENTRIES)

    filled = atlas_build_prompt(costume="柠檬黄", random_recipe=True,
                                seed=3, entries=ENTRIES)
    assert filled["portrait"] and filled["pose"] and filled["accessories"]
    assert filled["costume"]["name"] == "韩系柠檬黄短开衫碎花吊带裙套装"

    remix = atlas_build_prompt(
        costume="柠檬黄", entries=ENTRIES,
        remix={"camera": "slow push-in dolly shot",
               "light": "warm golden-hour light"})
    assert "Remix：镜头缓慢推近，黄金时刻暖光。" in remix["prompt_zh"]
    assert "Remix: slow push-in dolly shot, warm golden-hour light." \
        in remix["prompt_en"]
    # A remix light replaces the default creamy daylight (gallery rule).
    assert "奶油色明亮日光" not in remix["prompt_zh"]
    assert "bright creamy daylight" not in remix["prompt_en"]


def test_unreachable_gallery_errors_without_fabricating(monkeypatch):
    monkeypatch.setenv("MISEVANE_ATLAS_BASE_URL",
                       "http://127.0.0.1:9/own/")
    atlas._cache.clear()
    with pytest.raises(AtlasError, match="unreachable"):
        atlas.load_meta(force_refresh=True)


def test_handle_routes_atlas_tools(monkeypatch):
    monkeypatch.setattr(atlas, "load_meta", lambda **kw: ENTRIES)
    resp = handle({"method": "tools/call", "id": 1, "params": {
        "name": "atlas_search", "arguments": {"query": "风衣"}}})
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert payload["matched"] == 2
    resp = handle({"method": "tools/call", "id": 2, "params": {
        "name": "atlas_build_prompt",
        "arguments": {"random": True, "seed": 1}}})
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert payload["prompt_zh"].startswith("三参考合成")
    assert payload["prompt_en"].startswith("Three-reference synthesis")
