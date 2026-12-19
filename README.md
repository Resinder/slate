# Slate Studio

**Turn a prompt or a synopsis into a finished, narrated film — locally, on a single GPU.**

Slate Studio is a thin orchestration layer that stitches together best-in-class local
models into one simple studio: text/image → video → sound effects → music →
narration → a single mixed clip. It is built to run on consumer hardware
(validated on a 16 GB RTX 5070 Ti) by generating long videos as **short chained
clips** (each clip's last frame seeds the next) instead of one oversized render.

> Status: **early / working prototype.** The core video pipeline (arbitrary
> duration → chunked chained clips → concat → audio) works end to end. Paths are
> currently machine-specific; portable config and a one-click installer are on
> the roadmap (see Issues).

## What it does today

- **Video** — any requested duration, split into safe chunks and chained for continuity, interpolated to 32 fps.
- **Image** — single still, choice of model.
- **Music** — text-to-music (ACE-Step), standalone or layered under a video.
- **Film** — multi-scene synopsis → chained scenes → one continuous film.
- **Sound effects** — video-conditioned SFX (MMAudio).
- **Narration** — text-to-speech with voice cloning (VoiceStudio / OmniVoice).
- Final mux of video + SFX + music + narration via ffmpeg.

## Architecture

```
Browser UI (index.html)
        │
   server.py  (FastAPI, :7860)  ── orchestrates everything
        ├── SwarmUI (:7801) ─────────── image / first frames / model mgmt
        │     └── managed ComfyUI ───── Wan 2.2 i2v, RIFE, ACE-Step, MMAudio
        │          (ComfyBackendDirect)
        └── VoiceStudio (:3900) ─────── narration (OmniVoice TTS)
```

The heavy lifting is done by external, independently-installed engines; Slate is
the glue and the UX. See `server.py` for the ComfyUI graphs and the chunk/chain
logic (`chunk_frames`, `render_chain`).

## Requirements (current)

- NVIDIA GPU, ~16 GB VRAM
- [SwarmUI](https://github.com/mcmonkeyprojects/SwarmUI) (manages a ComfyUI backend)
- [ComfyUI](https://github.com/comfyanonymous/ComfyUI) with Wan 2.2 i2v, RIFE, ACE-Step and MMAudio
- [VoiceStudio](https://github.com/debpalash/VoiceStudio) for narration
- ffmpeg (bundled via `imageio-ffmpeg`)
- Python 3 (the FastAPI server)

Model set and exact node install are documented per-engine; a bootstrap installer
that pulls the right models and nodes is planned.

## Project layout

```
backend/    Python: server.py (API), pipeline.py (media engine), planner.py,
            reviewer.py (QC), config.py, tests
frontend/   index.html (single-page UI)
docs/       design docs & roadmap
```

## Running

```
python backend/server.py    # serves the UI on http://127.0.0.1:7860
```

On Windows, `AI-Studio.bat` starts SwarmUI, VoiceStudio and the UI together.

### Keep it running (recommended)

`start-slate.bat` is a **supervisor**: it starts all three services detached and
restarts any that die (crash / OOM) within ~25s. Run it **outside** any tool that
might reap background processes:

```
double-click  D:\AI-Studio\ai-studio-ui\start-slate.bat
```

To launch it automatically at every login (fully permanent), register a logon task
once (run in your own terminal):

```
schtasks /Create /SC ONLOGON /TN "SlateStudio" /TR "D:\AI-Studio\ai-studio-ui\start-slate.bat" /RL LIMITED /F
schtasks /Run /TN "SlateStudio"
```

Then the studio is always up at http://127.0.0.1:7860, independent of any editor
or agent session. Remove it with `schtasks /Delete /TN "SlateStudio" /F`.

## Roadmap

- Portable configuration (no hardcoded paths)
- One-command install that pulls engines + models
- LLM scene planner (synopsis → structured scene plan: visuals, camera, duration, narration, music mood)
- Narration-driven pacing + a film-wide audio mastering pass (loudness normalize + music ducking)
- Per-scene retry / resume so one failed scene never loses a whole film
- Per-scene preview & regenerate

## License

MIT — see [LICENSE](LICENSE).
