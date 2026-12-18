# Slate Studio — Architecture & modularity

## Current modules
- **server.py** — FastAPI app, HTTP endpoints, job state, and (today) all the
  media orchestration helpers. Growing; see refactor below.
- **planner.py** — the planning brain: `plan_film` / `plan_ad` → `{style, scenes}`
  via an OpenAI-compatible LLM (Ollama default; swappable via `SLATE_LLM_*`).
- **qc.py** — VLM verification: `verify_scene(frame, intent)` → `{match, issues}`
  (Ollama vision, `SLATE_VLM_*`).
- **index.html** — single-page UI (vanilla JS).

## Planned modularity refactor (hygiene, no behavior change)
Extract the engine/orchestration layer from `server.py` into **`pipeline.py`**:
- SwarmUI / ComfyBackendDirect helpers (`swarm_gen`, `comfy_run`, first-frame, `comfy_i2v`)
- media generators (`g_music`, `g_sfx`, `g_voice`)
- ffmpeg helpers (`ff_dur`, `combine`, `master_mix`, `build_voice_track`, `concat_clips`, `upscale_video`, `frame_at`)
- chunking & rendering (`chunk_frames`, `render_chain`, `render_scene_clips`)

`server.py` then keeps only: the FastAPI endpoints, job dict/threads, and request
plumbing — calling into `pipeline` + `planner` + `qc`. Config constants (paths,
URLs, model names) move to a small `config.py` on the way to #1 (portable config).

Principle going forward: **planning, verification, media engine, and transport are
separate modules**; new capabilities (e.g. ad mode) extend the right module, not
`server.py`.
