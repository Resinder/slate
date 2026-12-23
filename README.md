# Slate Studio

**Turn a prompt or a synopsis into a finished, narrated film — locally, on a single GPU.**

Slate Studio is a thin orchestration layer that stitches together best-in-class local
models into one simple studio: text/image → video → sound effects → music →
narration → a single mixed clip. It is built to run on consumer hardware
(validated on a 16 GB RTX 5070 Ti) by generating long videos as **short chained
clips** (each clip's last frame seeds the next) instead of one oversized render.

> Status: **early, but it works from end to end.** An installer that also brings the engines is on the roadmap.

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
        ├── ComfyUI (:17860) ────────── Z-Image, FLUX.2 klein, Wan 2.2, LTX-2, ACE-Step, MMAudio
        ├── VoiceStudio (:3900) ─────── speech (OmniVoice)
        └── Ollama (:11434) ─────────── storyboards and picture checks
```

Slate starts ComfyUI and VoiceStudio itself, watches them and starts them again after a crash. Its ComfyUI has its own
port and folders, so one that you use yourself is not disturbed. See [docs/architecture.md](docs/architecture.md) for the
whole picture.

## What you need

- A graphics card from NVIDIA. Slate is tested with 16 GB; the Models page says what fits yours.
- [ComfyUI](https://github.com/comfyanonymous/ComfyUI). The portable version for Windows is the easiest: unpack it next to
  the folder of Slate. The models are downloaded on Slate's Models page.
- [Ollama](https://ollama.com/download) with a model that sees pictures: `ollama pull gemma4:12b`.
- [VoiceStudio](https://github.com/debpalash/VoiceStudio), for speech.
- For sound effects: [ComfyUI-MMAudio](https://github.com/kijai/ComfyUI-MMAudio) in ComfyUI's `custom_nodes` folder.
- Python 3.11 or newer, unless you have the portable ComfyUI: it brings one.

Slate looks for ComfyUI and VoiceStudio in the usual places. When they are somewhere else, write the folders in
`data/settings.json`. `models` is only needed when the models are not in ComfyUI's own folder:

```json
{"comfyui": "D:/ComfyUI", "voicestudio": "D:/VoiceStudio", "models": "E:/models"}
```

## Project layout

```
backend/    Python: server.py (API), film.py (film projects), pipeline.py (media
            engine), draw.py (pictures), engines.py (starts ComfyUI and VoiceStudio), planner.py, reviewer.py (QC), models.py (Models page), library.py, titles.py
            (captions, title, logo, end card), config.py, tests
frontend/   index.html, app.js, panels.js, craft.js, quick.js, library.js, models.js, icons.js, app.css, examples/ (no build step)
docs/       design docs & roadmap
```

## Running

On Windows, double-click `start-slate.bat`. It installs the Python packages when they are missing, starts Slate and its
engines, and opens http://127.0.0.1:7860. Close its window to end Slate. `tools/make_shortcut.ps1` puts a shortcut on the
desktop.

Elsewhere:

```
pip install -r requirements.txt
python backend/server.py --open
```

The lights at the top right show the engines. Click them to stop the engines when you need the memory for something else.

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md), and [docs/needs-analysis.md](docs/needs-analysis.md) for the reasons behind it.

## License

Slate's code is MIT, see [LICENSE](LICENSE). The font Instrument Sans is under the SIL Open Font License
([OFL.txt](frontend/fonts/OFL.txt)). The models have their own licences. **OmniVoice (narration) and MMAudio
(sound effects) are non-commercial**: leave both off in a film for commercial use. Details are in the
[needs analysis](docs/needs-analysis.md).
