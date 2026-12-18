# Slate Studio — Roadmap

Authoritative, prioritized plan. Mirrored by the pinned GitHub issue #18.
Design docs for individual features live beside this file in `docs/`.

## Shipped (merged PRs #8–#16)
- LLM scene planner, swappable backend — Ollama / Magnitude / Claude (#8)
- Narration-driven pacing + audio mastering & ducking (#9)
- Style / character coherence anchor (#10)
- VLM QC verification report — gemma4:12b (#11)
- Plan-first Film UI: editable scene cards + QC display (#12)
- Live per-scene progress + output gallery (#15)
- English UI + selectable narration language (#16)

## In progress
- **Ad / commercial mode** (#17) — see [ad-mode.md](ad-mode.md)
- **Modularity refactor** — extract the engine/pipeline layer out of `server.py`; see [architecture.md](architecture.md)

## Prioritized backlog
**P1 — product core & UX**
- #13 Self-correcting QC: per-scene regenerate (auto below threshold + manual)
- #14 UI/UX polish: feedback/toasts, empty+error states, a11y, mobile, persist last plan

**P2 — product reach**
- #17 Ad / commercial mode
- #7 Finish rebrand (launcher filename/title, docstring) + remove dead `/editor/*`

**P3 — distribution ("simple install on any machine")**
- #1 Portable configuration (no hardcoded paths) + `requirements.txt`
- #2 One-command installer (engines + models bootstrap)

**Underpinning**
- #5 Per-scene retry / resume (state layer #13 builds on)
