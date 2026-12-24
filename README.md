# Slate Studio

**Turn a prompt or a synopsis into a finished, narrated film — locally, on a single GPU.**

Slate Studio is a thin orchestration layer that stitches together best-in-class local
models into one simple studio: text/image → video → sound effects → music →
narration → a single mixed clip. It is built to run on consumer hardware
(validated on a 16 GB RTX 5070 Ti) by generating long videos as **short chained
clips** (each clip's last frame seeds the next) instead of one oversized render.

> Status: **early, but it works from end to end.** A setup page brings the engines and models.

## What it does today

- **Films and ads** — from an idea, from your own pictures and videos, from a product's web page (or one ad for each of several products), or from a finished script (a screenplay,
  a table with picture and sound, a Word file) whose words stay exactly as they are.
- **Video** — any requested duration, split into safe chunks and chained for continuity, at 24, 25, 30 or 60 fps.
- **Image** — single still, choice of model, with your own people and products in it. Any picture loses its background with
  one click, fine hair included, and new ones can be drawn without one: a PNG for stickers, shop pages and layouts.
- **Direction** — look, shot, angle, lens, light, camera move and transition, each chosen from an example. A cast of
  people, places and things keeps its look in every scene, and Slate Studio compares the finished scenes and shows where one differs.
- **Position and pose** — put up to four people and things on a stage: where they stand, how they sit, kneel, run or point, and where they
  look, at the beginning and the end of a scene. The camera of the scene looks at the same stage, so angle and pose always agree.
  Drag an arm or a leg where you want it, take the pose from a photo, or the whole movement from a video of yourself.
- **Speech** — describe a voice, listen, keep it. Characters speak with their own voice, and their lips follow the words.
- **Logos** — a mark from your words, your sketch or a logo you have, and a name in 14 letterings. Both are real shapes: change
  words, layout and colours and see it at once, then take SVG and PNG for light and dark grounds. A film takes it as its logo.
- **Posters and social pictures** — say what it is for: words, picture and layout come as one design in six sizes, from a square post
  to A4 for print. Change words, colours, lettering and the place of the picture and see every size at once; take PNG and PDF.
  A post to swipe through has up to ten pictures, with one thought on each.
- **3D** — an object from words or a photo, to turn around in the browser and to download as GLB for Blender, game engines and web pages. The side in the
  photo keeps its print. Any view goes on into a picture, a video or a poster, and one click makes a turntable video (TRELLIS.2).
- **Music** — genre, tempo, key, time and lyrics (ACE-Step 1.5), standalone or as the score of a film.
- **Film and ad** — a synopsis or brief becomes a storyboard you can edit, then one narrated film with music. Tell the
  writer what should be different ("make it night", "funnier") and it changes one scene, adds one, or changes the script. Every
  scene is checked against its description, and weak ones are redone. Regenerate one scene, trim it, keep every take, undo,
  and continue after a restart. Save a film's settings as a preset and start the next one from it. Or start from up to 8 of
  your own pictures and videos: Slate Studio looks at them and writes one scene for each, with or without a synopsis.
- **Edit** — your own videos, photos and music on a timeline, as in the editing programs you know: drop files, drag clips, slide one over the next to blend them, pull their edges, split,
  copy, undo, and play it at once. No model is needed. A photo stands still or the camera glides over it, and an AI scene can stand beside your clips.
  Lay sounds under them at any second, write words on a clip, make it faster or slower, and set how loud it is.
  Films and ads have the same timeline.
- **Text** — captions in several styles and languages (also as an SRT file), an opening title, your logo and an end card.
- **Change a video** — say what should be different ("make it winter", "in watercolour"), or put one of your people or products in
  it. The movement and the camera stay (Bernini-R). For a scene's take and for any video you upload.
- **1080p and 4K** — enlarge the film, and have skin, hair and cloth drawn again in finer detail (SeedVR2).
- **Export** — the film in the shape of TikTok, Reels, Shorts, Instagram, a square or YouTube, several at once, with faces kept in view; or a
  zip for DaVinci Resolve and Premiere Pro with the clips, the sound tracks, the subtitles and a timeline. Subtitles come as files in as many languages as you choose, and a copy of a film can speak another language. The writer adds title, text
  and tags for the post, and any moment of the film becomes its cover picture. A scene of it becomes the poster. A long film gives 6, 15, 30 and 60 second versions of itself.
  Everything together goes to a client as one zip.
- **Review** — send the film as one page that opens in a browser, without an account or an upload. Your client writes notes at the
  right second and approves it or asks for changes; the answer comes back as text, and every note lands on its scene.
- **Models** — get what suits your graphics card with one button. Find picture models and style add-ons from Civitai and Hugging Face, see what each one is for and whether it
  fits your graphics card, and download them in the app. Slate Studio suggests what is popular and fits, marks what you already have, and says when a newer version of a model is out.
- **Help on every page** — a short guide shows what is where the first time you open a page, and the "?" brings it back. Ask a question
  there in your language: the local writer answers from Slate Studio's own help and links to the page.
- **Your own files** — upload pictures, videos, music, a recorded narration or a voice sample. Pictures are animated,
  videos become scenes, music can be reworked by AI, and the narrator can speak with the sampled voice.
- **Sound effects** — made from words: what is heard in each scene, written by the writer or by you, and tried before you render (Stable Audio 3).
- **Voices** — describe a voice in your own words or copy one from a recording, and give every character their own. Voices follow
  the story: who is ill, eats, runs or cries sounds like it, and the narrator stays steady. Every line can be set by hand (VoxCPM2, ZONOS3-Mini).
  With Drama 3 they really sob, gasp, cough, shout and laugh. Built with Fish Audio.
- **Dubbing** — a video, a podcast or a radio spot in another language. Slate Studio writes down who says what, translates it, and says it in the voices of the same
  people; the music and sounds behind the voices stay. Every line can be corrected and said again. Only with voices you may use.
- **Brands** — a logo, colours, lettering, a line, a voice and a kind of music in one place; films, ads and posters wear them. The colours come from your logo, and the name and logo from your website if you like. An SVG works wherever a picture does.
- **Your own ComfyUI workflows** — export one from ComfyUI and Slate Studio makes a simple form of it. What it makes goes on into films, posters and the other rooms.
- **API** — n8n, Make, scripts and other apps can order all of this, up to a whole film in one call: [docs/api.md](docs/api.md).
- **AI assistants** — Claude, Cursor and others that speak MCP can use Slate Studio while you talk with them.
- Final mux of video + SFX + music + narration via ffmpeg.

## Architecture

```
Browser UI (frontend/)
        │
   server.py  (FastAPI, :7860)  ── orchestrates everything
        ├── ComfyUI (:17860) ────────── Z-Image, FLUX.2 klein, Wan 2.2, LTX-2, ACE-Step, Stable Audio 3
        ├── llama.cpp (:17861-17863) ── speech (VoxCPM2, ZONOS3-Mini tells, Drama 3 acts), only while somebody speaks
        ├── whisper.cpp, sherpa-onnx ── what is said in a video and by whom, only while a video is dubbed
        └── Ollama (:11434) ─────────── storyboards and picture checks
```

Slate Studio starts ComfyUI and the speech engine itself, watches them and starts them again after a crash. Its ComfyUI has its own
port and folders, so one that you use yourself is not disturbed. See [docs/architecture.md](docs/architecture.md) for the
whole picture.

## What you need

- A graphics card from NVIDIA. Slate Studio is tested with 16 GB; the Models page says what fits yours.
- About 80 GB of disk space for the models that every film needs, about 215 GB for all of them.
- Windows 10 or 11 for the easy way below. Elsewhere you install ComfyUI and Python 3.11 or newer yourself.

At the first start Slate Studio opens its **setup page**. It shows what is missing and gets it with one button:

| | What for | Who installs it |
|---|---|---|
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) and the models | pictures, video, music, effects | Slate Studio |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) and its models | speech | Slate Studio |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) and their models | dubbing, only if you want it | Slate Studio, on the Models page |
| [Ollama](https://ollama.com/download) | storyboards and picture checks | you; Slate Studio gets its model |

Programs that are there already are found and used. If Slate Studio does not find one, or the models should go to another disk,
enter the folder at the bottom of the setup page.

## Project layout

```
backend/    Python: server.py and web/ (API), film.py (film projects), stage.py (positions and poses), logo.py (logos), poster.py (posters), brands.py (brands), solid.py (3D models), pipeline.py (media
            engine), draw.py (pictures), engines.py (starts ComfyUI and the speech engine), planner.py, writer.py (changes a storyboard), dub.py and split.py (dubbing), flow.py (your ComfyUI workflows), reviewer.py (QC), models.py and finds.py (Models page), setup.py (setup page), place.py (the folder of the films), help.py (help), api.py (public API), mcp.py (the same for AI assistants), library.py, webpage.py (a product or a brand from its web page), screenplay.py (a finished script), presets.py, titles.py
            (captions, title, logo, end card), grade.py (matching colours), export.py (platforms, video editors), config.py, tests
frontend/   index.html, app.js, home.js, works.js, kept.js, rough.js, timeline.js, tones.js, trim.js, panels.js, craft.js, vector.js, quick.js, logo.js, poster.js, brands.js, solid.js, dub.js, library.js, writer.js, presets.js, pictures.js, cast.js, script.js, export.js, review.js, post.js, parcel.js, print.js, stage.js, models.js, finds.js, accounts.js, setup.js, place.js, connect.js, help.js, search.js, icons.js, app.css, examples/, viewer/ (no build step)
docs/       design docs & roadmap, help.md (the help inside the program)
```

## Running

**Windows**

1. Download the [ZIP file](https://github.com/Resinder/slate-studio/archive/refs/heads/main.zip) and unpack all of it into a folder of your own, best on a fast disk with 100 GB free for the models.
2. Double-click `start-slate.bat` in that folder. If Windows warns about a file from the internet, choose More info, then Run anyway.

The first time it gets Python and its packages into the folder of Slate Studio; nothing is installed in Windows itself. Then it starts Slate Studio
and its engines, and opens http://127.0.0.1:7860. On the setup page, one button puts Slate Studio on the desktop and in the Start menu.

**Linux**: `./start-slate.sh` does the same. It needs Python 3.11 or newer. Install ComfyUI yourself and enter its folder on the setup page.

**Elsewhere**

```
pip install -r requirements.txt
python backend/server.py --open
```

To end Slate Studio, click the engine lights at the bottom of the menu (Picture, Voice, Writer) and choose “Shut down Slate Studio”, or close its window.

To update, open Setup in Slate Studio: it says when there is a new version, and gets it. What you made and your settings stay.

To remove it, delete its folder, the shortcuts, and the folder of the models if you chose another one. Your films are in `backend/outputs`, or in the folder you moved them to under Setup: keep that folder if you want them.

Those lights show the engines; on a phone and in an open film they are at the top. Click them to stop the engines when you need the memory for something else.

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md), and [docs/needs-analysis.md](docs/needs-analysis.md) for the reasons behind it. What is expected of every page: [docs/usability.md](docs/usability.md).

## License

Slate Studio's code is MIT, see [LICENSE](LICENSE). The font Instrument Sans is under the SIL Open Font License
([OFL.txt](frontend/fonts/OFL.txt)), the 3D viewer [model-viewer](https://github.com/google/model-viewer) under the Apache License 2.0 ([LICENSE](frontend/viewer/LICENSE)). The models have their own licences. **Stable Audio 3 (sound effects),
LTX-2 (moving lips) and Drama 3 (acted lines) are free only below a yearly revenue** of 1, 10 and 0.5 million US dollars. Details are in the
[needs analysis](docs/needs-analysis.md).
