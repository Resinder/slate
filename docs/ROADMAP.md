# Slate Studio — Roadmap

Authoritative, prioritized plan. Mirrored by the pinned GitHub issue #18.
Feature design docs live beside this file in `docs/`.

## Shipped
- LLM scene planner, swappable backend — Ollama / Magnitude / Claude (#8)
- Narration-driven pacing + audio mastering & ducking (#9)
- Style / character coherence anchor (#10)
- VLM QC verification report — gemma4:12b (#11)
- Plan-first Film UI: editable scene cards + QC display (#12)
- Live per-scene progress + output gallery (#15)
- English UI + selectable narration language (#16)
- Ad / commercial mode (#17) — see [ad-mode.md](ad-mode.md)
- Modularity: `config`/`pipeline`/`server` split + `backend/`+`frontend/` layout (#20, #21) — see [architecture.md](architecture.md)
- Self-correcting QC: auto + manual per-scene regenerate (#13)
- Auto/Analog image-model selection — AI picks by style (#24)
- Resumable films: per-scene checkpoint + resume + retry + interleaved narration (#5)
- `start-slate.bat` supervisor (self-heal, survives reaper) (#26)
- Slate icon + branded desktop shortcut (#27)

## Prioritized backlog

**P1 — trust & control (next)**
- #28 Backend-down detection + graceful UI state (stop the "is it broken?" confusion)
- #14 UI/UX polish: toasts, empty/error states, a11y, mobile, persist last plan
- #34 Configurable QC threshold + retry count (the 60-score scenes weren't auto-fixed)
- #29 Regenerate/edit after a server restart (rebuild STATE from manifest)

**P2 — editing & creative power (PotionUI-inspired)**
- #30 Timeline / NLE editor (reorder, trim, scrub, per-scene duration)
- #32 Preset & style library (save/reuse styles, cameras, music moods)
- #33 Per-scene preview before a full film
- #39 Drag-to-reorder scenes in the plan editor
- #31 Reference image / character consistency per scene

**P2 — output quality & reach**
- #35 Burned-in subtitles from narration
- #36 Ad kit: platform export presets + end card / logo overlay
- #37 Voice picker / cloning UI (VoiceStudio ref_audio)

**P3 — distribution & performance**
- #1 Portable configuration (no hardcoded paths) + `requirements.txt`
- #2 One-command installer (engines + models bootstrap)
- #38 Reduce peak memory: unload models between phases (fewer OOM/reaps)
- #7 Finish rebrand (launcher filename/title, docstring) + remove dead `/editor/*`

## Notes
- The recurring "it broke" was always the dev-time memory reaper killing services,
  not the pipeline. Permanent fix: run `start-slate.bat` (supervisor) outside the
  agent, or register the logon task (see README). Two full films are in `outputs/`.
