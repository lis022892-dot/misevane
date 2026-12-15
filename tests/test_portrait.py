"""Portrait realism layer (v2.7): reference-conflict lint, blink
schedule, micro-motion, safe turn, negation classes, expression
plan, camera flaw packs, dynamic negatives."""
import pytest

from promptforge.portrait import (
    LOCK_SENTENCE, blink_schedule, camera_flaw_block,
    expression_plan, micro_motion_block, negation_lint,
    portrait_block, portrait_negatives, reference_conflict_lint,
    safe_turn)


def test_conflict_lint_flags_face_wording_with_reference():
    text = ("A stunningly beautiful girl with almond eyes and an "
            "oval face, visible pores, wearing a red dress.")
    rules = {f["rule"] for f in reference_conflict_lint(text)}
    assert any("face-shape" in r for r in rules)
    assert any("feature-shape" in r for r in rules)
    assert any("beauty" in r for r in rules)
    assert any("skin detail" in r for r in rules)
    assert any("outfit" in r for r in rules)


def test_conflict_lint_silent_without_reference():
    text = "almond eyes, oval face, wearing a red dress"
    assert reference_conflict_lint(text, has_reference=False) == []


def test_conflict_lint_passes_motion_only_text():
    text = LOCK_SENTENCE + " She turns slowly, hair lagging."
    assert reference_conflict_lint(text) == []


def test_blink_schedule_irregular_and_frame_snapped():
    blinks = blink_schedule(10.0, fps=24)
    assert len(blinks) >= 4
    intervals = [round(b2["t"] - b1["t"], 2)
                 for b1, b2 in zip(blinks, blinks[1:])]
    assert len(set(intervals)) > 1  # never a metronome
    for b in blinks:
        assert abs(b["t"] * 24 - b["frame"]) < 0.51
    # final blink closes just before the end (cut mid-reopen)
    assert blinks[-1]["t"] >= 9.5


def test_blink_schedule_deterministic_and_validates():
    assert blink_schedule(8.0) == blink_schedule(8.0)
    with pytest.raises(ValueError):
        blink_schedule(0)
    with pytest.raises(ValueError):
        blink_schedule(8.0, fps=0)


def test_micro_motion_block_carries_lag_chain_and_clean_skin():
    block = micro_motion_block(10.0, elements=("long_hair",
                                               "earrings"))
    assert "0.17-0.29s" in block
    assert "upper lid does the work" in block
    assert "fixed in space" in block
    assert "do not add pores" in block
    assert "earrings sway" in block
    # absent elements invent no motion
    assert "satin" not in micro_motion_block(10.0)


def test_safe_turn_directions():
    left = safe_turn("three_quarter_left")
    assert "frame-left" in left["safe"]
    assert "unseen" in left["risk"]
    with pytest.raises(ValueError):
        safe_turn("profile")


def test_negation_lint_only_flags_visible_objects():
    text = ("no background music, no text overlay, no drift, "
            "no flickering, no blur, no people")
    spans = [f["span"] for f in negation_lint(text)]
    assert spans == ["no blur", "no people"]


def test_expression_plan_axes_and_duration():
    plan = expression_plan("hurt_held_back", pressure=5,
                           amplitude=1, control=5)
    assert plan["seconds"] == (5, 6)
    assert "inner brows lift" in plan["visible_action"]
    assert "leak" in plan["leak_chain"]
    with pytest.raises(ValueError):
        expression_plan("joy")
    with pytest.raises(ValueError):
        expression_plan("alarm", pressure=9)


def test_camera_flaw_block_keeps_flaws_on_camera_layer():
    block = camera_flaw_block("phone")
    assert "autofocus hunting" in block
    assert "Exactly one" in block
    with pytest.raises(ValueError):
        camera_flaw_block("imax")


def test_portrait_negatives_dynamic_by_element():
    base = portrait_negatives()
    assert "face swap" in base
    assert "mole moving" not in base
    with_mole = portrait_negatives(("mole", "earrings"))
    assert "mole moving" in with_mole
    assert "earrings vanishing" in with_mole
    no_mole = portrait_negatives(("no_mole",))
    assert "new mole appearing" in no_mole
    assert "mole moving" not in no_mole


def test_portrait_block_composes_all_layers():
    block = portrait_block(seconds=10.0, pose="three_quarter_left",
                           elements=("long_hair", "earrings"),
                           device="phone", emotion="heart_moved")
    assert LOCK_SENTENCE in block
    assert "Safe turn:" in block
    assert "Performance (heart moved):" in block
    assert "Camera identity:" in block
    assert block.rstrip().endswith("new prop, earrings vanishing, "
                                   "earrings deforming.")


def test_reference_lock_three_part_syntax():
    from promptforge.portrait import reference_lock_block
    block = reference_lock_block()
    assert "@Image1 is the sole authority" in block
    assert "Inherit from @Image1 only:" in block
    assert "Do not inherit:" in block
    assert "Inherit nothing else" in block


def test_reference_set_plan_backwards_from_shots():
    from promptforge.portrait import reference_set_plan
    plan = reference_set_plan(("she walks toward camera full body",
                               "then turns away, back view",
                               "speaking dialogue close-up"))
    joined = " ".join(plan["photos"])
    assert "full-body" in joined
    assert "back view" in joined
    assert "mouth unobstructed" in joined
    assert "3-4 clear photos" in plan["rules"]


def test_negative_routing_per_model():
    from promptforge.portrait import negative_routing
    assert "backfires" in negative_routing("runway")
    assert "noun phrases" in negative_routing("veo")
    with pytest.raises(ValueError):
        negative_routing("unknown-model")


def test_character_passport_word_for_word_and_wpm():
    from promptforge.portrait import character_passport
    p = character_passport("Momo", "Momo, 22, bob haircut.",
                           voice_line="one two three four five "
                                      "six seven eight nine ten",
                           wpm=120)
    assert p["voice"]["seconds"] == 5.0
    assert len(p["expression_grid"]) == 6
    assert "word-for-word" in p["reuse_rule"]
    with pytest.raises(ValueError):
        character_passport("X", "  ")
