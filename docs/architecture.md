# Slate Studio — Architecture

## Layout
```
backend/    config.py, pipeline.py, planner.py, reviewer.py, film.py, server.py, test_*.py
frontend/   index.html, app.js, app.css   (plain JavaScript, no build step)
docs/       roadmap, needs analysis and design docs
```

## Modules
- **config.py**: service URLs, paths, limits and lookup tables (formats, camera moves, languages).
- **pipeline.py**: the media engine. SwarmUI and ComfyUI calls (`swarm_gen`, `comfy_run`, `comfy_i2v`), generators
  (`g_music`, `g_sfx`, `g_voice`), ffmpeg helpers (`concat_clips`, `upscale_video`, `build_track`, `master_mix`), and
  `render_one_scene`, which splits a long scene into chained clips. `probe` and the `own_*` helpers turn an uploaded
  file into a picture, clip or sound the rest of the pipeline can use. `STOP` cancels the running job.
- **planner.py**: writes the storyboard (`plan_film`, `plan_ad`) through an OpenAI-compatible LLM. Ollama by default,
  changeable with `SLATE_LLM_*`.
- **reviewer.py**: scores a frame against its description (`verify_scene`) and decides about retries (`improve`).
  Ollama vision model, changeable with `SLATE_VLM_*`.
- **film.py**: film projects, see below.
- **server.py**: HTTP only. Jobs, one GPU lock, endpoints, and a middleware that refuses cross-site requests.

## Film projects
Each film is one manifest, `outputs/<id>.job.json`. It is the only source of truth, so nothing depends on the server's
memory.

- **Edit**: the UI sends the whole storyboard (`POST /film/{id}`); a removed scene stays on disk, so undo can bring it
  back.
- **Takes**: every render of a scene is kept, and `take` says which one is in the film. Changing the picture, camera,
  length or look of a rendered scene marks it *stale*.
- **Status** is derived, never stored. `signature` lists what the finished file depends on; if it differs from the one
  saved with the file, the film is out of date.
- **Render** (`POST /film/{id}/render`) brings the film up to date and redoes only stale scenes. `what` is one of:
  - `film`: everything that is stale, then the mix
  - `stills`: preview pictures only
  - `take`, `animate`, `image`: one scene with a new picture, with the same picture, or only a new picture
  - `rest`: one scene and those that continue its shot
- **Checking**: a new start picture is checked and redrawn before it is animated, then the clip is checked. A picture
  the user has already seen (previewed or uploaded) is never replaced.
- **Continuous shots**: a take records which clip it follows. When that clip is replaced, the join is *broken* and the
  UI offers a repair.
- **Narration**: recorded once per text, language and voice. If no voice is chosen, later scenes copy the voice of the
  film's first recording.
- **Uploads** (`POST /film/{id}/upload`): `use` says what the file is for.
  - `picture`: a picture becomes the scene's start picture. A video becomes a take with a `source`; it is never scored
    or redone, and is refitted from its source when the format or the narration changes. Without `scene`, a new scene
    is added.
  - `recording`: replaces the scene's narration.
  - `music`: the film's music, looped or cut to length. With `remix` above 0, the music model reworks it.
  - `voice`: the sample the narrator's voice is copied from.
- `migrate` reads films made before this format.

## Frontend
`app.js` has three pages: `#/`, `#/film/<id>` and `#/quick`. `paint()` draws what the server derives and `paintFields()`
draws the form, so a refresh during a render never disturbs typing. Edits save themselves. If the server is away, they
wait and are sent when it returns.

## Principle
Planning, checking, media engine, film projects and HTTP are separate modules. A new capability extends the right one,
not `server.py`.
