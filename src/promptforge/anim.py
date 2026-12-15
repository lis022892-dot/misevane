"""Code-animation layer: quantified timing for programmatic motion.

Method note: studied 2026-12-15 from a 14-repo open-source animation
roundup (x.com/lucass0x/status/2132604667423064116), each repo
verified for license/activity before learning from it (report:
promptforge-research/lucass0x-animation-14/verify.md). What was
learned, and from where:

- Rate functions and LaggedStart ``lag_ratio`` — the timing algebra
  of ManimCommunity/manim (MIT): an animation's progress is shaped
  by a named rate function, and a group can start each member a
  fixed fraction into the previous one instead of strictly after it.
- Choreography combinators — motion-canvas/motion-canvas (MIT)
  composes animations with sequence / all / any; we keep the same
  three shapes as pure timing math over named steps.
- Numeric tweening — franciscop/ola (MIT) interpolates plain numbers
  smoothly; our counter spec samples a value tween per frame with
  display formatting, for data-chart and stat shots.
- Complex-value interpolation — jeremyckahn/shifty (MIT) tweens
  colors and compound strings; we sample hex colors and gradients.
- SVG stroke-draw — juliangarnier/anime (MIT) animates stroke
  dashoffset; we emit the sampled dashoffset plan.
- Frame-accurate composition spec — remotion-dev/skills (no license
  detected, method only): a composition is fps + durationInFrames +
  sequences placed by ``from``/``durationInFrames``. We export that
  spec; rendering stays in the user's own Remotion project.
- GIF preview plan — mattdesl/gifenc (MIT): palette capped at 256
  colors, frame delay in centiseconds, dither is a choice with a
  size cost. We plan the GIF; encoding stays with the user's tools.
- One spec, many targets — jonobr1/two.js (MIT) is renderer
  agnostic; one storyboard board exports to Remotion, Manim or a
  GIF plan here.

Skipped on purpose: lume (3D HTML, off-scope), TweenJS (stale since
2023, covered by the combinators), Blender (GPL heavyweight; F-curve
handles already ship in the Lottie export), Konva (canvas-editor
model belongs to Forge Editor). Motion (springs) and lottie-web
(Lottie export) were already landed in v2.5.

Everything below is original PromptForge code: pure functions, no
network, no environment reads, no subprocess, no third-party code or
text. Generated Manim/Remotion skeletons are templates the user runs
in their own projects; PromptForge gains no new dependency.
"""
from __future__ import annotations

import math
import re

# ---------------------------------------------------------------- rates

def _smooth(t: float) -> float:
    """Smootherstep: zero velocity and acceleration at both ends."""
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _there_and_back(t: float) -> float:
    return _smooth(2.0 * t) if t < 0.5 else _smooth(2.0 - 2.0 * t)


def _there_and_back_pause(t: float) -> float:
    if t < 1.0 / 3.0:
        return _smooth(3.0 * t)
    if t > 2.0 / 3.0:
        return _smooth(3.0 - 3.0 * t)
    return 1.0


RATE_FUNCTIONS: dict[str, dict] = {
    "linear": {
        "use": "constant speed; mechanical moves, progress bars",
        "manim": "linear", "fn": lambda t: t},
    "smooth": {
        "use": "default in/out; most entrances and transforms",
        "manim": "smooth", "fn": _smooth},
    "rush_into": {
        "use": "slow start, fast finish; exits, launches, whip-outs",
        "manim": "rush_into", "fn": lambda t: 2.0 * _smooth(t / 2.0)},
    "rush_from": {
        "use": "fast start, gentle landing; entrances that settle",
        "manim": "rush_from",
        "fn": lambda t: 2.0 * _smooth((t + 1.0) / 2.0) - 1.0},
    "slow_into": {
        "use": "strong ease-out; counters and bars arriving at a value",
        "manim": "slow_into", "fn": lambda t: 1.0 - (1.0 - t) ** 3},
    "double_smooth": {
        "use": "extra-soft both ends; premium fades, slow reveals",
        "manim": "double_smooth", "fn": lambda t: _smooth(_smooth(t))},
    "there_and_back": {
        "use": "go and return; pulses, highlights, emphasis beats",
        "manim": "there_and_back", "fn": _there_and_back},
    "there_and_back_with_pause": {
        "use": "go, hold, return; callouts that must be read",
        "manim": "there_and_back_with_pause",
        "fn": _there_and_back_pause},
    "wiggle": {
        "use": "decaying oscillation around rest; rotation nudges",
        "manim": "wiggle",
        "fn": lambda t: math.sin(6.0 * math.pi * t) * (1.0 - t)},
    "exponential_decay": {
        "use": "fast approach, long tail; inertia and damping settles",
        "manim": "exponential_decay",
        "fn": lambda t: (1.0 - math.exp(-5.0 * t)) / (1.0 - math.exp(-5.0))},
}

#: Rates that end where they started (value 0 at t=1).
RETURNING_RATES = {"there_and_back", "there_and_back_with_pause", "wiggle"}


def rate_value(name: str, t: float) -> float:
    """Shaped progress for rate ``name`` at normalized time ``t``."""
    entry = RATE_FUNCTIONS.get(name)
    if entry is None:
        raise ValueError(
            f"unknown rate function {name!r}; known: "
            + ", ".join(sorted(RATE_FUNCTIONS)))
    return entry["fn"](min(1.0, max(0.0, float(t))))


def list_rates() -> list[dict]:
    return [{"name": name, "use": e["use"], "manim": e["manim"],
             "returns_to_start": name in RETURNING_RATES}
            for name, e in sorted(RATE_FUNCTIONS.items())]


def _warn(rule: str, message: str, fix: str, level: str = "warn") -> dict:
    return {"level": level, "rule": rule, "message": message, "fix": fix}


# --------------------------------------------------------------- counter

def _format_value(value: float, decimals: int, thousands: bool,
                  prefix: str, suffix: str) -> str:
    if thousands:
        body = f"{value:,.{decimals}f}"
    else:
        body = f"{value:.{decimals}f}"
    return f"{prefix}{body}{suffix}"


def counter_spec(start: float, end: float, duration_ms: float = 1200,
                 rate: str = "slow_into", fps: float = 30,
                 decimals: int = 0, prefix: str = "", suffix: str = "",
                 thousands: bool = True) -> dict:
    """Frame-sampled numeric tween for stat/data shots.

    The last frame always lands exactly on ``end`` — a counter that
    stops at 188,868 when the claim is 188,869 is a fact error, not
    a rounding choice.
    """
    if duration_ms <= 0:
        raise ValueError("duration_ms must be positive")
    if fps <= 0:
        raise ValueError("fps must be positive")
    frames = max(2, round(duration_ms / 1000.0 * fps) + 1)
    samples = []
    for i in range(frames):
        t = i / (frames - 1)
        value = start + (end - start) * rate_value(rate, t)
        if i == frames - 1:
            value = float(end)
        samples.append({
            "frame": i,
            "t_ms": round(t * duration_ms),
            "value": round(value, 6),
            "text": _format_value(value, decimals, thousands,
                                  prefix, suffix),
        })
    findings = []
    if duration_ms < 300:
        findings.append(_warn(
            "anim.counter-too-fast",
            f"{duration_ms:g} ms is too fast to read as counting",
            "use 800-1600 ms for a stat the viewer must register"))
    if duration_ms > 3000:
        findings.append(_warn(
            "anim.counter-too-slow",
            f"{duration_ms:g} ms counter drags the shot",
            "cap counters at ~2 s; hold the final value instead"))
    if start == end:
        findings.append(_warn(
            "anim.counter-flat", "start equals end; nothing counts",
            "give the counter a real start value (often 0)",
            level="error"))
    if rate in RETURNING_RATES:
        findings.append(_warn(
            "anim.counter-returning-rate",
            f"rate {rate!r} returns to the start value",
            "use slow_into or smooth so the count lands and stays",
            level="error"))
    return {"start": start, "end": end, "duration_ms": duration_ms,
            "rate": rate, "fps": fps, "frames": samples,
            "final_text": samples[-1]["text"], "findings": findings}


# ---------------------------------------------------------------- colors

_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def _parse_hex(color: str) -> tuple[int, int, int]:
    m = _HEX.match(str(color).strip())
    if not m:
        raise ValueError(f"expected #rrggbb color, got {color!r}")
    raw = m.group(1)
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))


def color_lerp(a: str, b: str, t: float) -> str:
    """Interpolate two #rrggbb colors at shaped progress ``t``."""
    ca, cb = _parse_hex(a), _parse_hex(b)
    t = min(1.0, max(0.0, float(t)))
    rgb = [round(ca[i] + (cb[i] - ca[i]) * t) for i in range(3)]
    return "#" + "".join(f"{c:02x}" for c in rgb)


def gradient_spec(stops: list[str], steps: int = 9,
                  rate: str = "linear") -> dict:
    """Sample a multi-stop gradient into ``steps`` hex colors."""
    if len(stops) < 2:
        raise ValueError("gradient needs at least two color stops")
    if steps < 2:
        raise ValueError("steps must be at least 2")
    colors = []
    for i in range(steps):
        t = rate_value(rate, i / (steps - 1))
        pos = t * (len(stops) - 1)
        lo = min(int(math.floor(pos)), len(stops) - 2)
        colors.append(color_lerp(stops[lo], stops[lo + 1], pos - lo))
    return {"stops": list(stops), "steps": steps, "rate": rate,
            "colors": colors}


def stroke_draw_spec(path_length_px: float, duration_ms: float = 900,
                     rate: str = "smooth", fps: float = 30) -> dict:
    """SVG line-draw plan: dasharray = path length, dashoffset sampled
    from full length down to 0 (the anime.js draw-on technique)."""
    if path_length_px <= 0:
        raise ValueError("path_length_px must be positive")
    frames = max(2, round(duration_ms / 1000.0 * fps) + 1)
    samples = []
    for i in range(frames):
        t = i / (frames - 1)
        samples.append({
            "frame": i, "t_ms": round(t * duration_ms),
            "dashoffset": round(path_length_px
                                * (1.0 - rate_value(rate, t)), 2)})
    return {"path_length_px": path_length_px,
            "dasharray": path_length_px, "duration_ms": duration_ms,
            "rate": rate, "fps": fps, "frames": samples,
            "css": (f"stroke-dasharray: {path_length_px:g}; "
                    "stroke-dashoffset animated per frame above")}


# ---------------------------------------------------------- choreography

def _step_ms(step: dict) -> float:
    if step.get("duration_ms") is not None:
        return float(step["duration_ms"])
    if step.get("seconds") is not None:
        return float(step["seconds"]) * 1000.0
    raise ValueError(
        f"step {step.get('name', '?')!r} needs duration_ms or seconds")


def choreography(steps: list[dict], mode: str = "sequence",
                 lag_ratio: float = 0.0, fps: float = 30) -> dict:
    """Compose named steps into a frame-accurate timing table.

    Modes (motion-canvas combinators): ``sequence`` runs steps back
    to back, ``parallel`` starts everything at 0, ``any`` ends when
    the first step ends (later steps are flagged truncated).
    ``lag_ratio`` (Manim LaggedStart) starts each step that fraction
    into the previous step instead of after it; 0 = strict sequence,
    1 = all start together.
    """
    if mode not in ("sequence", "parallel", "any"):
        raise ValueError(f"unknown choreography mode {mode!r}")
    if not steps:
        raise ValueError("choreography needs at least one step")
    findings: list[dict] = []
    if not 0.0 <= lag_ratio <= 1.0:
        findings.append(_warn(
            "anim.lag-ratio-range",
            f"lag_ratio {lag_ratio:g} is outside 0-1",
            "0 = strict sequence, 0.2-0.5 = overlapping cascade, "
            "1 = simultaneous", level="error"))
        lag_ratio = min(1.0, max(0.0, lag_ratio))
    rows = []
    cursor = 0.0
    for i, step in enumerate(steps):
        dur = _step_ms(step)
        rate = str(step.get("rate", "smooth"))
        if rate not in RATE_FUNCTIONS:
            findings.append(_warn(
                "anim.unknown-rate",
                f"step {step.get('name', i)!r} rate {rate!r} unknown",
                "known rates: " + ", ".join(sorted(RATE_FUNCTIONS)),
                level="error"))
        if dur <= 0:
            findings.append(_warn(
                "anim.step-duration",
                f"step {step.get('name', i)!r} has duration {dur:g} ms",
                "every step needs a positive duration", level="error"))
        if mode == "parallel":
            start = 0.0
        elif i == 0:
            start = 0.0
        else:
            start = cursor
        rows.append({
            "name": str(step.get("name", f"step-{i + 1}")),
            "start_ms": round(start, 1),
            "end_ms": round(start + dur, 1),
            "duration_ms": dur,
            "start_frame": round(start / 1000.0 * fps),
            "duration_frames": max(1, round(dur / 1000.0 * fps)),
            "rate": rate,
        })
        # Next step starts lag_ratio into this one (sequence/any).
        cursor = start + dur * (1.0 - lag_ratio) if mode != "parallel" \
            else cursor
    if mode == "any":
        total = min(r["end_ms"] for r in rows)
        for r in rows:
            r["truncated"] = r["end_ms"] > total
    else:
        total = max(r["end_ms"] for r in rows)
    if total > 10_000:
        findings.append(_warn(
            "anim.choreo-long",
            f"choreography runs {total / 1000:.1f} s",
            "packaging animation over 10 s usually belongs in the "
            "edit, not one animated beat"))
    return {"mode": mode, "lag_ratio": lag_ratio, "fps": fps,
            "total_ms": round(total, 1),
            "total_frames": round(total / 1000.0 * fps),
            "steps": rows, "findings": findings}


# ---------------------------------------------------------------- exports

def _board_shots(board: dict) -> list[dict]:
    shots = board.get("shots") if isinstance(board, dict) else None
    if not shots:
        raise ValueError("board needs a non-empty 'shots' list")
    return shots


def _shot_seconds(shot: dict) -> float:
    secs = shot.get("seconds") or shot.get("duration_seconds") or 0
    if not secs:
        raise ValueError(
            f"shot {shot.get('id', '?')!r} has no seconds/duration")
    return float(secs)


def export_remotion(board: dict, fps: float = 30, width: int = 1080,
                    height: int = 1920,
                    comp_id: str = "PromptForgeFilm") -> dict:
    """Frame-accurate Remotion composition spec from a storyboard.

    Sequences are placed by ``from``/``durationInFrames`` exactly as
    Remotion's <Sequence> consumes them; shot boundaries double as
    beat markers for caption/SFX alignment in the render project.
    """
    sequences = []
    cursor = 0
    for i, shot in enumerate(_board_shots(board)):
        frames = max(1, round(_shot_seconds(shot) * fps))
        sequences.append({
            "name": str(shot.get("id") or shot.get("title")
                        or f"shot-{i + 1}"),
            "from": cursor,
            "durationInFrames": frames,
            "seconds": round(frames / fps, 3),
        })
        cursor += frames
    return {
        "target": "remotion", "id": comp_id, "fps": fps,
        "width": width, "height": height,
        "durationInFrames": cursor,
        "duration_seconds": round(cursor / fps, 3),
        "sequences": sequences,
        "beat_frames": [s["from"] for s in sequences],
        "usage": ("<Composition id durationInFrames fps width height> "
                  "with one <Sequence from durationInFrames> per entry; "
                  "animate inside a sequence with interpolate/spring "
                  "over useCurrentFrame()"),
    }


def export_manim(board: dict | None = None,
                 steps: list[dict] | None = None,
                 lag_ratio: float = 0.0,
                 class_name: str = "PromptForgeScene") -> dict:
    """Manim scene skeleton (text) from a board or choreography steps.

    The skeleton is a starting point the user fills with real
    mobjects; rate functions and LaggedStart carry the timing design
    over so the render matches the storyboard's intent.
    """
    if steps is None:
        steps = [{"name": str(s.get("id") or s.get("title")
                              or f"shot-{i + 1}"),
                  "seconds": _shot_seconds(s),
                  "rate": s.get("rate", "smooth")}
                 for i, s in enumerate(_board_shots(board or {}))]
    lines = [
        "# Generated by PromptForge anim export (skeleton — fill in "
        "mobjects).",
        "# Render: manim render -qm this_file.py " + class_name,
        "from manim import *",
        "",
        "",
        f"class {class_name}(Scene):",
        "    def construct(self):",
    ]
    plays = []
    for step in steps:
        name = re.sub(r"[^0-9a-zA-Z_]", "_", str(step["name"])) or "beat"
        rate = RATE_FUNCTIONS.get(str(step.get("rate", "smooth")),
                                  RATE_FUNCTIONS["smooth"])["manim"]
        secs = _step_ms(step) / 1000.0
        lines.append(f"        {name} = Text({step['name']!r})"
                     "  # TODO: real mobject")
        plays.append((name, secs, rate))
    if lag_ratio > 0 and len(plays) > 1:
        inner = ", ".join(
            f"FadeIn({n}, run_time={s:g}, rate_func={r})"
            for n, s, r in plays)
        lines.append(f"        self.play(LaggedStart({inner}, "
                     f"lag_ratio={lag_ratio:g}))")
    else:
        for name, secs, rate in plays:
            lines.append(f"        self.play(FadeIn({name}), "
                         f"run_time={secs:g}, rate_func={rate})")
    return {"target": "manim", "class_name": class_name,
            "lag_ratio": lag_ratio, "code": "\n".join(lines) + "\n"}


def gif_preview_spec(duration_s: float, fps: float = 12,
                     width: int = 480, height: int = 854,
                     colors: int = 256, dither: bool = True) -> dict:
    """Plan a GIF preview: palette cap, centisecond frame delay,
    dither choice and a rough size estimate (gifenc's constraints)."""
    if duration_s <= 0:
        raise ValueError("duration_s must be positive")
    findings = []
    if colors > 256:
        findings.append(_warn(
            "anim.gif-palette",
            f"GIF palette caps at 256 colors, asked {colors}",
            "quantize to <=256; 128 often halves size on flat graphics",
            level="error"))
        colors = 256
    # Browsers clamp sub-2cs delays unpredictably; 5cs (20 fps) is
    # the fastest delay that plays back as authored everywhere.
    delay_cs = max(5, round(100.0 / fps))
    effective_fps = 100.0 / delay_cs
    if fps > 20:
        findings.append(_warn(
            "anim.gif-fps",
            f"GIF delay granularity caps useful fps near 20 "
            f"(asked {fps:g}, effective {effective_fps:g})",
            "preview at 10-15 fps; keep 24/30 fps for the real render"))
    if duration_s > 10:
        findings.append(_warn(
            "anim.gif-long",
            f"{duration_s:g} s GIF will be heavy to share",
            "cut a <=6 s hook loop for previews"))
    frames = max(1, round(duration_s * effective_fps))
    # Heuristic: palette-indexed pixels compress to roughly
    # 0.05-0.15 bytes/px/frame for flat graphics, more with dither.
    per_px = 0.11 if dither else 0.07
    est_mb = frames * width * height * per_px / 1_000_000
    return {"target": "gif", "duration_s": duration_s,
            "fps": effective_fps, "frames": frames,
            "delay_cs": delay_cs, "width": width, "height": height,
            "colors": colors, "dither": dither,
            "estimated_mb": round(est_mb, 2),
            "note": "estimate only; flat vector-style frames land "
                    "below it, photographic frames above",
            "findings": findings}


# -------------------------------------------------------------- dispatch

def anim_payload(spec: dict) -> dict:
    """One entry for CLI/MCP: dispatch on the keys present in spec."""
    if not isinstance(spec, dict) or not spec:
        return {"rates": list_rates()}
    out: dict = {}
    if "counter" in spec:
        out["counter"] = counter_spec(**spec["counter"])
    if "gradient" in spec:
        out["gradient"] = gradient_spec(**spec["gradient"])
    if "stroke" in spec:
        out["stroke"] = stroke_draw_spec(**spec["stroke"])
    if "choreography" in spec:
        choreo = dict(spec["choreography"])
        out["choreography"] = choreography(
            choreo.pop("steps"), **choreo)
    if "export" in spec:
        exp = dict(spec["export"])
        target = exp.pop("target", "remotion")
        if target == "remotion":
            out["export"] = export_remotion(**exp)
        elif target == "manim":
            out["export"] = export_manim(**exp)
        elif target == "gif":
            out["export"] = gif_preview_spec(**exp)
        else:
            raise ValueError(f"unknown export target {target!r}")
    if "rate" in spec:
        name = str(spec["rate"])
        out["rate"] = {"name": name,
                       "samples": [round(rate_value(name, t / 10), 4)
                                   for t in range(11)]}
    if not out:
        out["rates"] = list_rates()
    return out
