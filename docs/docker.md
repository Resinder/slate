# Slate Studio in a container

For a Linux server or a NAS. On your own Windows PC or Mac, the [normal way](../README.md#get-it) is easier.

There is no ready image to download yet: these commands build it from this folder. It works on x86-64 and ARM64.

## Everything on one Linux computer

You need an NVIDIA card with its driver, Docker with Compose, the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html), and about 100 GB of disk space.

```
git clone https://github.com/Resinder/slate-studio && cd slate-studio
COMMIT=$(git rev-parse HEAD) docker compose up -d --build
```

Slate Studio and Ollama run now. Slate Studio does not have ComfyUI, the speech engine and the models yet; its Setup page gets them, as on any computer.

**Open Setup.** Slate Studio lets only the computer it runs on change programs, folders and keys. From your own computer, go there through SSH:

```
ssh -L 7860:127.0.0.1:7860 you@your-server
```

Leave that window open, and open http://127.0.0.1:7860/#/setup in your browser. If your own computer uses port 7860 already, write `-L 7999:127.0.0.1:7860` and open port 7999.

**Work from any device.** Open `http://your-server:7860` and type the code that the log shows. Each code connects one device, then the log shows the next one:

```
docker compose logs slate | grep "type this code"
```

Slate Studio has no encryption of its own. Keep it in your own network or behind a VPN.

## Only Slate Studio here, the engines on another computer

For a NAS or a small server, with the graphics card in a PC in the same network. Write the addresses of what you have into a file `.env` beside `compose.remote.yml`, for example:

```
SLATE_COMFY=http://192.168.1.20:8188
SLATE_VOICE=http://192.168.1.20:17861
SLATE_LLM_BASE=http://192.168.1.20:11434/v1
SLATE_WHISPER=http://192.168.1.20:8000/v1
```

```
COMMIT=$(git rev-parse HEAD) docker compose -f compose.remote.yml up -d --build
```

Leave out what you do not have. Setup and other devices work as above. In Portainer, choose the repository as the source of the stack and `compose.remote.yml` as its file, and enter the same names as environment variables.

These addresses work without a container too: set them before you start Slate Studio.

### On the computer with the card

Slate Studio does not start or stop engines on another computer. You start them there:

| Name | Program | How to start it |
|---|---|---|
| `SLATE_COMFY` | ComfyUI, for pictures, video, music and effects | `python main.py --listen 0.0.0.0 --max-upload-size 2000 --disable-metadata --fast fp16_accumulation cublas_ops` |
| `SLATE_VOICE` | llama.cpp with VoxCPM2 | `llama-server -m VoxCPM2-Q8_0.gguf -mm mmproj-VoxCPM2-BF16.gguf --host 0.0.0.0 --port 17861 -np 1 -c 4096 --no-webui` |
| `SLATE_STEADY`, `SLATE_ACTING` | llama.cpp with ZONOS3-Mini or Drama 3 | the same with their files, each on a port of its own |
| `SLATE_NATURAL` | FireRedTTS3 | `python backend/natural.py 17864 <its code> <its models> 0.0.0.0`, in ComfyUI's Python |
| `SLATE_LLM_BASE` | Ollama, or another service with OpenAI's API | Ollama with `OLLAMA_HOST=0.0.0.0` |
| `SLATE_WHISPER` | a whisper server with OpenAI's API and word times, such as speaches | whisper.cpp: `whisper-server -m <model> -l auto --host 0.0.0.0 --port 8000 --inference-path /v1/audio/transcriptions`. If the server wants the name of a model, set `SLATE_WHISPER_MODEL` |

None of these programs asks for a password. Whoever reaches them can use them, so open their ports only in a network you trust.

What is different from engines beside Slate Studio:

- **Models.** Slate Studio cannot put files into the other ComfyUI. Setup names those that a first film needs, and the Models page names a file when you ask for it. Slate Studio finds only its own models there, directly in ComfyUI's folders and not in folders inside them. To use others and to download from Slate Studio, mount the model folder of that ComfyUI into the container and set `SLATE_MODELS` to its path.
- **Memory of the card.** Slate Studio cannot stop a speech engine to make room for a video model. With less than about 24 GB, run only one speech engine, or let it run on the processor.
- **Files left behind.** ComfyUI keeps what it was sent in its `input` folder and what it made in `output`. It has no way to delete them from outside, so empty both now and then.
- **Dubbing** is not available: it needs ComfyUI beside Slate Studio.

## What a small NAS can do

Without any engine, on an ordinary processor (a small one takes its time for 4K, and 4 GB of memory is a good minimum):

| Works on the NAS alone | Needs an engine on another computer |
|---|---|
| Edit: cut, join, titles, sounds, export in every shape | pictures, video, music and effects: ComfyUI |
| Posters from your own photo or from words alone | voices: a speech engine |
| Logos from a name, or from a finished mark that you upload | storyboards from your sentences and picture checks: Ollama |
| Enhance: pauses and breaths, noise, level, colours | Enhance's filler words and repeated words: whisper |
| your library, brands, review by clients, the API | posters and logos with a drawn picture: ComfyUI |

With the engines elsewhere, the NAS plans, mixes and joins the film, keeps it, and is there for every device.

## Good to know

- **What is kept.** All of it is in the volume `slate`, in the container `/slate`: films in `outputs`, settings in `data`, and ComfyUI with its models. `docker compose down` keeps it, `docker compose down -v` deletes it. For a folder of your own, write `/path/on/the/server:/slate` instead of `slate:/slate`, and give it to the user of the container first: `sudo chown 1000:1000 /path/on/the/server`.
- **Update.** `git pull`, then the same command as at the start. Slate Studio does not update itself in a container.
- **Another port.** Set `SLATE_PORT`, for example to 7980, in `.env`.
- **Stop it** with `docker compose stop`. “Shut down Slate Studio” in the program only starts it again.
- **The API** works from other computers with a key, which you make in Setup.
- **Is it well?** `docker compose ps` says healthy when Slate Studio answers.
