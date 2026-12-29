"""MiseAtlas reference-library bridge for the Misevane MCP server.

The MiseAtlas gallery (pose / costume / portrait / accessory reference
cards, the compose-station "三参考合成" workflow) lives online at
https://promptforge.kdns.fr/own/ . Nothing from the gallery is copied
into this package: the three atlas tools fetch the gallery's public
``data/meta.json`` index at call time (in-process cache, 1 h TTL),
falling back to the same jsDelivr mirrors the gallery page itself
races against, and fail with a clear error when every source is
unreachable — they never invent entries.

Tools:
- ``atlas_search``: filter by kind / keyword / type / season.
- ``atlas_random_recipe``: one portrait + costume + pose + 1-2
  accessories, the same draw as the gallery's 随机一组 button.
- ``atlas_build_prompt``: assemble the gallery compose-station
  prompt (Chinese + English) from named entries or a random recipe,
  following ``buildPrompt`` in the gallery's ``own/index.html``.

The gallery base URL can be overridden with the
``MISEVANE_ATLAS_BASE_URL`` environment variable (e.g. a local mirror
of the gallery); the jsDelivr fallbacks only apply to the default
public gallery.
"""
from __future__ import annotations

import json
import os
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE_URL = "https://promptforge.kdns.fr/own/"
# Same mirrors own/index.html races (fetchMirror): the gallery repo on
# jsDelivr, fastly/gcore subdomains (the main cdn.jsdelivr.net host
# 403s repos over 50 MB).
_MIRROR_BASES = (
    "https://fastly.jsdelivr.net/gh/lis022892-dot/promptforge-studio@main/own/",
    "https://gcore.jsdelivr.net/gh/lis022892-dot/promptforge-studio@main/own/",
)
KINDS = ("pose", "costume", "portrait", "accessory")
KIND_ZH = {"pose": "姿势", "costume": "服装", "portrait": "人像",
           "accessory": "饰品"}
_KIND_ALIASES = {**{v: k for k, v in KIND_ZH.items()},
                 **{k: k for k in KINDS}}
SEASONS = ("春", "夏", "秋", "冬", "通用")
_CACHE_TTL_SECONDS = 3600
_cache: dict[str, tuple[float, list[dict]]] = {}
# Auto-numbered batch cards ("人像 F33", "姿势 P01") carry no visual
# description, so a prompt naming one is useless; random draws prefer
# descriptively named entries and only fall back when a pool has none.
_GENERIC_NAME = re.compile(r"^(人像|姿势) [A-Z]+\d+$")


class AtlasError(RuntimeError):
    """Gallery index unreachable or a named entry cannot be resolved."""


def base_url() -> str:
    url = os.environ.get("MISEVANE_ATLAS_BASE_URL", "").strip()
    if not url:
        return DEFAULT_BASE_URL
    return url if url.endswith("/") else url + "/"


def _meta_urls() -> list[str]:
    base = base_url()
    urls = [base + "data/meta.json"]
    if base == DEFAULT_BASE_URL:
        urls += [m + "data/meta.json" for m in _MIRROR_BASES]
    return urls


def _fetch_json(url: str, timeout: float = 15.0):
    req = urllib.request.Request(
        url, headers={"User-Agent": "misevane-mcp/atlas"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_meta(force_refresh: bool = False) -> list[dict]:
    """Fetch (and cache) the gallery index; raise AtlasError if down."""
    key = base_url()
    hit = _cache.get(key)
    if hit and not force_refresh and time.time() - hit[0] < _CACHE_TTL_SECONDS:
        return hit[1]
    errors = []
    for url in _meta_urls():
        try:
            data = _fetch_json(url)
        except Exception as exc:  # DNS / HTTP / timeout / bad JSON
            errors.append(f"{url} ({type(exc).__name__}: {exc})")
            continue
        if (not isinstance(data, list) or not data
                or not all(isinstance(e, dict) and e.get("kind") in KINDS
                           and e.get("name") for e in data)):
            errors.append(f"{url} (unexpected payload shape)")
            continue
        _cache[key] = (time.time(), data)
        return data
    raise AtlasError(
        "MiseAtlas gallery index unreachable; tried "
        + "; ".join(errors)
        + ". Check the network connection, or point "
          "MISEVANE_ATLAS_BASE_URL at a reachable mirror of the gallery. "
          "No entries were fabricated.")


def _entry_view(entry: dict) -> dict:
    return {
        "name": entry["name"],
        "kind": entry["kind"],
        "kind_zh": KIND_ZH[entry["kind"]],
        "type": entry.get("type"),
        "season": entry.get("season") or "通用",
        "src": entry.get("src"),
        # Search deep link: the gallery search box matches name/type/
        # src/kind substrings, so ?q=<name> names the exact card.
        "url": base_url() + "?q=" + urllib.parse.quote(entry["name"]),
    }


def _norm_kind(kind: str | None) -> str | None:
    if kind is None or str(kind).strip() in ("", "all", "全部"):
        return None
    key = str(kind).strip().lower()
    if key in _KIND_ALIASES:
        return _KIND_ALIASES[key]
    raise AtlasError(
        f"unknown kind {kind!r}; use one of {', '.join(KINDS)} "
        "(or 姿势/服装/人像/饰品)")


def _season_ok(entry: dict, season: str | None) -> bool:
    if not season or season in ("all", "全部"):
        return True
    own = entry.get("season") or "通用"
    # 通用 cards work in every season (all poses/portraits/accessories
    # are 通用), so they match any season filter.
    return own == season or own == "通用"


def atlas_search(kind: str | None = None, query: str = "",
                 type: str | None = None, season: str | None = None,
                 limit: int = 20, entries: list[dict] | None = None) -> dict:
    """Search the gallery index by kind / keyword / type / season."""
    entries = load_meta() if entries is None else entries
    want_kind = _norm_kind(kind)
    q = (query or "").strip().lower()
    want_type = (type or "").strip()
    limit = max(1, min(int(limit or 20), 100))
    matched = []
    for e in entries:
        if want_kind and e["kind"] != want_kind:
            continue
        if want_type and want_type not in (e.get("type") or ""):
            continue
        if not _season_ok(e, season):
            continue
        if q:
            hay = " ".join(str(e.get(f) or "") for f in
                           ("name", "type", "src")).lower()
            hay += " " + KIND_ZH[e["kind"]] + " " + e["kind"]
            if q not in hay:
                continue
        matched.append(e)
    return {
        "gallery": base_url(),
        "index_total": len(entries),
        "filters": {"kind": want_kind, "query": query or "",
                    "type": want_type or None, "season": season},
        "matched": len(matched),
        "returned": min(len(matched), limit),
        "items": [_entry_view(e) for e in matched[:limit]],
    }


def _pool(entries: list[dict], kind: str,
          season: str | None = None) -> list[dict]:
    pool = [e for e in entries
            if e["kind"] == kind and _season_ok(e, season)]
    descriptive = [e for e in pool if not _GENERIC_NAME.match(e["name"])]
    return descriptive or pool


def atlas_random_recipe(seed: int | None = None,
                        season: str | None = None,
                        accessory_count: int = 2,
                        entries: list[dict] | None = None) -> dict:
    """Draw portrait + costume + pose + 1-2 accessories (随机一组)."""
    entries = load_meta() if entries is None else entries
    rng = random.Random(seed)
    recipe: dict[str, dict | list[dict]] = {}
    for kind in ("portrait", "costume", "pose"):
        pool = _pool(entries, kind, season)
        if not pool:
            raise AtlasError(
                f"MiseAtlas index has no {kind} entries"
                + (f" for season {season!r}" if season else ""))
        recipe[kind] = rng.choice(pool)
    acc_pool = _pool(entries, "accessory", season)
    count = max(0, min(int(accessory_count), len(acc_pool)))
    recipe["accessories"] = rng.sample(acc_pool, count) if count else []
    prompts = build_prompt_text(recipe["portrait"], recipe["costume"],
                                recipe["pose"], recipe["accessories"])
    return {
        "gallery": base_url(),
        "index_total": len(entries),
        "seed": seed,
        "season": season,
        "portrait": _entry_view(recipe["portrait"]),
        "costume": _entry_view(recipe["costume"]),
        "pose": _entry_view(recipe["pose"]),
        "accessories": [_entry_view(a) for a in recipe["accessories"]],
        "prompt_zh": prompts["zh"],
        "prompt_en": prompts["en"],
    }


# Remix clause tables copied from own/index.html (REMIX): the English
# option values and their Chinese renderings, in gallery order.
_REMIX_ZH = {
    "static camera, locked-off shot": "固定机位",
    "slow push-in dolly shot": "镜头缓慢推近",
    "slow pull-back dolly shot": "镜头缓慢拉远",
    "smooth orbit shot circling the subject": "镜头环绕主体拍摄",
    "lateral tracking shot following the subject": "镜头横移跟拍",
    "subtle handheld camera movement": "手持镜头轻微晃动",
    "low-angle shot looking up": "低角度仰拍",
    "high-angle shot looking down": "高角度俯拍",
    "soft early-morning light": "清晨柔光",
    "warm golden-hour light": "黄金时刻暖光",
    "diffused overcast daylight": "阴天漫射光",
    "window side light with soft shadows": "窗边侧光带柔和阴影",
    "neon night lighting, city glow": "霓虹夜景光",
    "soft studio beauty lighting": "影棚柔光",
    "vertical 9:16 aspect ratio": "竖屏 9:16 画幅",
    "horizontal 16:9 aspect ratio": "横屏 16:9 画幅",
    "square 1:1 aspect ratio": "方形 1:1 画幅",
    "portrait 3:4 aspect ratio": "竖版 3:4 画幅",
    "cinematic film look, shallow depth of field": "电影感，浅景深",
    "35mm film grain, nostalgic tones": "35mm 胶片颗粒，怀旧色调",
    "fresh Japanese lifestyle photography": "日系清新生活摄影风",
    "Korean Instagram aesthetic, soft pastel tones": "韩系 ins 风，柔和粉彩色调",
    "modern Chinese guofeng aesthetic": "现代国风美学",
    "cyberpunk neon aesthetic": "赛博朋克霓虹风",
}
_REMIX_KEYS = ("camera", "light", "aspect", "style")


def _remix_clause(remix: dict | None, lang: str) -> str:
    if not remix:
        return ""
    parts = []
    for key in _REMIX_KEYS:
        value = str(remix.get(key) or "").strip()
        if value:
            parts.append(value if lang == "en"
                         else _REMIX_ZH.get(value, value))
    if not parts:
        return ""
    return (f" Remix: {', '.join(parts)}." if lang == "en"
            else f" Remix：{'，'.join(parts)}。")


def build_prompt_text(portrait: dict | None, costume: dict | None,
                      pose: dict | None, accessories: list[dict],
                      remix: dict | None = None) -> dict:
    """Compose-station prompt, same wording as the gallery buildPrompt."""
    p, c, o, acc = portrait, costume, pose, accessories or []
    if not p and not c and not o and not acc:
        raise AtlasError(
            "nothing to build from: name at least one atlas entry "
            "(portrait/costume/pose/accessories) or pass random=true")
    has_light = bool(remix and str(remix.get("light") or "").strip())
    en = (
        "Three-reference synthesis: "
        + (f'portrait reference "{p["name"]}" (same face and hairstyle, '
           "youthful East Asian look, eyes open and bright, never "
           "squinting)" if p else
           "original youthful East Asian face, eyes open and bright")
        + "; "
        + (f'outfit reference "{c["name"]}"'
           + (f' ({c["type"]} style)' if c.get("type") else "")
           + ", full outfit as shown" if c else "stylish outfit")
        + "; "
        + (f'pose reference "{o["name"]}", match the body pose exactly'
           if o else "natural standing pose")
        + ". "
        + (f'Accessories ({len(acc)}): '
           + ", ".join(f'"{a["name"]}"' for a in acc)
           + ", worn naturally in the right places; " if acc else "")
        + "Photorealistic, clean makeup, fine skin texture with only "
          "slight natural traces, "
        + ("" if has_light else "bright creamy daylight, ")
        + "pure white background, full body in frame."
        + _remix_clause(remix, "en"))
    zh = (
        "三参考合成："
        + (f'人像参考「{p["name"]}」（同一张脸同一发型，中日韩清纯显小，'
           "眼睛睁开明亮不眯眯眼）" if p else
           "原创中日韩清纯显小面孔，眼睛睁开明亮不眯眯眼")
        + "；"
        + (f'服装参考「{c["name"]}」'
           + (f'（{c["type"]}）' if c.get("type") else "")
           + "，整套服装照穿" if c else "时尚穿搭")
        + "；"
        + (f'姿势参考「{o["name"]}」，身体姿势照摆' if o else "自然站姿")
        + "。"
        + (f'饰品共{len(acc)}件：'
           + "、".join(f'「{a["name"]}」' for a in acc)
           + "，戴在对应位置自然佩戴；" if acc else "")
        + "写实人像，妆面干净完整，皮肤细腻微瑕，"
        + ("" if has_light else "奶油色明亮日光，")
        + "纯白背景，全身入镜。"
        + _remix_clause(remix, "zh"))
    return {"zh": zh, "en": en}


def _resolve(entries: list[dict], kind: str, name: str) -> dict:
    pool = [e for e in entries if e["kind"] == kind]
    exact = [e for e in pool if e["name"] == name]
    if exact:
        return exact[0]
    partial = [e for e in pool if name in e["name"]]
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        names = ", ".join(e["name"] for e in partial[:8])
        raise AtlasError(
            f"{KIND_ZH[kind]} name {name!r} matches {len(partial)} "
            f"entries ({names}); pass the full name (see atlas_search)")
    raise AtlasError(
        f"no {KIND_ZH[kind]} entry named {name!r} in the MiseAtlas "
        "index; search first with atlas_search")


def atlas_build_prompt(portrait: str | None = None,
                       costume: str | None = None,
                       pose: str | None = None,
                       accessories: list[str] | None = None,
                       random_recipe: bool = False,
                       seed: int | None = None,
                       season: str | None = None,
                       remix: dict | None = None,
                       entries: list[dict] | None = None) -> dict:
    """Build the zh+en compose prompt from names and/or a random draw.

    Named slots win; with ``random_recipe`` the unnamed slots are
    filled from a random draw (season-filtered), otherwise they fall
    back to the gallery's generic wording.
    """
    entries = load_meta() if entries is None else entries
    picked: dict[str, dict | None] = {"portrait": None, "costume": None,
                                      "pose": None}
    acc: list[dict] = []
    for kind, name in (("portrait", portrait), ("costume", costume),
                       ("pose", pose)):
        if name:
            picked[kind] = _resolve(entries, kind, str(name).strip())
    for name in accessories or []:
        acc.append(_resolve(entries, "accessory", str(name).strip()))
    if random_recipe:
        rng = random.Random(seed)
        for kind in ("portrait", "costume", "pose"):
            if picked[kind] is None:
                pool = _pool(entries, kind, season)
                if not pool:
                    raise AtlasError(
                        f"MiseAtlas index has no {kind} entries")
                picked[kind] = rng.choice(pool)
        if not acc:
            pool = _pool(entries, "accessory", season)
            acc = rng.sample(pool, min(2, len(pool)))
    prompts = build_prompt_text(picked["portrait"], picked["costume"],
                                picked["pose"], acc, remix=remix)
    return {
        "gallery": base_url(),
        "index_total": len(entries),
        "portrait": _entry_view(picked["portrait"]) if picked["portrait"] else None,
        "costume": _entry_view(picked["costume"]) if picked["costume"] else None,
        "pose": _entry_view(picked["pose"]) if picked["pose"] else None,
        "accessories": [_entry_view(a) for a in acc],
        "prompt_zh": prompts["zh"],
        "prompt_en": prompts["en"],
    }
