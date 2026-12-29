<p align="center"><img src="docs/assets/logo.svg" width="160" alt="Misevane logo"></p>

# Misevane 🔨

*Formerly PromptForge AI — renamed 2026-12-25. `pip install misevane`; the `promptforge` command still works.*

<!-- mcp-name: io.github.lis022892-dot/misevane -->

**One line in. A shootable, machine-checked production package out.**

Local-first AI video toolkit: storyboard generator, character consistency
sheets, realism and portrait locks, an Agent Skill safety checker, and an
MCP server with 40 tools. Works fully offline with no API key (the three `atlas_*` tools additionally fetch the public MiseAtlas gallery index when called); add any
provider's key (Grok, OpenAI, Claude, Gemini, DeepSeek, OpenRouter, or your
own OpenAI-compatible endpoint) and the same storyboards get enhanced by
that model. Pure Python standard library, zero dependencies either way.

把一句话想法，变成能直接喂给 AI 视频工具的分镜包；把角色定妆锁死不串样；
顺手还能给 Agent Skill 做带评分的安全体检。

**English** | [中文版](README.zh.md)

![CI](https://github.com/lis022892-dot/misevane/actions/workflows/ci.yml/badge.svg)
[![PyPI](https://img.shields.io/pypi/v/misevane)](https://pypi.org/project/misevane/)
[![Python](https://img.shields.io/pypi/pyversions/misevane)](https://pypi.org/project/misevane/)
[![lis022892-dot/misevane MCP server](https://glama.ai/mcp/servers/lis022892-dot/misevane/badges/score.svg)](https://glama.ai/mcp/servers/lis022892-dot/misevane)
[![M8ven Verified](https://m8ven.ai/badge/mcp/lis022892-dot-misevane-cgde4q?v=558106ff8baee0933ab019c5055f6489&variant=verified)](https://m8ven.ai/mcp/lis022892-dot-misevane)
[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/lis022892-dot/misevane)

> **Part of the Forge series** — after storyboarding, slice the long video
> with [ClipForge](https://github.com/lis022892-dot/clipforge).

<p align="center"><img src="docs/assets/demo.svg" width="880" alt="Terminal demo: promptforge auto turns one line into a production package, every shot lint-checked 18/18"></p>

*Real output from v2.8.0, fully offline. Also watch the
[52-second demo video](docs/demo/promptforge-demo.mp4), or
[try PromptForge Studio in your browser](https://lis022892-dot.github.io/promptforge-studio/)
— no install, no key, runs 100% locally.*

## Quick start

```bash
pip install misevane

promptforge auto "a girl cycles along the sea in Japan at dusk"
```

That one command writes a complete production package to
`./promptforge-package/`:

```text
promptforge-package/
├── storyboard.md / storyboard.json   # beats, camera, timing, voiceover
├── shots/shot-01.txt … shot-03.txt   # per-shot prompts, lint-checked 18/18
├── shotcards.md                      # compositor cards: lights before defects
├── audio-plan.md                     # dialogue / music / sound-bridge plan
├── edit-decisions.json               # cut points, seam tiers, −14 LUFS target
├── qc-checklist.md                   # frame-QC verdict sheet (SNAP-00…SNAP-NN)
├── preview.html / share-card.html    # self-contained preview + 1200×630 card
└── MANIFEST.md                       # every score and every known limit
```

Deterministic and fully offline: the same line always produces
byte-identical files. Real example packages live in
[`examples/auto-example/`](examples/auto-example/).

More entry points:

```bash
promptforge storyboard "一只小羊在海边看日落的治愈日常" --seconds 25 --shots 5
promptforge character "Mooncurl" "cream-yellow lamb, two moon curls" "mint pajamas"
promptforge check-skill ~/.claude/skills/some-skill-you-downloaded   # before you install it
promptforge fix-prompt "epic cinematic 4K video of a cat chef"      # 2/18 → 18/18
promptforge eval                                                     # 136-case regression suite
```

## What it does

| Layer | What you get |
|---|---|
| 🎬 **Storyboard** | One line → shot list with visual/negative prompts, camera moves, timestamps, music direction, English voiceover. 32 bilingual genres, platform presets (Douyin/TikTok/YouTube/Bilibili/square), 10 story beats, exports to Markdown / JSON / SRT / CSV. |
| 🔒 **Continuity locks** | Assets numbered once (`@C01` character, `S01` scene, `P01` prop); every shot carries a 50% **action cut point** and a **start/end state chain**, and shot boundaries are named snapshots (`SNAP-NN`) — continuity as a checkable contract, not a vibe. Continuations inherit locks verbatim. |
| 🧍 **Character & portrait** | Three-part identity lock (token + inherit list + do-not-inherit list) plus an **action signature** — the character's unique way of moving. Portrait layer (v2.7) adds anti-face-swap tools: reference-conflict lint, irregular blink schedules, gaze→head→hair lag chain, dynamic negatives. |
| 🪞 **Realism** | Eight real-world process packs (makeup, cooking, drinks, crafts…) stage how the activity actually goes; a fake-tell screen scores prompts 0–100 and a repair loop rewrites misses. Fake = too perfect, not too flawed. |
| 🎥 **Cinematic prompts** | Five-stage model-ready prompts (Seedance / Kling / Veo / Sora / Runway) with real camera/lens anchoring and per-second beats; `lint-prompt` scores any prompt against the 18-item checklist. Dialect validation checks documented per-model limits and warns precisely — never silently rewrites. |
| ⏱️ **Motion & anim** | Quantified timing: four motion personalities, easing/spring tables, Disney-quantified lint (v2.1); code-animation layer (v2.8) with Manim-style rate functions, counter tweens that land exactly, choreography combinators, and Remotion / Manim / GIF export. |
| 🛡️ **Skill safety checker** | Scans `SKILL.md` packs for hard-coded keys, destructive commands, pipe-to-shell installs, prompt-injection phrases, hidden unicode, unpinned downloads. 0–100 score, A–F grade, SARIF output. **Read-only: it never executes the skill.** Passes its own checker at 100/100. |
| 🔌 **MCP server** | **40 tools** over stdio JSON-RPC for Claude Code, Cursor, VS Code and any MCP client — including the MiseAtlas bridge (`atlas_search` / `atlas_random_recipe` / `atlas_build_prompt`) over the live pose/costume/portrait/accessory reference gallery; install snippets below, full table in [docs/MCP.md](docs/MCP.md). |
| 🤖 **Optional LLM enhancement** | `--provider grok\|openai\|claude\|gemini\|deepseek\|openrouter\|custom\|auto`. Keys are env-only, never printed; no key or any API error → local offline result plus a clear notice. |
| ✅ **Production guardrails** | Budget guard with retry buffer and approval threshold, asset license ledger, segment checkpoints with SHA-256 resume, compilation dry-run gate, frame-QC verdicts, word-timed subtitles from WhisperX JSON. |

Full command reference: [docs/USAGE.md](docs/USAGE.md) ·
recipes: [docs/COOKBOOK.md](docs/COOKBOOK.md) ·
version history: [CHANGELOG.md](CHANGELOG.md).

## Made with PromptForge

Real films produced from PromptForge prompts — one sentence in, storyboard
+ shot prompts out, generated, edited and QC-checked with the Forge
pipeline. Gallery with playable clips:
**[PromptForge Studio showcase](https://lis022892-dot.github.io/promptforge-studio/#showcase)**.

| Film | One-line idea | Measured proof |
|---|---|---|
| Golden-hour seaside (20s) | A boy rides a bicycle carrying a girl along the sea at golden hour; at a café table their hands almost touch | Two segments joined at a 50% action cut point, seam deviation **0 frames**, −14.24 LUFS / TP −1.48 |
| Tibetan girl documentary (15s, vertical) | Observational documentary: a Tibetan field recordist, @C01 identity lock | Identity held across head turns, looking down and a hand passing the face; seam deviation **0 frames**, −13.92 LUFS |
| Seaside bike, anime (17.9s) | Anime boy rides a bicycle carrying a girl along the sea in Japan, summer | Correct bicycle mechanics frame-checked, beauty close-up finale, 1920×1080 |

## MCP install

No install needed with `uvx` — the server is
[`misevane`](https://pypi.org/project/misevane/) on PyPI,
started with the `mcp` argument:

**Claude Code**

```bash
claude mcp add promptforge -- uvx misevane mcp
```

**Cursor** (`.cursor/mcp.json`) / **Claude Desktop** (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "promptforge": { "command": "uvx", "args": ["misevane", "mcp"] }
  }
}
```

**VS Code** (`.vscode/mcp.json` — note the top-level key is `servers`)

```json
{
  "servers": {
    "promptforge": { "command": "uvx", "args": ["misevane", "mcp"], "type": "stdio" }
  }
}
```

Already `pip install`ed? Replace `uvx misevane` with `misevane` (or `promptforge`).
Provider keys are read from the server process's environment — add an
`env` block (e.g. `"env": { "XAI_API_KEY": "…" }`) and never commit a real
key. All 40 tools, Inspector debugging and registry metadata:
[docs/MCP.md](docs/MCP.md).

## Use it as an Agent Skill

```bash
/plugin marketplace add lis022892-dot/misevane   # in Claude Code
/plugin install misevane@misevane
```

…or copy `skills/promptforge/` into your host's skills directory. The skill
teaches the agent every command above (and the key-safety rules: keys only
from the environment, never through chat).

## Safety & legality

Defensive and creative tooling only: it generates prompts and *detects*
risky patterns. No scraping, no account automation, no engagement
manipulation, no voice/face cloning, no bypass of any platform rule. See
[SECURITY.md](SECURITY.md). All sample content is original.

## Roadmap

Shipped history lives in [CHANGELOG.md](CHANGELOG.md); the forward backlog
is in [docs/ROADMAP.md](docs/ROADMAP.md). Current version: **2.10.0**.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Run the tests before you push
(929 tests + 136 eval cases at v2.8.0):

```bash
python -m pytest tests/ -q
promptforge eval
```

## License

MIT © 2026 PromptForge Contributors
