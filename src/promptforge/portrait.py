"""Portrait realism layer (v2.7): keep the locked face, kill the
mannequin feel.

Learned 2026-12-15 from the half_of_snow roundup of 15 open-source
portrait-video prompt repos, verified one by one (report:
promptforge-research/half-of-snow-15/verify.md). MIT-licensed
sources adapted with attribution: zhouwei713/facial-expression-
prompting (expression anatomy), zhouwei713/seedance-prompt
(camera-layer flaw packs), gbeyrouti/seedance-prompting-claude-skill
(negation classes, default-attractor model), xiaoan13joy/
realistic-video-prompts (do-not-restate-the-reference, shot-size
skin limiter). liangdabiao/realistic-portrait-video and
velokey-ai/awesome-seedance-2.5-prompts carry no licence: method
only, zero copied text. AtlasCloudAI content is CC BY 4.0 but is a
paid-API funnel; only its generic constraint-tail idea is used.

House rule that overrides the roundup where they conflict: skin
stays clean with makeup intact ("micro-flaw" standard). Realism
comes from motion timing, light behaviour and camera physics —
never from piling on pores, redness or blemishes the lock portrait
does not show. Every function here is written to that standard.

What this module adds over realism.py / auto.py vividness:
- reference_conflict_lint: when a lock portrait / first frame is
  attached, text that re-describes face shape, features, outfit or
  generic beauty fights the image and the model obeys the text —
  that is the face-swap mechanism. Flag it, keep one lock sentence.
- blink_schedule: irregular, frame-snapped blink times with mixed
  blink types and an optional end-mid-reopen cut. Equal intervals
  read as a metronome.
- micro_motion_block: gaze -> head -> hair lag chain with numbers,
  anatomical blink, catchlight that travels with the eyeball, a
  light patch fixed in space, secondary motion picked only from
  elements actually visible in the lock frame.
- safe_turn: which way a three-quarter face may turn without
  inventing the unseen half.
- negation_lint: negations only work on references, default
  generation tracks and manufacturing defects; negating a visible
  object summons it. Rewrite those positively.
- expression_plan: pressure / amplitude / control as three axes,
  translated to visible anatomy with a leak chain and a duration
  picked by beat count.
- camera_flaw_block: device flaw packs kept on the camera layer
  (focus hunt, exposure drift, late follow) so skin stays clean.
- portrait_negatives: dynamic negative list assembled from what
  the lock frame actually contains; absent elements drop their
  negatives instead of naming things that were never there.
"""
from __future__ import annotations

import random
import re

__all__ = [
    "LOCK_SENTENCE",
    "blink_schedule",
    "camera_flaw_block",
    "expression_plan",
    "micro_motion_block",
    "negation_lint",
    "portrait_block",
    "portrait_negatives",
    "character_passport",
    "negative_routing",
    "reference_conflict_lint",
    "reference_lock_block",
    "reference_set_plan",
    "safe_turn",
]

# The one identity sentence allowed to survive next to a lock
# portrait. Everything else about the face belongs to the image.
LOCK_SENTENCE = (
    "Identity lock: the first frame fixes this exact face — bone "
    "structure, feature spacing and proportions stay unchanged for "
    "the whole clip; do not redesign the person. All facial detail "
    "comes from the frame, not from this text.")


# ---------------------------------------------------------------------------
# Reference-conflict lint: text vs image, text wins, face swaps.
# ---------------------------------------------------------------------------

_FACE_SHAPE_RE = re.compile(
    r"oval face|heart[- ]shaped face|v[- ]line jaw|round (face|cheeks)|"
    r"full cheeks|apple cheeks|pointed chin|瓜子脸|鹅蛋脸|小 ?V ?脸|"
    r"圆润(的)?(脸|下颌)|饱满苹果肌", re.I)
_FEATURE_RE = re.compile(
    r"almond eyes|big (round )?eyes|high (nose )?bridge|small nose|"
    r"cherry lips|full (lower )?lip|thick brows|arched brows|"
    r"杏仁眼|丹凤眼|大眼睛|高挺鼻梁|鼻头圆润|樱桃小嘴|眉身较浓|"
    r"下唇(略)?饱满", re.I)
_GENERIC_BEAUTY_RE = re.compile(
    r"stunningly beautiful|breathtakingly gorgeous|ethereal beauty|"
    r"typical (east asian )?beauty|绝美|精致|清纯|高级感|唯美温柔|"
    r"典型东亚美女", re.I)
_INVENTED_SKIN_RE = re.compile(
    r"visible pores|enlarged pores|peach fuzz|freckles|beauty mark|"
    r"细密毛孔|粗毛孔|雀斑|绒毛|口角小痣", re.I)
_OUTFIT_REDESCRIBE_RE = re.compile(
    r"wearing a (red|blue|black|white|pink|green) (dress|top|skirt|"
    r"shirt|jacket)|身穿|穿着.{0,8}(裙|上衣|外套)", re.I)

_CONFLICT_RULES = [
    ("face-shape wording fights the lock frame", _FACE_SHAPE_RE,
     "delete the face-shape description; the lock frame already "
     "carries it and the text version will win and swap the face"),
    ("feature-shape wording fights the lock frame", _FEATURE_RE,
     "delete feature shapes (eyes/nose/lips/brows); keep only the "
     "identity lock sentence"),
    ("generic beauty adjectives invite the average face",
     _GENERIC_BEAUTY_RE,
     "replace beauty adjectives with visible motion: irregular "
     "blinks, breath, hair lagging half a beat"),
    ("skin detail the lock frame may not show", _INVENTED_SKIN_RE,
     "only name skin detail verified in the lock frame; invented "
     "pores/freckles/moles get amplified and drift the face"),
    ("outfit redescription fights the lock frame",
     _OUTFIT_REDESCRIBE_RE,
     "the frame already shows the outfit; text only needs garment "
     "behaviour (how cloth moves), not what it is"),
]


def reference_conflict_lint(text: str,
                            has_reference: bool = True) -> list[dict]:
    """Flag prompt text that fights an attached lock portrait.

    With no reference attached the same wording is legitimate
    character description, so the lint stays silent.
    """
    if not has_reference:
        return []
    findings = []
    for rule, pat, fix in _CONFLICT_RULES:
        for m in pat.finditer(text or ""):
            findings.append({"rule": rule, "span": m.group(0),
                             "fix": fix, "level": "warning"})
    return findings


# ---------------------------------------------------------------------------
# Blink schedule: irregular, frame-snapped, mixed types.
# ---------------------------------------------------------------------------

_BLINK_TYPES = ("short blink", "shallow blink, lids almost meeting",
                "short blink", "slow blink")


def blink_schedule(seconds: float, fps: int = 24,
                   seed: int = 7) -> list[dict]:
    """Blink times for a portrait clip.

    Intervals vary (roughly 1.3-2.6s, never metronomic), every time
    snaps to a whole frame at ``fps``, types mix short / shallow /
    slow, and the last blink is placed so the clip can cut while
    the lids are still reopening — the way a slice of real footage
    ends. Deterministic for a given seed so specs are reproducible.
    """
    if seconds <= 0:
        raise ValueError("seconds must be positive")
    if fps <= 0:
        raise ValueError("fps must be positive")
    rng = random.Random(seed)
    times: list[float] = []
    t = rng.uniform(0.9, 1.6)
    while t < seconds - 0.45:
        times.append(round(round(t * fps) / fps, 2))
        t += rng.uniform(1.3, 2.6)
    # End-mid-reopen: final blink closes ~0.08s before the end.
    end_blink = round(round((seconds - 0.08) * fps) / fps, 2)
    if not times or end_blink - times[-1] > 0.7:
        times.append(end_blink)
    return [{"t": t, "type": _BLINK_TYPES[i % len(_BLINK_TYPES)],
             "frame": round(t * fps)}
            for i, t in enumerate(times)]


# ---------------------------------------------------------------------------
# Micro-motion block: lag chain, anatomical blink, light behaviour.
# ---------------------------------------------------------------------------

_SECONDARY = {
    "long_hair": ("hair roots follow the head turn while the tips "
                  "slide half a beat late across cheek and shoulder, "
                  "settling with a little inertia; where a strand "
                  "touches skin it bends, then opens again as it "
                  "leaves"),
    "flyaways": ("backlit flyaway hairs drift almost imperceptibly "
                 "at the frame edge, vanishing against the dark "
                 "background and reappearing against lit skin"),
    "earrings": ("the earrings sway a fraction after each head "
                 "movement, their highlight points shifting, then "
                 "settle"),
    "satin": ("the satin neckline's sheen flows slowly with each "
              "shallow breath; straps stay exactly where they are"),
    "knit": ("the knit collar rises and falls almost invisibly "
             "with breathing; its texture stays put, never crawling"),
    "collarbone": ("breathing reads only in the collarbone and the "
                   "neck tendon line; on a turn, one tendon line "
                   "shows briefly"),
}


def micro_motion_block(seconds: float = 10.0, fps: int = 24,
                       elements: tuple[str, ...] = ("long_hair",),
                       seed: int = 7) -> str:
    """Prompt block that makes a near-still portrait read alive.

    ``elements`` names what is actually visible in the lock frame
    (long_hair / flyaways / earrings / satin / knit / collarbone);
    secondary motion is only written for those — inventing motion
    for absent elements invents the elements too.
    """
    blinks = blink_schedule(seconds, fps=fps, seed=seed)
    blink_text = ", ".join(f"{b['t']:.2f}s {b['type']}"
                           for b in blinks)
    parts = [
        "Micro-motion: the gaze moves first and gives the "
        "direction; the head follows 0.17-0.29s later; hair tips "
        "and accessories trail a further 0.20-0.28s and settle "
        "0.35-0.54s after the head stops. Nothing moves in "
        "lockstep.",
        f"Blinks at {blink_text} — irregular intervals, never "
        "metronomic. Each blink is anatomical: the upper lid does "
        "the work, the lower lid only meets it slightly; the lid "
        "crease flattens as the eye closes and folds back as it "
        "opens; on reopening the lower part of the iris shows "
        "first. Both eyes always share one target.",
        "Light behaviour: one named light source only. The "
        "catchlight travels a little across the iris as the eye "
        "turns and is covered continuously by the upper lid on a "
        "blink. Any bright patch the light throws on neck or "
        "chest stays fixed in space — it deforms slightly over "
        "the skin as she breathes, it does not travel with her. "
        "Exposure, light direction and colour temperature hold "
        "steady for the whole clip.",
        "Skin: keep the lock frame's own clean skin and intact "
        "makeup, tone stable throughout; do not add pores, "
        "redness or blemishes the frame does not show. Realism "
        "here is timing and light, not added flaws.",
    ]
    for el in elements:
        if el in _SECONDARY:
            parts.append("Secondary motion: " + _SECONDARY[el] + ".")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Safe turn geometry.
# ---------------------------------------------------------------------------

def safe_turn(pose: str) -> dict:
    """Which way a locked face may turn without inventing skin.

    ``pose``: three_quarter_left (nose pointing frame-left),
    three_quarter_right, or front. Turning toward the already
    visible cheek reveals more of what the frame captured; turning
    the other way forces the model to invent the unseen half —
    the classic default-face swap.
    """
    table = {
        "three_quarter_left": {
            "safe": "gaze drops toward frame-left, head turns a "
                    "little further frame-left, chin tucks slightly; "
                    "the visible frame-right cheek and ear open up, "
                    "zero unseen area exposed",
            "risk": "turning frame-right flips the unseen half "
                    "into view and the model invents a default face"},
        "three_quarter_right": {
            "safe": "gaze drops toward frame-right, head turns a "
                    "little further frame-right, chin tucks "
                    "slightly; the visible frame-left cheek and ear "
                    "open up, zero unseen area exposed",
            "risk": "turning frame-left flips the unseen half "
                    "into view and the model invents a default face"},
        "front": {
            "safe": "deviate only 3-5 degrees toward the more "
                    "evenly lit or less hair-covered side, or tuck "
                    "the chin slightly",
            "risk": "a full profile exposes an unseen jawline and "
                    "ear the model has to invent"},
    }
    if pose not in table:
        raise ValueError(f"unknown pose: {pose!r} "
                         f"(expected one of {sorted(table)})")
    return {"pose": pose, **table[pose],
            "return": "end back near the opening angle and "
                      "position; stay inside what the frame showed"}


# ---------------------------------------------------------------------------
# Negation lint: three classes work, the fourth summons.
# ---------------------------------------------------------------------------

_NEGATION_RE = re.compile(r"\bno\s+([a-z][a-z\- ]{1,30}?)(?=[,.;]|$)",
                          re.I)
_DEFECT_WORDS = {
    "drift", "deformation", "flickering", "flicker", "morphing",
    "warping", "clones", "twins", "duplicate", "duplicates",
    "subtitles", "text", "watermark", "watermarks", "logo",
    "music", "distortion", "extra fingers", "deformed hands",
}
# Negating these visible things tends to summon them; rewrite as
# the positive state instead.
_SUMMONS = {
    "blur": "sharp, in focus",
    "people": "she is alone in frame",
    "crowd": "an empty background",
    "glasses": "bare eyes, nothing on the face",
    "hat": "hair fully visible",
    "smile": "a neutral, resting mouth",
    "tears": "dry eyes, moisture only",
}


def negation_lint(text: str) -> list[dict]:
    """Flag 'no X' negations that name visible objects.

    Negation reliably excludes three things: reference material
    (do not use the people in image 2), default generation tracks
    (no background music, no text overlay) and manufacturing
    defects (no drift, no flicker). Negating a visible object
    ("no blur", "no people") primes the model with the object;
    those get a positive rewrite.
    """
    findings = []
    for m in _NEGATION_RE.finditer(text or ""):
        obj = m.group(1).strip().lower()
        head = obj.split()[0] if obj else ""
        if obj in _DEFECT_WORDS or head in _DEFECT_WORDS:
            continue
        if obj in _SUMMONS or head in _SUMMONS:
            rewrite = _SUMMONS.get(obj) or _SUMMONS[head]
            findings.append({
                "rule": "negation names a visible object",
                "span": m.group(0),
                "fix": f"write the positive state instead: "
                       f"\"{rewrite}\"",
                "level": "warning"})
    return findings


# ---------------------------------------------------------------------------
# Expression plan: three axes -> visible anatomy.
# ---------------------------------------------------------------------------

_EXPRESSIONS = {
    "restrained_amusement": (
        "cheeks lift mildly, lip corners rise with one corner "
        "arriving a beat late, outer eyes narrow slightly; no "
        "instant full tooth smile"),
    "hurt_held_back": (
        "inner brows lift, lower lids firm, lips press then "
        "release, chin tightens; jaw stays small, eye moisture "
        "rises without tears falling"),
    "disappointment": (
        "attentive eyes lose focus and drop, inner brows lift "
        "softly, lip corners turn down a fraction, jaw releases "
        "on a longer exhale"),
    "restrained_anger": (
        "brows knit and press down, lids tighten, lips compress "
        "or the jaw firms, gaze fixes and holds; eyes do not "
        "widen — widening reads as fear"),
    "alarm": (
        "brows rise, upper lids lift showing more iris, lower "
        "lids stay tense, lips part on a short inhale"),
    "contempt": (
        "one lip corner tightens and lifts alone, lids narrow, "
        "gaze slides sideways; keep the asymmetry"),
    "numbness": (
        "facial activity reduces without vanishing: unfixed gaze, "
        "slower blinks, softly released jaw, minimal lip "
        "movement, reactions arriving late"),
    "heart_moved": (
        "gaze meets the lens and softens, brows relax, breath "
        "catches once, a small asymmetric smile leaks before she "
        "looks away"),
}


def expression_plan(emotion: str, pressure: int = 3,
                    amplitude: int = 2, control: int = 4) -> dict:
    """Translate an emotion into shootable facial action.

    Three independent axes (1-5): inner pressure, outer amplitude,
    self-control. High pressure + low amplitude + high control is
    the restrained read (unfocused gaze, tight jaw, shallow
    breath) — not crying, not shouting. Duration follows beat
    count: one micro-expression 3-4s, recognise+mask+afterglow
    5-6s, interactive exchange 7-9s, multi-stage reversal 10-15s;
    pick the shortest clip that holds the beats.
    """
    if emotion not in _EXPRESSIONS:
        raise ValueError(f"unknown emotion: {emotion!r} "
                         f"(expected one of {sorted(_EXPRESSIONS)})")
    for name, v in (("pressure", pressure), ("amplitude", amplitude),
                    ("control", control)):
        if not 1 <= v <= 5:
            raise ValueError(f"{name} must be 1-5, got {v}")
    beats = ["trigger", "recognise", "resist", "leak", "peak",
             "afterglow"]
    if amplitude >= 4:
        seconds = (7, 9)
    elif pressure >= 4 and control >= 4:
        seconds = (5, 6)
    else:
        seconds = (3, 4)
    return {
        "emotion": emotion,
        "axes": {"pressure": pressure, "amplitude": amplitude,
                 "control": control},
        "visible_action": _EXPRESSIONS[emotion],
        "leak_chain": " -> ".join(beats),
        "propagation": ("eyes first, then lids and brow line, then "
                        "lip corners and jaw, then breath, shoulders "
                        "and hands"),
        "seconds": seconds,
        "camera": ("the camera serves the emotion and stops when "
                   "the job is done: slow push on the held breath "
                   "for suppression, slight retreat with headroom "
                   "for disappointment, locked frame for numbness"),
        "conflicts": ("no broad symmetric smile over grief or "
                      "contempt; no jaw drop and lip compression "
                      "in the same instant; perfect bilateral "
                      "symmetry reads synthetic"),
    }


# ---------------------------------------------------------------------------
# Camera-layer flaw packs (skin stays clean).
# ---------------------------------------------------------------------------

_CAMERA_FLAWS = {
    "phone": ("shot on a phone front camera held at arm's length: "
              "mild wide-angle stretch at the edges, electronic "
              "stabilisation smoothing with a faint lag, autofocus "
              "hunting once before it settles on the eyes, "
              "exposure breathing a stop as she moves, framing a "
              "touch imperfect — headroom uneven, horizon off by a "
              "degree"),
    "dv": ("early-2000s DV camcorder: compression artefacts in "
           "flat areas, colours slightly faded, handheld shake, "
           "autofocus searching, exposure pumping when the light "
           "changes"),
    "vhs": ("VHS tape: scan lines, colour bleeding past edges, "
            "tracking noise at the frame bottom, soft detail"),
    "super8": ("Super 8 film: visible grain, vignette, occasional "
               "hairline scratches, 18fps motion cadence"),
    "cctv": ("fixed security camera high in the corner: wide "
             "distortion, low frame rate, flat light, no audio"),
    "clean": ("clean modern camera, but the operator is human: "
              "the follow arrives a fraction late on her turn, "
              "focus rests on the background for two frames before "
              "finding her eyes, exposure lifts briefly then "
              "settles"),
}

_NON_PERFECT_EVENTS = (
    "one imperfect event inside the timeline: the camera follows "
    "her turn a beat late, or focus slips to the background and "
    "comes back, or exposure brightens for a moment and recovers. "
    "Exactly one — a pile of flaws reads as a filter.")


def camera_flaw_block(device: str = "phone") -> str:
    """Device identity + flaw pack, kept on the camera layer.

    The anti-polish move that survives the clean-skin standard:
    flaws live in focus, exposure and framing, never in added
    skin damage.
    """
    if device not in _CAMERA_FLAWS:
        raise ValueError(f"unknown device: {device!r} "
                         f"(expected one of {sorted(_CAMERA_FLAWS)})")
    return ("Camera identity: " + _CAMERA_FLAWS[device] + ". "
            + _NON_PERFECT_EVENTS)


# ---------------------------------------------------------------------------
# Dynamic negatives from what the frame actually contains.
# ---------------------------------------------------------------------------

_NEGATIVE_BASE = (
    "face swap", "face redraw", "feature drift", "jaw widening",
    "nose growing", "eyes shrinking", "brow thickening",
    "hairline drift", "iris texture jumping", "crossed eyes",
    "eyes looking two ways", "iris floating on closed lids",
    "instant blink snap", "metronome blinking", "neck stretching",
    "shoulder misalignment", "waxy skin", "heavy beauty filter",
    "floating pores", "new coarse pores", "skin tone flicker",
    "hair passing through skin or eyes",
    "whole head of hair swinging as one sheet",
    "light patch travelling with the person", "light switching sides",
    "exposure jumping", "focus pumping", "sudden zoom",
    "transition", "slow motion", "ghost overlay", "border",
    "watermark", "subtitles", "stickers", "new person", "new prop",
)

_NEGATIVE_BY_ELEMENT = {
    "mole": ("mole moving", "mole vanishing"),
    "no_mole": ("new mole appearing",),
    "bangs": ("bangs switching sides",),
    "earrings": ("earrings vanishing", "earrings deforming"),
    "hairpin": ("hairpin vanishing", "hairpin deforming"),
    "glasses": ("glasses deforming", "lens reflections jumping"),
    "necklace": ("necklace vanishing",),
    "straps": ("strap slipping", "strap changing position"),
    "scarf": ("scarf deforming",),
    "satin": ("satin turning matte",),
}


def portrait_negatives(elements: tuple[str, ...] = ()) -> list[str]:
    """Assemble the anti-face-swap negative list dynamically.

    Base defects always apply. Element negatives only join when
    the lock frame actually contains the element — naming a mole
    that was never there teaches the model to draw one. Pass
    ``no_mole`` when the frame verifiably has none.
    """
    out = list(_NEGATIVE_BASE)
    for el in elements:
        for item in _NEGATIVE_BY_ELEMENT.get(el, ()):
            if item not in out:
                out.append(item)
    return out


# ---------------------------------------------------------------------------
# Composed block.
# ---------------------------------------------------------------------------

def portrait_block(seconds: float = 10.0, fps: int = 24,
                   pose: str = "front",
                   elements: tuple[str, ...] = ("long_hair",),
                   device: str | None = None,
                   emotion: str | None = None,
                   seed: int = 7) -> str:
    """Full portrait-realism prompt block for a locked-face clip."""
    turn = safe_turn(pose)
    parts = [LOCK_SENTENCE,
             micro_motion_block(seconds, fps=fps,
                                elements=elements, seed=seed),
             f"Safe turn: {turn['safe']}. Avoid: {turn['risk']}. "
             f"{turn['return'].capitalize()}."]
    if emotion:
        plan = expression_plan(emotion)
        parts.append(
            f"Performance ({emotion.replace('_', ' ')}): "
            f"{plan['visible_action']}. Leak chain: "
            f"{plan['leak_chain']}; propagation: "
            f"{plan['propagation']}.")
    if device:
        parts.append(camera_flaw_block(device))
    parts.append("Negative: "
                 + ", ".join(portrait_negatives(elements)) + ".")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Reference lock three-part syntax + reference-set design.
# (LearnPrompt identity-lock summary + refvid set design, CC BY 4.0,
# structure only; velokey community prompts: structure only, the
# original authors keep their rights.)
# ---------------------------------------------------------------------------

def reference_lock_block(token: str = "@Image1",
                         inherit: tuple[str, ...] = (
                             "identity and face", "hairstyle",
                             "outfit", "accessories"),
                         not_inherit: tuple[str, ...] = (
                             "the reference sheet layout", "panels",
                             "labels or text", "colour swatches",
                             "background")) -> str:
    """Name the reference with a stable token, enumerate what to
    inherit, enumerate what must not be inherited, and close with
    the inherit-nothing-else clause — the part that separates
    working locks from broken ones. Refer to the person by the
    token, never by re-describing their appearance in words."""
    return (f"Reference lock: {token} is the sole authority for "
            f"this person and replaces any earlier performer "
            f"reference. Inherit from {token} only: "
            + ", ".join(inherit)
            + ". Do not inherit: " + ", ".join(not_inherit)
            + ". Inherit nothing else from the reference. In the "
              f"shot text, name the person as {token}; do not "
              "re-describe the face in words.")


def reference_set_plan(shots: tuple[str, ...]) -> dict:
    """Design the reference photo set backwards from the shots.

    Whatever angle, pose, expression or light a planned shot
    needs, the set must already contain it — the model cannot
    invent the unseen side faithfully. Rules: 3-4 clear photos,
    varied angles, one subject per set, expression pre-matched
    to the scene, mouth unobstructed for speaking shots, light
    in the photos matched to the scene light so skin tone holds.
    """
    needs = []
    text = " ".join(shots).lower()
    if any(w in text for w in ("walk", "full body", "全身", "走")):
        needs.append("one full-body photo (fixes height and "
                     "proportions)")
    if any(w in text for w in ("back", "背影", "turn away")):
        needs.append("one back view (hair and shoulders from "
                     "behind)")
    if any(w in text for w in ("profile", "side", "侧面", "侧脸")):
        needs.append("one profile or three-quarter view on the "
                     "side the shot uses")
    if any(w in text for w in ("speak", "dialogue", "talk", "说话",
                               "对白")):
        needs.append("one front photo with the mouth unobstructed "
                     "and a calm expression")
    if any(w in text for w in ("smile", "laugh", "cheer", "笑",
                               "欢呼")):
        needs.append("one photo already wearing the scene's "
                     "expression (do not ask a stern photo to "
                     "cheer)")
    if any(w in text for w in ("candle", "warm", "night", "烛光",
                               "暖光", "夜")):
        needs.append("one photo in matching warm/low light so "
                     "skin tone survives the scene light")
    if not needs:
        needs.append("front face, three-quarter view, and one "
                     "full-body photo")
    return {"photos": needs,
            "rules": ("3-4 clear photos, different angles, one "
                      "subject per set; two people get two sets; "
                      "expression and light pre-matched to the "
                      "scene; glasses/hairline visible if the "
                      "shots show them")}


# ---------------------------------------------------------------------------
# Per-model negative routing: the same negative list helps on one
# frontend and backfires on another. (jnMetaCode routing table,
# MIT, adapted.)
# ---------------------------------------------------------------------------

_NEGATIVE_ROUTING = {
    "veo": ("noun phrases only in the negative field "
            "(\"extra limbs, glitch morphs\"); no \"no/don't\" "
            "commands"),
    "runway": ("no negative field support — \"avoid X / no X\" "
               "backfires; describe only what should appear"),
    "seedance": ("no reliable negative field; negate by "
                 "describing the wanted state positively"),
    "kling": ("negative field only for stability artefacts "
              "(sliding feet, extra fingers, morphing); never "
              "generic quality words; one banned word can kill "
              "the whole prompt"),
    "hailuo": ("negatives sparingly, concrete artefacts only"),
    "wan": ("default set: morphing, warping, face deformation, "
            "flickering"),
    "sora": ("no negative field; guardrail sentences instead "
             "(\"original characters only, no logos or text\")"),
    "generic": ("say what stays still instead of negating: "
                "\"keep framing, background and style exactly "
                "as in the photo\""),
}


def negative_routing(model: str) -> str:
    """How to phrase negatives for one model frontend."""
    key = (model or "generic").lower()
    if key not in _NEGATIVE_ROUTING:
        raise ValueError(f"unknown model: {model!r} (expected one "
                         f"of {sorted(_NEGATIVE_ROUTING)})")
    return _NEGATIVE_ROUTING[key]


# ---------------------------------------------------------------------------
# Character passport: word-for-word identity text + expression grid
# + voice line measured in wpm. (vargHQ character-passport
# structure, MIT; no varg API involved.)
# ---------------------------------------------------------------------------

_PASSPORT_EXPRESSIONS = ("neutral rest", "small asymmetric smile",
                         "surprise inhale", "hurt held back",
                         "restrained anger", "heart moved")


def character_passport(name: str, identity_text: str,
                       voice_line: str = "",
                       wpm: int = 150) -> dict:
    """A reusable identity pack for one character.

    ``identity_text`` is reused word-for-word in every prompt —
    paraphrasing identity is how faces drift. The expression grid
    locks six expressions before production; the voice line is
    sized by words-per-minute so dialogue fits its seconds.
    """
    if not identity_text.strip():
        raise ValueError("identity_text must not be empty")
    words = len(voice_line.split())
    return {
        "name": name,
        "identity_text": identity_text,
        "reuse_rule": ("paste identity_text word-for-word; never "
                       "paraphrase it between shots"),
        "turnaround": ("front / three-quarter / profile / back "
                       "sheet from the same lock portrait"),
        "expression_grid": list(_PASSPORT_EXPRESSIONS),
        "voice": {"line": voice_line, "wpm": wpm,
                  "seconds": round(words / wpm * 60, 1)
                  if words else 0.0},
        "lock_checklist": ("face, outfit and location unchanged "
                           "across shots; voice pace within "
                           "10% of the passport line"),
    }
