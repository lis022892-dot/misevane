# Roadmap

PromptForge is developed in small, shipped versions — each one tested,
pushed and released before the next starts. Shipped history lives in
[CHANGELOG.md](../CHANGELOG.md) (current version: **2.8.0**); this file
only looks forward.

## Candidates (not scheduled)

Carried from competitive studies and production use, in rough priority
order:

- **Per-shot split plan** — when a dialect warns a shot exceeds the
  model's per-generation length, emit a concrete split plan instead of
  only the warning.
- **Named shot-recipe cards** for `cinematic --shot` (named camera moves
  as data cards, complementing today's shot-number selection).
- **`docs` as `llms.txt`** — a machine-readable doc index for agents.
- **Version/checked metadata headers** on dialect and genre data files,
  so stale limits are visible at a glance.
- **Shared `data/guardrails.md`** — one source for guardrail text the
  generators and lint both read.
- **Two defect-style camera cards** (consumer DV, phone UGC).
- **Cross-model prompt translation** — rewrite a prompt from one model's
  dialect to another's (needs a comparison set first).
- **Real provider output gallery** — needs maintainer keys and spend
  approval.
- **Template variable tables** — `{{variable}}` hook/character/cliffhanger
  slots on top of the genre packs, so packs read as fill-in templates.
- **failure→fix case gallery** — bad prompt → which lint items failed →
  fixed version → score change, doubling as eval material.

## Long term (exploratory)

- **Web UI** — a zero-dependency local web front-end over the same core.
  Design constraint: still no build step, still standard library only.
  (The hosted [PromptForge Studio](https://lis022892-dot.github.io/promptforge-studio/)
  covers the prompt-polishing half today.)
- **Video-generation API integration (evaluation only)** — assess whether
  storyboards should hand off directly to a video API or stay a planning
  tool. *Needs maintainer decision plus API keys and spend approval.*

## How to influence this list

Open an issue with the recipe you wish existed, or send a PR that moves an
item from this list into a shipped version — see
[CONTRIBUTING.md](../CONTRIBUTING.md).
