# Slate Studio — Architecture & modularity

## Layout
```
backend/    config.py, pipeline.py, planner.py, reviewer.py, server.py, test_*.py
frontend/   index.html
docs/       roadmap & design docs
```

## Modules (after the modularity refactor)
- **config.py** — service URLs, paths, `FFMPEG`/`OUTDIR`, and lookup tables
  (`FORMATS`, `MOTIONS`, `MOTION_EN`, `LANG_NAMES`, `NEG_WAN`, `MAX_CLIP_FRAMES`).
  First stop toward #1 (portable config).
- **pipeline.py** — the media engine: SwarmUI/ComfyBackendDirect calls
  (`swarm_gen`, `comfy_run`, `comfy_i2v`, first-frame), generators
  (`g_music`/`g_sfx`/`g_voice`), ffmpeg helpers (`ff_dur`, `combine`, `master_mix`,
  `build_voice_track`, `concat_clips`, `upscale_video`, `frame_at`), and the
  chunked frame-chained render (`chunk_frames`, `render_chain`, `render_scene_clips`).
- **planner.py** — planning brain: `plan_film` / `plan_ad` → `{style, scenes}` via
  an OpenAI-compatible LLM (Ollama default; swappable via `SLATE_LLM_*`).
- **reviewer.py** — VLM verification: `verify_scene(frame, intent)` → `{match, issues}`
  (Ollama vision, `SLATE_VLM_*`).
- **server.py** — HTTP layer only: FastAPI app, job dict/threads, endpoints;
  calls into `pipeline` + `planner` + `qc`. The dead `/editor/*` endpoints were
  removed here.
- **index.html** — single-page UI (vanilla JS).

**Principle:** planning, verification, media engine, config and transport are
separate modules; new capabilities (e.g. ad mode) extend the right module, not
`server.py`.

## Next
- Move the remaining literal model/node names out of `pipeline.py` graphs into
  `config.py` (finishes #1 portable config).
