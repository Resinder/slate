# Slate Studio — API

Other tools (n8n, Make, scripts, your own apps) can order films, videos, pictures, logos, 3D models, music, speech and dubbed videos from Slate Studio, and run your own ComfyUI workflows in it. The address is
`http://127.0.0.1:7860/api/v1`. JSON goes in, JSON comes out. On the computer that Slate Studio runs on, no key is needed.
With [another port](../README.md#good-to-know) (`SLATE_PORT`), write that one instead of 7860 in every example here, also for MCP. The Setup page shows the examples with the right one.

All calls with all their fields: `http://127.0.0.1:7860/api/v1/docs` (opens only on this computer, and loads its viewer from the internet),
or `/api/v1/openapi.json` for a program.

| Call | What it does |
|---|---|
| `POST /jobs` | orders something, answers at once with `{id, status, url}` |
| `GET /jobs/{id}?wait=60` | how far it is, and the finished files |
| `GET /jobs?limit=20` | the newest work first, also what was made on the pages |
| `DELETE /jobs/{id}` | stops it |
| `POST /files` | uploads a file that jobs can use |
| `GET /files/{name}` | downloads a result, by its name or the id of its job |
| `GET /options` | every value a job may have, and which models are missing |
| `GET /workflows/{id}` | the fields of one of your ComfyUI workflows |
| `POST /mcp` | the same for [Claude, Cursor and other assistants](#claude-cursor-and-other-assistants) |

## First call
```
curl http://127.0.0.1:7860/api/v1/jobs -H "Content-Type: application/json" -d "{\"kind\":\"image\",\"prompt\":\"a red cup on a wooden table\"}"
```
```json
{"id": "3f9c1a7be204", "status": "queued", "url": "http://127.0.0.1:7860/api/v1/jobs/3f9c1a7be204"}
```
`kind` is `image`, `video`, `music`, `voice`, [`logo`](#a-logo), [`poster`](#a-poster), [`object`](#a-3d-model), [`film`](#a-film-in-one-call), [`versions`](#a-film-for-every-platform), [`translation`](#a-film-in-another-language), [`dub`](#a-video-in-another-language), [`tidy`](#a-video-without-its-pauses) or [`workflow`](#your-own-comfyui-workflow). For `voice` the prompt is what is said. More fields for the first four:

- `fmt` (or `"fmt": "Custom"` with `cw` and `ch`), `fps`, `seconds` (video 1 to 60, music 5 to 240)
- `look`, `shot`, `angle`, `lens`, `light`, `motion` (in `/options`: `looks`, `shots`, `angles`, `lenses`, `lights`, `cameras`), `imgmodel`, `vidmodel`, `lora` (`image_models`, `video_models`, `loras`; your own workflows that you tried as a model are in `flows`)
- `voicetext` (what is said in a video), `voice`, `instruct` (a voice in words), `how` (how it is said: words from `voice_how` in `/options`, such as `ill, whispering`, or your own), `speed`, `music`, `sfx`, `lips`
- `musicstyle`, `tempo`, `key`, `beat`, `lyrics`, `lyrics_lang`
- `upscale` (`1080p`, `4K`), `detail`
- `start`, `refs`, `change`, `restyle`: see [Your own files](#your-own-files)

A field that does not exist is refused, so a typing error does not go unnoticed.

## When is it ready?
There is one graphics card, so jobs run one after the other. A picture takes seconds, a film can take an hour.

**Wait.** `GET /jobs/{id}?wait=60` answers as soon as the job ends, at the latest after 60 seconds. Ask again while the status is
`queued` or `running`.
```json
{"id": "3f9c1a7be204", "kind": "image", "status": "done", "step": null, "error": null,
 "files": [{"url": "http://127.0.0.1:7860/api/v1/files/3f9c1a7be204.png", "type": "image", "name": "3f9c1a7be204.png"}]}
```
`status` is `queued`, `running`, `done`, `failed` (then `error` says why) or `cancelled`. Finished work is found after a restart too.
A job that was waiting or running when Slate Studio stopped is not started again.

**Or be called.** With `"callback": "https://…"` in the job, Slate Studio posts the same JSON to that address when the job ends, however
it ends. If the answer is not a 2xx status, it tries again after 5, 30 and 120 seconds. It does not follow redirects. A callback is
lost when Slate Studio is closed before it.

## A logo
```json
{"kind": "logo", "name": "Kuzey", "tagline": "coffee", "prompt": "a lighthouse, seen from the side", "mark": "Symbol", "colours": 2}
```
The files are a PNG with a clear ground and an SVG. Without `prompt` the logo is the name alone. More fields: `hues` (the colours in words), `font`
and `layout` (in `/options`: `lettering`, `layouts`; the kinds of mark are `marks`), `start` (your sketch, drawn again as a clean mark; with
`"keep": true` a finished mark, only traced). The id of the job is the id of the logo, open to changes in the Logo room.

## A poster
```json
{"kind": "poster", "prompt": "The opening of a small coffee house on Saturday. The first cup is free.", "style": "photo"}
```
The files are one PNG for each of the six sizes (`<id>.square.png`, `portrait`, `story`, `wide`, `link`, `print`) and `<id>.print.pdf`. The writer
makes the words in the language of the prompt; give `head`, `text`, `call` (the button) and `small` to write them yourself. More fields:
`picture` (what the picture shows), `style` (`poster_styles` in `/options`), `font` (one of `lettering`), `start` (the id of your own picture, with
`"keep": false` put into a new one), `logo` (the id of a picture of your logo) and `brand` (the id of one of the `brands` in `/options`: its
logo, colours, lettering and line). The poster stays open to changes in the Poster room.

`pages` (1 to 10) makes a post of that many pictures to swipe through; the writer makes the words of those after the first. They come as
`<id>.square.2.png`, `<id>.square.3.png` and so on, also in `portrait` and `story`, and `<id>.portrait.pdf` holds them all for LinkedIn.

## A 3D model
```json
{"kind": "object", "prompt": "a fern in a clay pot"}
```
The files are `<id>.glb`, with its colours, and `<id>.view.png`, a picture of it on a clear ground. With `start` (the id of your own picture) that picture is made into
3D as it is and `prompt` is not needed; with `"keep": false` it is drawn again first, as `prompt` says. `"label": true` is for things with print on them:
the sides that the picture does not show come out clean.

A video in which it turns round once and ends where it began:
```json
{"kind": "turntable", "start": "<id of the 3D model's job>", "shape": "9:16", "seconds": 6, "ground": "#e8e4dc"}
```
`shape` is `16:9`, `9:16`, `1:1` or `4:5`, and `seconds` 2 to 20. `ground` is the colour behind it; `picture`, the id of your own picture, stands there instead.

## A film in one call
```json
{"kind": "film", "synopsis": "A lighthouse keeper finds a message in a bottle.", "scenes": 5, "style": "watercolour",
 "settings": {"fmt": "YouTube 16:9 (832×480)", "lang": "en"}, "callback": "https://…"}
```
Slate Studio writes the storyboard, draws, animates, speaks, composes and mixes. `"mode": "ad"` with `cta` makes an ad. `brand`
(the id of one of the `brands` in `/options`) gives it a logo, colours, lettering and a line on the end card. `cast` (up to 8 ids of the
`library` in `/options`) says which people, places and things it is about. With `"exact": true` the `prompt` is a finished script
(`Ada: Hello.`, a screenplay, a table, or plain text for a narrator): its words are spoken as they stand, and it says how many scenes there are. `settings` takes
what `/options` lists under `defaults`; what you leave out has that value. The id of the job is the id of the film: it is among your films
like any other, at `http://127.0.0.1:7860/#/film/<id>`, where every scene can still be changed. When a film fails half way, open it there
and go on.

## A film for every platform
```json
{"kind": "versions", "start": "<id of the film>", "platforms": ["tiktok", "youtube", "editor"], "frame": "fill"}
```
The names are the `platforms` in `/options`; `editor` is a zip with clips, sound tracks and a timeline for DaVinci Resolve or Premiere Pro. With `"frame": "fit"` the
whole picture stays, on a blurred copy of itself; otherwise what does not fit is cut off. Nothing is rendered again, only framed, and captions, title and logo are drawn for each shape.
The job has the id of the film. Its files are the film and then the versions, each with its `platform`:
```json
{"url": "http://127.0.0.1:7860/api/v1/files/3f9c1a7be204_export0c1d2e3f.mp4", "type": "video", "name": "3f9c1a7be204_export0c1d2e3f.mp4", "platform": "tiktok"}
```
`platforms` and `frame` can stand in the order for a `film` or a `translation` as well: then the same job makes the versions too.

## A film in another language
```json
{"kind": "translation", "start": "<id of the film>", "to": "de", "platforms": ["tiktok"]}
```
makes a second film: what is said and written is translated and spoken again, and the scenes keep their pictures. Lines that you recorded yourself stay as they are.
The id of the job is the id of the new film. Both `versions` and `translation` need a film that is up to date with its last changes.

## A video in another language
This is for videos that Slate Studio did not make. Upload the video or the recording ([below](#your-own-files)), then:
```json
{"kind": "dub", "start": "b81e5c0f7a36", "to": "tr", "sure": true}
```
Slate Studio writes down what is said and by whom, translates it, and says it in the voices of the same people. The sounds behind the voices
stay. `to` is one of the `langs` in `/options`. `"sure": true` says that you may use the voices of the people in the video; without it the job
is refused. When Slate Studio hears the wrong language or number of speakers, say them: `"lang": "en"`, `"people": 2`. `title` names the result.

The id of the job is the id of the dub: at `http://127.0.0.1:7860/#/make/dub/<id>` every line can be corrected and the video made again. From a video comes an MP4, from a WAV or FLAC file a WAV, from any other sound an MP3.
`http://127.0.0.1:7860/dub/<id>/subtitles.srt` is what is said as subtitles, with `?of=text` in the original language; this address answers only on the computer itself.

## A video without its pauses
```json
{"kind": "tidy", "start": "b81e5c0f7a36", "what": ["breath", "pause"]}
```
takes the breaths, long pauses, filler words, repeated words and broken starts out of an uploaded video of somebody speaking; `what` says which of `breath`, `pause`, `filler`, `repeat` and
`false_start` (all of them without it). A long pause gets as short as this speaker's usual one, and what is only perhaps a breath or a filler stays. Words need the model Dubbing; without it only
breaths and pauses go. `"zoom": false` leaves out the small change of size that hides the jumps. The id of the job is the id of a film, where every piece can be pulled out again.
`platforms` and `frame` can stand here too.

## Your own ComfyUI workflow
Add it once on the page Workflow. `/options` then lists it under `workflows`, and `GET /workflows/{id}` says which fields it has: `key`, `label`,
`kind`, the `value` it has now, and for a choice its `options`.
```json
{"kind": "workflow", "workflow": "<its id>", "values": {"6.text": "a red fox in the snow", "3.steps": 30}, "files": {"10.image": "b81e5c0f7a36"}}
```
Give only what should differ. A seed is a new one each time unless you give it. A field for a picture, a video or a sound always needs a file:
the id of a file ([below](#your-own-files)). The job has every file that the run made; a video comes before pictures, and pictures before sound. A workflow that takes a 3D model runs on the page only.

## Your own files
```
curl http://127.0.0.1:7860/api/v1/files -F "file=@cup.jpg"
```
answers `{"id": "b81e5c0f7a36", "kind": "image"}`; a video or sound also has `seconds`. What Slate Studio made itself needs no upload: the id of
a finished job is the id of its first file. Use the id in a job:

- `start`: the picture to redraw (`image`; `change` from 0 to 1 says how far) or to animate (`video`), the video to add sound to, or the
  song to remix (`music`). `"restyle": true` changes a video as the prompt says.
- `refs`: up to 4 pictures, called `image 1`, `image 2`, … in the prompt.

An upload may have 2 GB. It is removed a day after it was last used.

## Claude, Cursor and other assistants
An assistant that speaks MCP (Model Context Protocol) can order all of this while you talk with it: “make a poster for Saturday, and then a ten second video of it”.
The address is `http://127.0.0.1:7860/api/v1/mcp`, transport HTTP. For Claude Code:
```
claude mcp add --transport http slate-studio http://127.0.0.1:7860/api/v1/mcp
```
Other programs take it in a file such as `.cursor/mcp.json` or `.mcp.json`:
```json
{"mcpServers": {"slate-studio": {"type": "http", "url": "http://127.0.0.1:7860/api/v1/mcp"}}}
```
[From another computer](#from-another-computer) it needs a key too: `--header "Authorization: Bearer slate_…"`, or `"headers": {"Authorization": "Bearer slate_…"}`.

| Tool | What it does |
|---|---|
| `make_clip`, `make_logo`, `make_poster`, `make_object`, `make_turntable`, `make_film`, `make_versions`, `make_translation`, `make_dub`, `make_tidy`, `run_workflow` | order a job, with the fields described above |
| `get_job` | how far it is, waiting up to 45 seconds; for a finished picture, logo, poster or 3D model also a small view, so that the assistant sees what it made |
| `list_jobs`, `stop_job` | as above |
| `get_options`, `get_workflow` | what can be given |

The assistant sends what you ask for and gets small pictures back. When it runs in the cloud, they go there; Slate Studio itself sends nothing. It uploads your own
files with `POST /files`, so it has to be one that can run commands; otherwise start from something made in Slate Studio. Assistants on a website cannot reach your computer.

## n8n
**HTTP Request** node: Method `POST`, URL `http://127.0.0.1:7860/api/v1/jobs`, Send Body on, Body Content Type `JSON`, and this body:
```json
{"kind": "voice", "prompt": "Good morning.", "callback": "{{ $execution.resumeUrl }}"}
```
Then a **Wait** node: Resume `On Webhook Call`, HTTP Method `POST`. The workflow goes on when the job has ended, and finds it under
`body`. A second HTTP Request node downloads `{{ $json.body.files[0].url }}` with Response Format `File`. To upload, use Body Content
Type `Form-Data` with an `n8n Binary File` parameter named `file`. For a short job, `?wait=60` is simpler than a callback.

n8n in Docker counts as another computer, also on the same machine. It needs the next section: the address
`http://host.docker.internal:7860` or a network address, and a key (Authentication `Generic Credential Type`, `Header Auth`, name
`Authorization`, value `Bearer slate_…`). For callbacks, n8n's own address (`N8N_WEBHOOK_URL`, in older versions `WEBHOOK_URL`) must be a
network address, not `localhost`.

Make runs in the cloud and cannot reach your computer by itself. It needs a tunnel with HTTPS, and sends the key.

## From another computer
On the Setup page, under **Connect other tools**, switch on “Other computers may use the API” and create a key for each tool. Slate Studio
starts again and then listens on the network; the firewall of Windows may ask whether it may. The page lists the addresses. Send the key
with every call:
```
curl http://192.168.1.5:7860/api/v1/jobs -H "Authorization: Bearer slate_…"
```
- With a key other computers get `/api/v1` and nothing else. The pages open only on devices that were connected under **On other devices**
  on the Setup page, and such a device cannot use the API without a key. A key inside the address does not count.
- A key can do everything the API can: order, stop, and see and download all results. Remove it and it stops working at once.
- Slate Studio keeps only a hash of a key. If you lose one, make another.
- The key travels unencrypted, so use it only in a network you trust. For anything else put HTTPS or a VPN in front, and do not open the
  port to the internet. What comes through a proxy needs a key, even when the proxy runs on the same computer.
- A callback ordered from another computer cannot go to `localhost`: the programs there trust this computer.

## Errors
Every error has this shape, with a fitting HTTP status:
```json
{"error": {"code": "bad_request", "message": "shot: there is no “huge”. /api/v1/options lists what there is."}}
```
| Status | `code` | |
|---|---|---|
| 400 | `bad_request` | a value that does not exist, a model that is not installed, a file that cannot be read |
| 403 | `forbidden` | from another computer: switched off, no valid key, or not `/api/v1` |
| 404 | `not_found` | no such job, file or upload |
| 405 | `method_not_allowed` | the address is right, the method is not |
| 413 | `too_large` | more than 2 GB for a file, or 1 MB for anything else |
| 422 | `invalid` | a field is missing, has the wrong type or does not exist |
| 500 | `internal` | a mistake in Slate Studio; `data/slate.log` says more |
| 507 | `disk_full` | the disk is full |

A job that was accepted and fails later is not an HTTP error: its `status` is `failed`.
