"""Code-animation layer (anim.py): rate functions, counter tween,
choreography combinators, one-board exports. Learned 2026-12-15 from
a 14-repo animation roundup; see anim.py header for attribution."""
import json

import pytest

from promptforge.anim import (anim_payload, choreography, color_lerp,
                              counter_spec, export_manim,
                              export_remotion, gif_preview_spec,
                              gradient_spec, list_rates, rate_value,
                              stroke_draw_spec)
from promptforge.cli import main


def test_rate_endpoints():
    for name in ("linear", "smooth", "rush_into", "rush_from",
                 "slow_into", "double_smooth", "exponential_decay"):
        assert rate_value(name, 0) == pytest.approx(0.0)
        assert rate_value(name, 1) == pytest.approx(1.0)
    for name in ("there_and_back", "there_and_back_with_pause",
                 "wiggle"):
        assert rate_value(name, 0) == pytest.approx(0.0)
        assert rate_value(name, 1) == pytest.approx(0.0)
    assert rate_value("there_and_back", 0.5) == pytest.approx(1.0)
    assert rate_value("there_and_back_with_pause", 0.5) == 1.0


def test_rate_shapes_differ():
    # rush_into is behind smooth mid-way; rush_from is ahead.
    assert rate_value("rush_into", 0.5) < rate_value("smooth", 0.5)
    assert rate_value("rush_from", 0.5) > rate_value("smooth", 0.5)
    assert rate_value("slow_into", 0.5) > 0.8
    with pytest.raises(ValueError):
        rate_value("nope", 0.5)
    assert len(list_rates()) == 10


def test_counter_lands_exactly_and_formats():
    spec = counter_spec(0, 188869, duration_ms=1200, fps=30,
                        suffix=" views")
    assert spec["frames"][-1]["value"] == 188869
    assert spec["final_text"] == "188,869 views"
    assert spec["frames"][0]["text"] == "0 views"
    values = [f["value"] for f in spec["frames"]]
    assert values == sorted(values)
    assert spec["findings"] == []


def test_counter_lint():
    flat = counter_spec(5, 5)
    assert any(f["rule"] == "anim.counter-flat"
               and f["level"] == "error" for f in flat["findings"])
    returning = counter_spec(0, 100, rate="there_and_back")
    assert any(f["rule"] == "anim.counter-returning-rate"
               for f in returning["findings"])
    fast = counter_spec(0, 100, duration_ms=100)
    assert any(f["rule"] == "anim.counter-too-fast"
               for f in fast["findings"])


def test_color_and_gradient():
    assert color_lerp("#000000", "#ffffff", 0.5) == "#808080"
    grad = gradient_spec(["#000000", "#ff0000", "#ffffff"], steps=5)
    assert grad["colors"][0] == "#000000"
    assert grad["colors"][2] == "#ff0000"
    assert grad["colors"][-1] == "#ffffff"
    with pytest.raises(ValueError):
        color_lerp("red", "#ffffff", 0.5)


def test_stroke_draw():
    spec = stroke_draw_spec(400, duration_ms=1000, fps=10)
    assert spec["frames"][0]["dashoffset"] == 400
    assert spec["frames"][-1]["dashoffset"] == 0
    offsets = [f["dashoffset"] for f in spec["frames"]]
    assert offsets == sorted(offsets, reverse=True)


STEPS = [{"name": "title", "duration_ms": 600, "rate": "rush_from"},
         {"name": "chart", "duration_ms": 1000, "rate": "slow_into"},
         {"name": "cta", "seconds": 0.8}]


def test_choreography_sequence_and_lag():
    seq = choreography(STEPS, fps=30)
    assert [s["start_ms"] for s in seq["steps"]] == [0, 600, 1600]
    assert seq["total_ms"] == 2400
    assert seq["total_frames"] == 72
    lagged = choreography(STEPS, lag_ratio=0.5, fps=30)
    # each step starts halfway into the previous one
    assert lagged["steps"][1]["start_ms"] == 300
    assert lagged["steps"][2]["start_ms"] == 800
    assert lagged["total_ms"] == 1600


def test_choreography_parallel_any_and_lint():
    par = choreography(STEPS, mode="parallel")
    assert all(s["start_ms"] == 0 for s in par["steps"])
    assert par["total_ms"] == 1000
    any_mode = choreography(STEPS, mode="any")
    assert any_mode["total_ms"] == 600
    assert any_mode["steps"][1]["truncated"] is True
    bad = choreography([{"name": "x", "duration_ms": 0,
                         "rate": "bogus"}], lag_ratio=2)
    rules = {f["rule"] for f in bad["findings"]}
    assert {"anim.lag-ratio-range", "anim.unknown-rate",
            "anim.step-duration"} <= rules


BOARD = {"shots": [{"id": "S01", "seconds": 3},
                   {"id": "S02", "seconds": 2.5},
                   {"id": "S03", "duration_seconds": 4}]}


def test_export_remotion_frame_math():
    spec = export_remotion(BOARD, fps=30)
    assert spec["durationInFrames"] == 90 + 75 + 120
    assert [s["from"] for s in spec["sequences"]] == [0, 90, 165]
    assert spec["beat_frames"] == [0, 90, 165]
    assert spec["duration_seconds"] == pytest.approx(9.5)


def test_export_manim_skeleton():
    spec = export_manim(board=BOARD, lag_ratio=0.3)
    assert "class PromptForgeScene(Scene):" in spec["code"]
    assert "LaggedStart(" in spec["code"]
    assert "lag_ratio=0.3" in spec["code"]
    plain = export_manim(steps=STEPS)
    assert "rate_func=rush_from" in plain["code"]
    assert "run_time=1" in plain["code"]


def test_gif_preview_plan():
    spec = gif_preview_spec(6, fps=30, colors=512)
    assert spec["colors"] == 256
    assert spec["delay_cs"] >= 2
    assert spec["fps"] <= 20
    rules = {f["rule"] for f in spec["findings"]}
    assert "anim.gif-palette" in rules
    assert "anim.gif-fps" in rules
    assert spec["estimated_mb"] > 0


def test_anim_payload_dispatch():
    out = anim_payload({"counter": {"start": 0, "end": 42},
                        "rate": "smooth"})
    assert out["counter"]["final_text"] == "42"
    assert out["rate"]["samples"][0] == 0
    assert out["rate"]["samples"][-1] == 1
    assert "rates" in anim_payload({})


def test_cli_anim_counter(capsys):
    rc = main(["anim", "counter", "--to", "188869", "--ms", "900",
               "--suffix", " views"])
    assert rc == 0
    assert "188,869 views" in capsys.readouterr().out


def test_cli_anim_choreo_and_export(tmp_path, capsys):
    steps_file = tmp_path / "steps.json"
    steps_file.write_text(json.dumps(STEPS), encoding="utf-8")
    rc = main(["anim", "choreo", str(steps_file),
               "--lag-ratio", "0.5"])
    assert rc == 0
    assert "total 1600ms" in capsys.readouterr().out
    board_file = tmp_path / "board.json"
    board_file.write_text(json.dumps(BOARD), encoding="utf-8")
    rc = main(["anim", "export", str(board_file),
               "--target", "remotion"])
    assert rc == 0
    assert '"durationInFrames": 285' in capsys.readouterr().out
    rc = main(["anim", "export", str(board_file),
               "--target", "manim"])
    assert rc == 0
    assert "class PromptForgeScene" in capsys.readouterr().out


def test_mcp_motion_spec_anim():
    from promptforge.mcp_server import handle
    resp = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": "motion_spec", "arguments": {
                       "anim": {"counter": {"start": 0, "end": 100},
                                "choreography": {
                                    "steps": STEPS,
                                    "lag_ratio": 0.5}}}}})
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert payload["anim"]["counter"]["final_text"] == "100"
    assert payload["anim"]["choreography"]["total_ms"] == 1600
