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

- **Video** — any requested duration, split into safe chunks and chained for continuity, at 24, 25, 30 or 60 fps.
- **Image** — single still, choice of model, with your own people and products in it.
- **Direction** — look, shot, angle, lens, light, camera move and transition, each chosen from an example. A cast of
  people, places and things keeps its look in every scene.
- **Speech** — describe a voice, listen, keep it. Characters speak with their own voice, and their lips follow the words.
- **Music** — genre, tempo, key, time and lyrics (ACE-Step 1.5), standalone or as the score of a film.
- **Film and ad** — a synopsis or brief becomes a storyboard you can edit, then one narrated film with music. Every
  scene is checked against its description, and weak ones are redone. Regenerate one scene, keep every take, undo,
  and continue after a restart.
- **Text** — captions in several styles and languages (also as an SRT file), an opening title, your logo and an end card.
- **Models** — find picture models and style add-ons from Civitai and Hugging Face, see what each one is for and whether it
  fits your graphics card, and download them in the app.
- **Your own files** — upload pictures, videos, music, a recorded narration or a voice sample. Pictures are animated,
  videos become scenes, music can be reworked by AI, and the narrator can speak with the sampled voice.
- **Sound effects** — video-conditioned SFX (MMAudio).
- **Narration** — text-to-speech with voice cloning (VoiceStudio / OmniVoice).
- Final mux of video + SFX + music + narration via ffmpeg.

## Architecture

```
Browser UI (frontend/)
        │
   server.py  (FastAPI, :7860)  ── orchestrates everything
        ├── SwarmUI (:7801) ─────────── image / first frames / model mgmt
        │     └── managed ComfyUI ───── Wan 2.2 i2v, RIFE, LTX-2, ACE-Step, MMAudio
        │          (ComfyBackendDirect)
        └── VoiceStudio (:3900) ─────── narration (OmniVoice TTS)
```

The heavy lifting is done by external, independently-installed engines; Slate is
the glue and the UX. See `pipeline.py` for the ComfyUI graphs and the chunk/chain
logic (`chunk_frames`, `render_one_scene`), and [docs/architecture.md](docs/architecture.md)
for the whole picture.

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
backend/    Python: server.py (API), film.py (film projects), pipeline.py (media
            engine), planner.py, reviewer.py (QC), models.py (Models page), library.py, titles.py
            (captions, title, logo, end card), config.py, tests
frontend/   index.html, app.js, panels.js, craft.js, quick.js, library.js, models.js, icons.js, app.css, examples/ (no build step)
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

See [docs/ROADMAP.md](docs/ROADMAP.md), and [docs/needs-analysis.md](docs/needs-analysis.md) for the reasons behind it.

## License

Slate's code is MIT, see [LICENSE](LICENSE). The font Instrument Sans is under the SIL Open Font License
([OFL.txt](frontend/fonts/OFL.txt)). The models have their own licences. **OmniVoice (narration) and MMAudio
(sound effects) are non-commercial**: leave both off in a film for commercial use. Details are in the
[needs analysis](docs/needs-analysis.md).
