<p align="center"><a href="docs/media/the-light.mp4"><img src="docs/media/the-light.webp" width="832" alt="A lighthouse in a storm, a keeper in a yellow raincoat on a cliff path, a film clapperboard on black sand: scenes of the ad The light"></a></p>

<p align="center"><img src="docs/media/logo.png" width="300" alt="Slate Studio"></p>

<p align="center"><b>Films from a few sentences, made on your own computer.</b><br>
Story, storyboard, scenes, voices, music and the final cut. Free and open source, no cloud, no account.</p>

<p align="center"><a href="#get-it">Get it</a> · <a href="docs/media/the-light.mp4">Watch the ad with sound</a> · <a href="docs/features.md">Everything it does</a> · <a href="docs/api.md">API</a></p>

The film above is the ad for Slate Studio, and Slate Studio made it: the lighthouse, the keeper, the narrator, the waves, the music, the logo and the end card.
None of them exists outside of it. It took FACTS on one graphics card (RTX 5070 Ti, 16 GB).

## How it works

![The ad open in Slate Studio: the scenes, the player and the timeline](docs/media/studio.webp)

1. **Write a few sentences**, or bring a script, your own pictures and videos, or the web page of a product.
2. **Get a storyboard.** Change words, shots, light, camera and people before anything is filmed.
3. **Render.** Slate Studio films every scene, checks it against the storyboard, speaks, scores and mixes it.
4. **Change one thing** and only that is made again: another take, another line, another tune.
5. **Send it out** in the shape of YouTube, Reels or TikTok, with subtitles, a cover picture and the text for the post, or as a project for DaVinci Resolve and Premiere Pro.

## A whole studio, not one trick

GALLERY

| | |
|---|---|
| **Films and ads** | People, places and products keep their look in every scene. Positions, poses, camera and lens are yours to choose. |
| **Voices** | Describe a voice or copy your own. Characters speak with moving lips, whisper, laugh and shout. |
| **Music and sound** | A score that follows the film, songs with your lyrics, sound effects from words. |
| **Pictures, posters, logos, 3D** | Social posts in every size, print PDFs, logos as real SVG shapes, objects to turn around. |
| **Editing** | A real timeline for your own footage too: trim, split, blend, caption, match colours. |
| **Dubbing** | A video in another language, in the voices of the same people. |
| **Brands and clients** | Logo, colours, lettering, voice and music in one place. Clients write notes on the film in their browser. |
| **Automation** | An open API for n8n, Make and scripts, and MCP for Claude, Cursor and other assistants. |

The full list is in [docs/features.md](docs/features.md).

## On your phone too

![Slate Studio on a phone: PHONEALT](docs/media/phone.webp)

## Get it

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

### What you need

- A graphics card from NVIDIA. Slate Studio is tested with 16 GB; the Models page says what fits yours.
- About 80 GB of disk space for the models that every film needs, about 215 GB for all of them.
- Windows 10 or 11 for the easy way above. Elsewhere you install ComfyUI and Python 3.11 or newer yourself.

At the first start Slate Studio opens its **setup page**. It shows what is missing and gets it with one button:

| | What for | Who installs it |
|---|---|---|
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) and the models | pictures, video, music, effects | Slate Studio |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) and its models | speech | Slate Studio |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) and their models | dubbing, only if you want it | Slate Studio, on the Models page |
| [Ollama](https://ollama.com/download) | storyboards and picture checks | you; Slate Studio gets its model |

Programs that are there already are found and used. If Slate Studio does not find one, or the models should go to another disk,
enter the folder at the bottom of the setup page.

### Good to know

- To end Slate Studio, click the engine lights (Picture, Voice, Writer) and choose “Shut down Slate Studio”, or close its window. The same lights stop the engines when you need the memory for something else.
- To update, open Setup: it says when there is a new version, and gets it. What you made and your settings stay.
- To remove it, delete its folder, the shortcuts, and the folder of the models if you chose another one. Your films are in `backend/outputs`, or in the folder you moved them to under Setup: keep that folder if you want them.

## For developers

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

<details><summary>Project layout</summary>

```
backend/    Python: server.py and web/ (API), film.py (film projects), stage.py (positions and poses), logo.py (logos), poster.py (posters), brands.py (brands), solid.py (3D models), pipeline.py (media
            engine), draw.py (pictures), engines.py (starts ComfyUI and the speech engine), planner.py, writer.py (changes a storyboard), dub.py and split.py (dubbing), flow.py (your ComfyUI workflows), reviewer.py (QC), models.py and finds.py (Models page), setup.py (setup page), place.py (the folder of the films), help.py (help), api.py (public API), mcp.py (the same for AI assistants), library.py, webpage.py (a product or a brand from its web page), screenplay.py (a finished script), presets.py, titles.py
            (captions, title, logo, end card), grade.py (matching colours), export.py (platforms, video editors), config.py, tests
frontend/   index.html, app.js, home.js, works.js, kept.js, rough.js, timeline.js, tones.js, trim.js, panels.js, craft.js, vector.js, quick.js, logo.js, poster.js, brands.js, solid.js, dub.js, library.js, writer.js, presets.js, pictures.js, cast.js, script.js, export.js, review.js, post.js, parcel.js, print.js, stage.js, models.js, finds.js, accounts.js, setup.js, place.js, connect.js, help.js, search.js, icons.js, app.css, examples/, viewer/ (no build step)
docs/       design docs & roadmap, help.md (the help inside the program)
```

</details>

What comes next is in [docs/ROADMAP.md](docs/ROADMAP.md), the reasons behind it in [docs/needs-analysis.md](docs/needs-analysis.md), and what is expected of every page in [docs/usability.md](docs/usability.md).

## License

Slate Studio's code is MIT, see [LICENSE](LICENSE). The font Instrument Sans is under the SIL Open Font License
([OFL.txt](frontend/fonts/OFL.txt)), the 3D viewer [model-viewer](https://github.com/google/model-viewer) under the Apache License 2.0 ([LICENSE](frontend/viewer/LICENSE)). The models have their own licences. **Stable Audio 3 (sound effects),
LTX-2 (moving lips) and Drama 3 (acted lines) are free only below a yearly revenue** of 1, 10 and 0.5 million US dollars. Details are in the
[needs analysis](docs/needs-analysis.md).
