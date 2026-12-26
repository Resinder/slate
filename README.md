<p align="center"><a href="docs/media/the-light.mp4"><img src="docs/media/the-light.webp" width="832" alt="A lighthouse in a storm, a keeper in a yellow raincoat on a cliff path, a film clapperboard on black sand: scenes of the ad The light"></a></p>

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/logo-dark.svg"><img src="docs/media/logo.svg" width="300" alt="Slate Studio"></picture></p>

<p align="center"><b>Films from a few sentences, made on your own computer.</b><br>
Story, storyboard, scenes, voices, music and the final cut. Free and open source, no cloud, no account.</p>

<p align="center"><a href="#get-it">Get it</a> · <a href="docs/media/the-light.mp4">Watch the ad with sound</a> · <a href="docs/features.md">Everything it does</a> · <a href="docs/api.md">API</a></p>

The film above is the ad for Slate Studio, and Slate Studio made it: the lighthouse and its keeper, the narrator, the waves, the music, the logo and the end card.
The lighthouse does not exist, and neither does she. Once the story was settled, the 33 seconds took 17 minutes to render on one graphics card (RTX 5070 Ti, 16 GB).

## How it works

![The ad open in Slate Studio: the scenes, the player and the timeline](docs/media/studio.webp)

1. **Write a few sentences**, or bring a script, your own pictures and videos, or the web page of a product.
2. **Get a storyboard.** Change words, shots, light, camera and people before anything is filmed.
3. **Render.** Slate Studio films every scene, checks it against the storyboard, speaks, scores and mixes it.
4. **Change one thing** and only that is made again: another take, another line, another tune.
5. **Send it out** in the shape of YouTube, Reels or TikTok, with subtitles, a cover picture and the text for the post, or as a project for DaVinci Resolve and Premiere Pro.

## A whole studio, not one trick

![Two posters, a brass lantern as a 3D model, a coffee cart in Istanbul drawn like an anime, and a product photo of a black and yellow can](docs/media/gallery.webp)

Posters, a 3D model, a drawing and a product photo, all from a sentence or two each. Nothing was touched up afterwards.

| | |
|---|---|
| **Films and ads** | People, places and products keep their look in every scene. Positions, poses, camera and lens are yours to choose. |
| **Voices** | Describe a voice or copy your own. Characters speak with moving lips, whisper, laugh and shout. |
| **Music and sound** | A score that follows the film, songs with your lyrics, sound effects from words. |
| **Pictures, posters, logos, 3D** | Social posts in every size, print PDFs, logos as real SVG shapes, objects to turn around. |
| **Editing** | A real timeline for your own footage too: trim, split, blend, caption, match colours. HEIC photos and HDR videos from phones, voice messages and camcorder videos just work. |
| **Dubbing** | A video in another language, in the voices of the same people. |
| **Brands and clients** | Logo, colours, lettering, voice and music in one place. Clients write notes on the film in their browser. |
| **Automation** | An open API for n8n, Make and scripts, and MCP for Claude, Cursor and other assistants. |

The full list is in [docs/features.md](docs/features.md).

## On your phone too

![Slate Studio on a phone: the first page, a film on the timeline, its storyboard, and everything you made](docs/media/phone.webp)

Switch on **On other devices** on the setup page and scan the code, or type it on another computer. The computer does the work; the phone in the same Wi-Fi writes, orders, trims, watches and downloads.

<details><summary>More pictures of the program</summary>

![The storyboard: every scene with its picture, its description and its words](docs/media/storyboard.webp)

![A poster in six sizes at once](docs/media/poster.webp)

</details>

## Get it

**Windows**

1. Download the [ZIP file](https://github.com/Resinder/slate-studio/archive/refs/heads/main.zip) and unpack all of it into a folder of your own, best on a fast disk with 100 GB free for the models.
2. Double-click `start-slate.bat` in that folder. If Windows warns about a file from the internet, choose More info, then Run anyway.

The first time it gets Python and its packages into the folder of Slate Studio; nothing is installed in Windows itself. Then it starts Slate Studio
and its engines, and opens http://127.0.0.1:7860. On the setup page, one button puts Slate Studio on the desktop and in the Start menu.

**Linux and macOS**: `./start-slate.sh` does the same. It needs Python 3.11 or newer. The setup page gets the rest, as on Windows: ComfyUI for NVIDIA and AMD cards on Linux, and for Macs with an Apple chip.
On a Mac, Slate Studio is started and checked automatically with every change, but nobody has made a whole film on one yet; dubbing is not available there. [Tell us](https://github.com/Resinder/slate-studio/issues) how it goes.

**Elsewhere**

```
pip install -r requirements.txt
python backend/server.py --open
```

**On a server or a NAS**: [docs/docker.md](docs/docker.md) has the container, with the engines beside it or on another computer.

### What you need

- A graphics card from NVIDIA. Slate Studio is tested with 16 GB; the Models page says what fits yours.
- About 80 GB of disk space for a first film with a voice and music, about 215 GB for all the models.
- Windows 10 or 11 for the easy way above. Elsewhere you install Python 3.11 or newer yourself.

At the first start Slate Studio opens its **setup page**. It shows what is missing and gets it with one button, either what a first film takes or everything:

| | What for | Who installs it |
|---|---|---|
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) and the models | pictures, video, music, effects | Slate Studio |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) and its models | speech | Slate Studio |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) and their models | dubbing, only if you want it | Slate Studio, on the Models page |
| [Ollama](https://ollama.com/download) | storyboards from your sentences, and picture checks | you; Slate Studio gets its model |

Programs that are there already are found and used. If Slate Studio does not find one, or the models should go to another disk,
enter the folder at the bottom of the setup page.

### Good to know

- To end Slate Studio, click the engine lights (Picture, Voice, Writer) and choose “Shut down Slate Studio”, or close its window. The same lights stop the engines when you need the memory for something else.
- Another program needs the port 7860, for example Stable Diffusion WebUI? Give Slate Studio another one: on Windows press Windows+R, enter `setx SLATE_PORT 7980` and start Slate Studio again; elsewhere start it with `SLATE_PORT=7980 ./start-slate.sh`. Its address is then http://127.0.0.1:7980, also for phones and other tools, which have to be given the new one.
- To update, open Setup: it says when there is a new version, and gets it. What you made and your settings stay.
- To remove it, delete its folder, the shortcuts, and the folder of the models if you chose another one. Your films are in `backend/outputs`, or in the folder you moved them to under Setup: keep that folder if you want them.

## For developers

```
Browser UI (frontend/)
        │
   server.py  (FastAPI, :7860)  ── orchestrates everything
        ├── ComfyUI (:17860) ────────── Z-Image, FLUX.2 klein, Wan 2.2, LTX-2, ACE-Step, Stable Audio 3
        ├── llama.cpp (:17861-17863) ── speech (VoxCPM2, ZONOS3-Mini says calm lines, Drama 3 acts), only while somebody speaks
        ├── natural.py (:17864) ─────── FireRedTTS3, the most natural voice, in ComfyUI's Python
        ├── whisper.cpp, sherpa-onnx ── what is said in a video and by whom, only while a video is dubbed
        └── Ollama (:11434) ─────────── storyboards and picture checks
```

Slate Studio starts ComfyUI and the speech engine itself, watches them and starts them again after a crash. Its ComfyUI has its own
port and folders, so one that you use yourself is not disturbed. See [docs/architecture.md](docs/architecture.md) for the
whole picture.

```
backend/    Python: the engines, the films, the writer, the exports and their tests; web/ holds the HTTP routes
frontend/   HTML, CSS and plain JavaScript, no build step
docs/       architecture, API, roadmap, and help.md, which is also the help inside the program
```

What comes next is in [docs/ROADMAP.md](docs/ROADMAP.md), the reasons behind it in [docs/needs-analysis.md](docs/needs-analysis.md), and what is expected of every page in [docs/usability.md](docs/usability.md). How to set it up and check a change: [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Slate Studio's code is MIT, see [LICENSE](LICENSE). The font Instrument Sans is under the SIL Open Font License
([OFL.txt](frontend/fonts/OFL.txt)), the 3D viewer [model-viewer](https://github.com/google/model-viewer) under the Apache License 2.0 ([LICENSE](frontend/viewer/LICENSE)). The models have their own licences. **Stable Audio 3 (sound effects),
LTX-2 (moving lips) and Drama 3 (acted lines) are free only below a yearly revenue** of 1, 10 and 0.5 million US dollars. Details are in the
[needs analysis](docs/needs-analysis.md).
