# Slate Studio — Architecture

## Layout
```
backend/    (one short group per line: add a file to its group, so that two branches seldom meet on a line)
            config.py, engines.py, families.py, draw.py, stills.py, paint.py, animate.py, pipeline.py
            planner.py, props.py, pens.py, writer.py, reviewer.py
            film.py, motion.py, stage.py, posed.py
            titles.py, grade.py, finish.py, export.py, review.py (with review.html)
            logo.py, poster.py, brands.py
            solid.py
            dub.py, split.py, natural.py, spoken.py, enhance.py, improve.py, captions.py, stretch.py
            library.py, looks.py, faces.py
            webpage.py, screenplay.py, scriptfile.py
            projects.py, series.py, presets.py, stars.py, trash.py
            filmfile.py, backup.py, report.py
            models.py, suits.py, room.py, finds.py
            setup.py, place.py, awake.py, fresh.py
            help.py, flow.py
            server.py, api.py, phones.py, mcp.py
            web/ (the endpoints), fonts/
            test_*.py (with scratch.py for their folders)
frontend/   (plain JavaScript, no build step)
            index.html, pair.html, app.css, app.js, icons.js
            home.js, works.js, search.js, trash.js, kept.js
            mentions.js, channels.js, timeline.js, insert.js, rough.js, finish.js, trim.js, tones.js, stretch.js, enhance.js, improve.js, captions.js
            panels.js, craft.js, stage.js, cast.js
            quick.js, pictures.js, brushes.js, paint.js, vector.js
            logo.js, poster.js, brands.js, print.js
            solid.js
            dub.js, names.js
            library.js, looks.js
            writer.js, script.js, tell.js
            presets.js, serial.js, flow.js
            export.js, review.js, post.js, filmfile.js, parcel.js
            models.js, freeing.js, finds.js
            setup.js, accounts.js, place.js, backup.js
            phone.js, connect.js, help.js
            fonts/, examples/, viewer/ (model-viewer)
docs/       roadmap, needs analysis and design docs; help.md, which the program shows to its users
```

## Modules
- **config.py**: service URLs, paths, limits and the vocabulary: formats, frame rates, camera moves, shots, angles, lenses,
  light, looks, transitions, voices. Each word has the text the model gets. Also how our own files are kept: `put` writes beside the old one, waits
  for the disk and swaps the names; `read_own` (one list of everything) puts a damaged file aside as `<name>.damaged-<time>.json` and starts an empty
  one; `read_note` (one film, brand, person…) refuses a damaged one, so that only that one is missing. `/health` names them all in `broken`.
- **engines.py**: finds, starts, watches and stops ComfyUI and the speech engine. ComfyUI runs on Slate's own port with its own
  folders in `data/engine/`, without the user's add-ons. Speech is llama.cpp's `llama-server`, with VoxCPM2 (`voice`),
  ZONOS3-Mini (`steady`) or Drama 3 (`acting`), or FireRedTTS3 (`natural`), which **natural.py** runs in ComfyUI's Python with its makers' own code (`data/natural/`, one commit, checked by hash);
  the last three are a choice on the Models page. Each starts with the first line it has to say, and is stopped when ComfyUI needs
  the memory, when another one speaks and the card has no room for both, or after five quiet minutes; that last one only by the Slate that started it, because another Slate may be using it. One that a killed
  Slate left behind is used again, and ends when its memory is needed or with a click on Stop. `asked(id)` goes around each request: an engine that ends or hangs meanwhile is started again and asked once more. `ready(id)` waits for an engine and starts it when a job needs it.
  `tidy()` removes what Slate sent to ComfyUI and got back when a job ends, and what a crash left behind at the start: only files
  with the names Slate gives (`OURS`; a new file name or `filename_prefix` belongs there too).
  `asked(id)` goes around a request: when the connection breaks off it raises `Fell`, a sentence with the exit code and the last words. `comfy_run` and `_say` then ask once more,
  after `ready` has started the engine again; `film._retry` does not repeat a `Fell`. A ComfyUI that still answers but lost the graphics card (sleep, a driver reset; `LOST` in pipeline.py) is stopped by `lost` and goes the same way. The log of the last run that fell at work stays as `<name>.old.log`, also for the report.
  An engine that ends three times in a row stays off, and the page shows its last words. Nothing starts before `start()`,
  so tests and scripts can import everything.
- **families.py**: the kinds of picture models Slate can draw with, as data: how a file and an add-on are told, the parts, the settings, the words on the page. A new kind
  is one entry there and one line in `test_draw.py`. `tools/compare_models.py` draws the same eight pictures with several models, for judging a new one.
- **draw.py**: ComfyUI graphs for pictures from words. Knows which family a model file belongs to, which text encoders and
  VAE it still needs, and which style add-ons go with it.
- **stills.py**: how large a film's pictures are drawn: at about 1.6 megapixels in the film's shape (`size`), because at 832x480 faces and hands get too few
  pixels. SDXL and SD 1.5 get the size they were taught on. Start and last pictures and the cast are kept like that, for posters and the storyboard on paper; every video graph
  makes them smaller with Lanczos. When the card's memory is too small, `large` draws at the film's size. `SLATE_STILL_MP` sets the megapixels, and 0
  draws at the film's size as before. `tools/compare_stills.py` draws both ways with the same seeds and prints the seconds.
- **animate.py**: which model animates: Slate's Wan 2.2, LTX-2 (`QUICK`; its graph is `pipeline.quick_i2v`), or the user's own Wan 2.2 image-to-video models. Finds the two files of each (high and low; `models.half`
  reads that from their names), what they still need, and whether the speed-up is built in. `pick` gives `comfy_i2v` its files.
- **paint.py**: a part of a picture drawn anew. The model gets the part with as much again around it, at one megapixel (`around`), with noise only where it was painted (`part` in `pipeline.klein`). Of what comes back only
  the painted part is put into the picture, with an edge that gets soft inwards, so every other pixel is the same as before (`test_paint.py`). To take something out, its place is filled from its surroundings first: the model would draw again what it sees.
  `web/paint.py`: `POST /paint` makes a picture to look at (`paint_<job>.png`, the last ten stay) and changes nothing else. `/paint/keep`, `/film/{fid}/painted`, `/poster/{id}/picture` (`placed`) or a photo of the library take it.
- **pipeline.py**: the media engine. Runs graphs (`comfy_run`), pictures (`picture`), clips (`comfy_i2v`), generators
  (`g_music`, `g_sfx`, `g_voice`), pictures drawn from reference pictures, lip sync, ffmpeg helpers (`concat_clips`, `upscale_video`, `detail`, `build_track`, `master_mix`), and
  `render_one_scene`, which splits a long scene into chained clips. `probe` and the `own_*` helpers turn an uploaded
  file into a picture, clip or sound the rest of the pipeline can use. `open_heic` puts a phone's photo together as soon as
  it is received, so nothing behind the door ever meets a HEIC file. `even` is
  the filter an old or a camcorder's video needs first (whole pictures, square dots); put it before `sdr`. `STOP` cancels the running job.
- **pens.py**: which model the writer is. `TRIED` holds the ones that Slate was tried with, and what they take of the card;
  `advised` is the largest that fits, `settle` keeps what Ollama already has as long as nobody chose, `choices` is the list on
  the setup page. The choice stands in the settings (`writer`) and sets `planner.LLM_MODEL` and `reviewer.VLM_MODEL`; an
  environment variable or another service than Ollama turns choosing off.
- **planner.py**: writes the storyboard (`plan_film`, `plan_ad`) through an OpenAI-compatible LLM. Ollama by default,
  changeable with `SLATE_LLM_*`. The style goes into every picture prompt, so it holds no characters: their looks are
  added to the scenes that show them. The writer shortens names: `same_one` takes its "Elif" for the "Elif Arslan" of the library, unless two fit. With `seen`, what the user's pictures show, it makes one scene for each picture in their order;
  after a second wrong count, a picture without a scene gets its own description. Shot, angle and light stay empty: they are in the picture.
  `ollama` reads every answer of Ollama as a stream, also for reviewer.py: a slow computer may write as long as it needs, only silence counts as
  a failure. While it waits it calls `meanwhile`, where `web/jobs.py` ends a job that was stopped and counts the words in its step.
- **writer.py**: works on a storyboard that exists: changes one scene, adds one, or goes through the whole script. Each field of
  the answer is checked like one from a user, a field that only repeats the old words is dropped, and a scene the model forgot
  stays. An answer without use gets one more try. It changes nothing itself: it returns `[{id, set}]`, without `id` for a new scene.
- **motion.py**: what the video model is told. It sees the first picture, so a scene with an `action` (what moves, written by the writer, changeable under
  Movement) sends only the camera's move, the action and the ending, without the words that `pipeline.render_one_scene` adds otherwise. LTX-2 makes
  things up when it is told little: it gets the action first and the whole description after it. An empty `action` is as before, so older films stay as
  they are. When the description changes and the action does not, `acted` keeps the description it was written for, and the action is not used until it
  is changed, confirmed (`fits`), or the description comes back. `SLATE_MOTION_WORDS=0` is the old way; `tools/compare_motion.py` makes both with the same seeds.
  `animate.films` picks the model for a scene's camera move: with Automatic, a move up into the air goes to LTX-2 when it is there and the
  picture is wide. `motion.begins` gives the first picture the shot and angle such a move needs (wide; down begins high up), unless a closer shot was chosen. `film.filmed` tells the page who films a scene and why.
- **props.py**: whether the things in a scene stay the same while somebody handles them. The vision model notes each thing (open or closed, colour) in three pictures
  of the clip, each alone; code decides what is a change: open or closed only once and only when the words say so, the colour never (one clean change that all three pictures agree on; dark colours count as one, so do pale ones). `film.check` then
  counts the take as weak, and animates it again from the same picture when that was good.
- **reviewer.py**: scores a frame against its description (`verify_scene`) and decides about retries (`improve`). `describe` puts a picture into words.
  `notes` says who and what is in a picture, and `compare` finds in the notes of all scenes who has to look the same and where they do not. The
  model sees one picture at a time and only describes; whether a difference counts is decided in code (`_apart`), because the model calls the same
  bee in warm light another bee. `film.same` runs it after a render of two scenes or more, keeps the notes of every take, and never redoes a scene by itself.
  `film.one_look` puts what differs into the cast, with a picture from a scene that is right, and marks the other scenes to be made again.
  Ollama vision model, changeable with `SLATE_VLM_*`.
- **film.py**: film projects, see below.
- **solid.py**: 3D models. `make` has TRELLIS.2 make one from a cut-out and closes its surface (`RemeshMesh`). Print on it is garbled then, so `dress` looks for the camera
  that saw the picture (`found`: the model from hundreds of sides, compared by outline and colours), bakes the picture itself onto it from there and turns that side to the
  front. A model that looks like the picture from no side stays as it is. With `clean`, FLUX.2 klein takes the marks off the other three sides. `look` draws the picture for
  the lists and `turn` the turntable video: ComfyUI draws the object alone, light, shadow and what is behind it are added here.
- **stage.py**: where the people of a scene are, in metres, and the camera that sees them, see [The stage](#the-stage).
- **faces.py**: finds faces, measures how much they look like the cast (`who`), makes face close-ups as extra references and
  redraws small faces (`likest`). YuNet and SFace through OpenCV, on the processor; off when they are not installed.
- **finds.py**: what the two sites have for this computer: popular models that fit the card and that Slate can use (`discover`), and newer versions of the installed ones (`newer`, all models of Civitai in one request: it refuses who asks one by one). `here` tells what is on this computer, so that the page can mark or hide it. The site sorts (`models.ORDERS`); the choice of every list is in `LISTED` of `works.js`, kept by the browser. Asked once a day and kept in `found.json`; again when the picture models or the card change.
- **room.py**: deleting models. Every model is a row with its files and what it needs; what goes are the files of the chosen rows that no other row needs. A file that an engine has open is let go first.
- **suits.py**: which version of a model and which of its files suit this computer, and the reason in words. `fit` says whether a file runs on the card, `grade` how it keeps its numbers (name first, then what the site says, then the size), `rank` sorts the files of a version (full quality when it fits, else the compressed kind this card counts with), `pick` chooses among versions: free, for a base model that Slate or the user has, that fits, the newest. It reads and asks nothing, so `test_suits.py` tries it with any card.
- **models.py**: the Models page. Knows the graphics card (the engine, `nvidia-smi`, or the system tells it), marks which model sets suit it (`advise`), finds what is installed, searches Civitai and Hugging Face, downloads (resumable, checked)
  and says what fits this computer's graphics card and memory. A safetensors file says how long it must be: `whole` compares, and a damaged one counts as
  missing everywhere, because ComfyUI would load it without a word. `renew` gets it again. `MODEL_SETS` in `config.py` lists what Slate itself needs.
  The download list is kept in `data/downloads.json` and goes on after a restart; the process that ends lets go of its download first. An entry with `how` is not a model:
  `GET[how]` gets it. An API key is checked when it is saved; downloads that failed for want of one (`needs`) then start again.
- **help.py**: reads `docs/help.md`, the one text behind the guides and "Ask Slate". `answer` gives the writer the parts that fit the question (`matching`, `SENT`) and the part of the open page, so the help can grow; one part holds 3000 characters.
  Every part lists the words people use for it, also in Turkish. For other languages, or when the answer is not in these parts, the writer gives English search words first. It
  takes only an answer, whether the help knew it, and the id of a part from it: the link on the page never comes from the model. While a job runs or
  without a writer, `matching` finds the parts with the same words instead, so a question never takes the graphics card from a render.
- **fresh.py**: updates of Slate itself, with git or, in a copy from a ZIP file, by replacing the files. `/health` says which commit runs (an open page of another version offers to reload) and whether the files are newer.
- **setup.py**: the setup page. What is missing (`needs`: without it no film is made), and getting it through the same
  list: ComfyUI's portable release for this graphics card (elsewhere than on Windows `build_comfy` puts its source, a Python of its own and the right
  PyTorch together, and `renew_comfy` updates that), the writer's model
  through Ollama. Folders go to `data/settings.json`. Slate finds programs only when it starts, so `changed` makes
  `web/studio.py` start it again, once no job and no such download runs.
- **stretch.py**: a sound that lasts longer than its file. `seam` finds two places of it that have the same beat (how much louder five ranges of pitch get, compared with itself) and repeats what is between them;
  without a beat it crosses over from the end to the beginning. `fit` always starts from the file the sound came with (`base` in the film), so that no change is made on top of another.
- **titles.py**: captions, opening title, words on a clip, logo and end card, drawn by libass in one last pass after enlarging, so the letters
  are sharp in every size. `film.mix` keeps what is said when in the manifest (`said`), with the time of each word from `captions.py`; without them they are
  estimated from the length of the words. In an upright film `SAFE` keeps captions out of what the apps cover (`ZONES` in `captions.js`; `test_captions.py` compares the two). The pictures in the Text panel (`/film/{fid}/text/{part}.jpg`) come from the same code. The fonts in
  `fonts/` are under the SIL Open Font License; for other scripts libass takes a font of the system.
- **export.py**: `POST /film/{id}/export`, only for a film that is up to date; nothing is rendered again. One order can name
  several platforms; a film keeps one version for each (`exports`) until it is mixed again. The timing is the film's own: `film.lay`, `film.join` and `film.tracks` do the work for `film.mix` too.
  - `editor`: a zip with the whole takes on the first video track, where the timeline leaves out what is trimmed; matched colours are in the pictures. Transitions, fades and the end card are cut out of the joined
    film and lie on the second track, because a take that is not trimmed has no pictures left after its end to blend with. The timeline is
    Final Cut Pro 7 XML (`film.xml`). `test_export.py` plays it back and compares every picture with the film.
  - a key of `PLATFORMS` (`config.py`: frame and length limits): the takes are cropped to the faces or put on a blurred copy
    of themselves, joined again, and `titles.finish` draws the text for the new frame.
  - `review` (**review.py**): `review.html` with a small copy of the film and the fonts inside, one file without a server. The client's
    answer is plain text, and `read` also understands an e-mail with times in it. `<id>_post.json` keeps the notes, the answer and
    what was sent (the spans of the scenes as they were then), so a note finds its scene after the film has changed.
- **backup.py**: what is kept for every film (library, brands, presets, names, workflows) as one `.slatebackup` file, a zip with `kept.json` and the
  pictures and voices. Ids stay the same, because films, posters and presets refer to them. Bringing it back only adds what is missing or damaged; every field is read anew, and all
  files are written beside the data first, so that a damaged backup changes nothing. Keys, folders and models stay out.
- **filmfile.py**: a film as a copy, or as one `.slate` file: a zip with the manifest (`film.json`) and the film's files. Every file name begins with
  the film's id, so with a new id in the names and the manifest the film stays finished. A `.slate` file may come from a stranger: only flat names with known
  endings are unpacked, text that is not the user's own words may hold no sign that means something in a page or a path (`checked`; a new manifest field
  with free text belongs in `WORDS`), and `film.edit` puts every setting in its bounds. Raise `KNOWN` when an older Slate Studio could not work with new files.
  `POST /film/{fid}/copy` with `lang` is a job: `writer.translate` gives every line the room its take has, so most takes stay.
- **dub.py**: a video in another language, see [Dubbing](#dubbing). `split.py` takes the voices out of a sound; ComfyUI's Python runs it.
- **enhance.py**: breaths, pauses, filler words, repeats and broken starts in a video of the user's own. `find` gives findings (`{id, kind, from, to, words, sure, why}`) and changes
  nothing; `cut` makes the clip into several clips of the same file (`film.twin`), so that everything can be pulled out again. Breaths and pauses come from the sound alone, by how loud and how
  noise-like it is against this speaker's own voice; words come from whisper (`dub.listen`), whose times are too rough to cut by, so every cut is moved to the quiet around it. `film.tracks` crosses
  the sound over 20 ms where a recording jumps, and a scene's `closer` hides the jump in the picture. shortcut: the limits were set on made recordings (`test_enhance.py`), not on many real voices.
- **improve.py**: better sound and picture for a video of the user's own, with findings of the same kind (`{id, kind, part, how_bad, sure, why, settings}`). `measure` changes nothing; `apply` makes a new
  take with files of its own and `better: {of: {source, sound}, kinds, strength}`. It always starts from the user's file, never from a copy, and does every piece of the same recording together. No kinds: the way
  back. Sound: `sift` learns the noise where nobody speaks and takes noise, late echo and sharp S out in one pass; ffmpeg does hum, clipping and loudness; a very noisy voice goes through `dub.separate`
  when that model is there. Picture: ffmpeg, vid.stab when the build has it, SeedVR2 for detail. shortcut: the limits were set on made recordings (`test_improve.py`), not on many real ones.
- **captions.py**: when each word is said. whisper (`dub.listen`) hears a recording of the film once (`words` in the scene's `narr`), all new ones in one go; `align` puts its times on the words that are known, and
  gives up when less than half of them were heard, so that `titles.timed` guesses. Rests are taken out with `enhance.hear` (`mend`). For the user's own videos (`/render` `hear`) the words come from it too: `heard` of
  the film, by the sound as it was brought, so every clip cut from it, slowed down or improved shares them. `GET` and `POST /film/{fid}/heard/{scene}` read and correct them.
  shortcut: measured with one English voice, not yet with other languages or songs; look at those, and at two people at once, when somebody complains.
- **flow.py**: the user's own ComfyUI workflows, one `data/flows/<id>.json` each. `fields()` makes the form from ComfyUI's own description of every node
  (`/object_info`): inputs that come from another node are left out, and words, files, models and sizes stand first (`main`). `fill()` puts the values in, checked
  against that description, with a new seed and output names of our own (`slate_flow…`, so `engines.tidy` finds them). Each file of a run becomes a work of its own;
  its note has `asked: {flow, values}`. shortcut: it reads the API format only; the editor's own format would need ComfyUI's page to convert it.
  `inside()` refuses a workflow whose fields lead out of ComfyUI's folders: it is a stranger's file. It is asked when one is read and again before every run.
- **rig.py**: such a workflow as a picture or video model. `find()` follows the links to tell which field is the words, the first and last picture, the width, height and length; the user corrects it.
  `filled()` puts a scene in: the shape of the film at the number of pixels the workflow came with, frames in the steps its node takes, never more than its own length, and without the
  pictures that nobody gives (`spare`). `trial()` runs it once in the job queue and measures the result. What works is kept as `use` in the workflow's file; one from a backup has to be tried again.
  Then it is a model called `flow:<id>` for `pipeline.picture` and `pipeline.render_one_scene`, in a film's settings or in one scene (`imgmodel`, `vidmodel`; "" is as in the film). It is never in
  `draw.usable()` or `animate.usable()`, so Auto and the writer cannot choose it. `film.workflows_ready()` asks ComfyUI about all that a job needs, as the first step of that job.
  A style add-on goes into a second loader behind the one in the workflow. `rig.loras()` adds those that only a workflow can use to `pipeline.loras()` (`only`); what goes together is told by `family`, for a kind
  that Slate does not know the name of its base model. `suits.unused()` says with `flow` which kinds the Models page sends to the workflow page.
- **looks.py**: other looks of a person in the library, always drawn from the base picture. `draw` tries up to three times: the close-up of the face joins in when it was somebody else,
  stronger words when nothing changed (`STILL`, measured in a trial). `library.mark` says what the page tells about it.
  Places and things have them too (`view`): the light of a place comes from its picture, another side is made up once (`made`), and the light of that side is drawn from it (`after`). `sight` knows whether a place is a room (rain then stays behind the panes) and what stands on its other side: the writer looks at the
  picture once (`reviewer.place`), and the answer stays with the entry until it has another picture. `turned` looks at a thing on
  its 3D model, kept as `small/<picture>.glb`, a cache like the small pictures. A place has a sound (`ambience`, `pipeline.looped`): `film.air` finds it for a scene, and `film.tracks` lays one recording under all scenes there.
  In a film a member has copies (`library.dress`) and a scene says who wears what (`wears`). `film.members` hands out the member as the scene shows it (`dressed`),
  so drawing, words, face check and stage follow by themselves; `film.acted` adds how somebody speaks who looks like that. `planner.who_wears` asks the writer after the storyboard who looks how in which scene, and offers only looks that are still the person.
- **library.py** (what it grows into: [library.md](library.md)): people, places, things and voices for every film, one folder each in `data/library/`, shaped like cast
  members. A film gets copies (`to_film`), so the library can change without changing a film. `lib:<id>` is a voice id
  wherever a voice can be chosen, except in a film's manifest.
  `image`, `look` and `sample` are the base. `looks`, `pictures`, `samples` (with files in `more/`, which older versions leave alone), `facts` and `tags`
  come on top; no page writes `pictures` and `samples` yet. `facts` make the `look` that films read; a look written by a film wins over them (`get`). `small/` is a cache.
  A new film can start with some of them (`cast`): `planner` tells the writer their names, puts them first in the cast, so nothing the writer
  says of them counts, and adds them to every scene whose words name them.
- **webpage.py**: what a page on the internet says about a product, for the brief of an ad (`read`), and whose page it is, for a brand (`owner`). The page is a stranger's: only addresses that were
  checked to be on the internet are connected to, also after a redirect and for pictures, and everything has a limit in size and time. shortcut: it does not run the
  page's scripts, so a shop that builds its pages in the browser gives nothing.
- **screenplay.py**: a finished script divided into scenes and lines: a screenplay, names with colons, a table with picture and sound, or plain
  text for a narrator. No model takes part, so every word stays as it was written. `planner.plan_script` asks the writer
  only for what is seen, the people and the mood, and puts the lines back itself. `parts` divides a script that is too long for one film; the
  page keeps the parts in localStorage (`LONG` in script.js) until each is written.
- **scriptfile.py**: the text of a script in a file, in the form screenplay.py reads: PDF, Word, Final Draft. pypdf gives a PDF page as lines with spaces, so that things stand
  where they stood; from these come the columns of a table, two people who speak at once, and which lines were only wrapped, and page and scene numbers and (MORE) go away.
  shortcut: a scanned PDF has no words and is refused, a table without a head is read as running text, and .doc and .rtf have to be saved as something else.
- **brands.py**: a logo, colours, a lettering, a line, a voice, a kind of music and what the writer should know (`about`) under a name, one folder each in `data/brands/`. `on_film` and `on_poster` put it on and copy
  everything, so changing a brand never changes a film; `of` in the logo and the narrator of a film marks what a brand brought, and goes with it. The samples on its page are drawn by the same code as the films and posters. `planner.for_brand` puts the name and `about` above the brief, and `planner.tongue` finds the language of the brief first, because a local model would take that of the background; a film keeps both, so `writer.py` has them too.
- **presets.py**: the look and settings of a film under a name, all in `data/presets.json`. What belongs to one film is left out
  (`MINE`; also its synopsis, scenes, cast, uploaded song and logo). A narrator's voice is kept as an entry of the library.
- **api.py**: the public API under `/api/v1` ([api.md](api.md)), and `Gate`, the first middleware, which decides who gets in. The API
  makes nothing itself: it calls the same functions of `web/` as the pages. A job is described from `JOBS`, and
  after a restart from the files in `outputs/`. By default the server listens on 127.0.0.1 and `Gate` only checks the Host. With `api_open` or `phones_open`
  in `data/settings.json` it listens on the network (`setup.listens`). Whatever is not plainly this computer (another peer address, another Host, a
  forwarding header) then gets `/api/v1` with a valid key, or the pages with the cookie of a connected device; the rest is refused before the body is read. `setup.py` keeps both kinds of keys as hashes, in two lists.
- **phones.py**: connecting a device. The Setup page draws a QR code (OpenCV makes it) with an address and a code that works once, for ten minutes; `pair.html` sends the code and gets the cookie. A device without a camera types a short one, which five wrong tries end, from wherever they come.
  `is_delete` names what a device may do only when it is marked `own`; `Gate` asks for each request. `ours` puts network cards before virtual ones and VPNs. `SLATE_HOST` (for example `0.0.0.0`) is for a server without a screen: it listens there, and the log says a code.
  `home_only` names what a connected device may not do, because nothing is encrypted on the way: setup, updates, shutting down, keys. In the pages `FAR` hides the same things. It covers a site that points its own name at this computer too: a browser sends the cookie only to the address that set it.
- **mcp.py**: the same API as tools for AI assistants, at `/api/v1/mcp`. A tool is a model and a function of `api.py`, so a new field or kind of
  job shows up by itself. It is stateless and written by hand, because it needs only a few messages of the protocol: `modern()` tells the version of
  2026-07-28 from the ones before it. shortcut: it answers with plain JSON, not with a stream; use a stream when assistants shall see the progress.
- **Low memory**: `watch_memory` in `web/jobs.py` looks at the free memory every second while a job runs. When less than `MIN_FREE_RAM` is
  left, `comfy_run` interrupts its graph, lets ComfyUI give everything back and runs the same graph once more, so every kind of job
  profits. When that does not help, or no graph is running, the job stops and says which programs use the memory.
- **place.py**: where the films are: `outputs/` with `deleted/` beside it, in `backend/` or in a folder that the user chose (`films` in the settings; `config.OUTDIR` is read once, so a new folder counts from the next start on). `move` copies while Slate runs, `finish` copies what has changed since when the server has ended, and only then the setting changes: whatever goes wrong before, the old folder still counts and `undo` takes the copy away. The old copy stays until the user deletes it. When the disk is not there, `config.AWAY` holds the folder, `OUTDIR` is an empty one in `data/`, and `server.py` refuses everything that could write a film; when it is back, Slate starts again by itself.
- **series.py**: a project whose episodes have the same cast, in `DATA/series.json`. `cast` reads who is in it from the episodes, and how each person looks from the last scene that shows them, unless the
  user said otherwise since. `keep` puts people that only an episode knows into the library, `begin` dresses a new episode. An ad, or a version of an episode, is none.
  `tell` lets the writer sum up each episode, never over the user's words; `writers` gives a new episode at most 400 words of it and the cast as it looks now. The film's own synopsis does not hold them.
  `library.newer` compares a film's copies with the library (`base`, and `of` of looks and sounds); `take_newer` and `leave_newer` do what the user decides.
- **trash.py**: what the user deletes moves to `deleted/<id>/` beside `outputs/`, all of its files or none, and is gone for good after 30 days. What is kept (library, brands, presets, workflows) goes there too: the name of the note in the folder says what it was, and its own module brings it back. **stars.py**: the ids of the favourites. **projects.py**: which project each id belongs to; a project is only a name. The page puts in what is new (`gather` in works.js, called wherever something is ordered); a copy, a poster of a film and a turntable follow their original (`projects.follow`).
- **awake.py**: `awake(why)` keeps the computer from going to sleep by itself; the job queue and the downloads hold it while they work.
- **report.py**: `data/slate.log`, which gets what Slate prints (without the page's own requests); `say()`, for the few lines that the user sees in Slate's window; and the report of a problem, without keys and the user's name.
- **server.py**: the start of the program. A small process stays and runs the real one (`--served`), again when that ends with `AGAIN`: an update, a changed folder or address. `claim` takes the port before any engine starts: when Slate has it already, this one ends; when another program has it, it says which one and waits. `SLATE_PORT` chooses another port than 7860, for the start scripts too (`setup.PORT`); `alone` locks `data/slate.lock`, so that two ports do not make two Slates of one folder. It puts the app together: the pages, a middleware that refuses cross-site requests, `Gate`, and the routers.
- **web/**: HTTP only, one module with its own `router` per kind of work: `quick`, `films`, `dubs`, `logos`, `posters`, `packages` (everything of a film in one zip), `objects` (3D), `flows`,
  `stages`, `kept` (library, brands, presets, names), `files` (what was made, and deleting it), `store` (models and options) and `studio` (setup, updates,
  engines, health, help). `jobs.py` has the queue with its one GPU lock (a job with `beside=True` only writes and does not wait for it), and `told` turns what a system or a library says into a sentence for the user; `common.py` what several of them need (files that come in, errors in
  words). A new kind of work gets a module here and its place in the list in `server.py`. Nothing in `web/` imports `server.py`, which runs as `__main__`.

## Film projects
Each film is one manifest, `outputs/<id>.job.json`. It is the only source of truth, so nothing depends on the server's
memory.

- **Edit**: the UI sends the whole storyboard (`POST /film/{id}`); a removed scene stays on disk, so undo can bring it
  back. When the words of a rendered scene, the look and the format come back too, its take and picture are valid again
  (`taken_back`). What the server changes itself (a file, a voice, a brand, a render) answers with `was`, a name for the film before it;
  `POST /film/{id}/back` goes there and keeps what was rendered since. The page has both kinds in one undo list. These names are gone after a restart.
- **Interrupted**: a job notes in the manifest what it is (`began`, see `film.begin`), and every end that the user is told about, done, stopped or failed, takes the
  note away (`film.ended`). A note without a running job is a crash or a power cut: `film.interrupted` says where it was and which request goes on, and the page offers that. Nothing starts by itself.
- **Two windows on one film**: every view of a film has a `rev` (`film.mark`), and an edit says from which one it started. When the film
  was changed since then the answer is 409, and the page shows the newest and offers its own as an undo step (`catchUp` in app.js, also called when
  the window comes to the front). An edit without `rev` is taken as it is. Lists, logos and posters are read again then too (`repaint` in trash.js).
- **Writer** (`POST /film/{id}/rewrite`): a job that answers what would be different. The UI puts that into the film as one edit,
  so undo, saving and *stale* need nothing extra, and what the user changed while the writer worked stays.
- **Cast**: people, places and things that come back. Each has one picture, drawn or uploaded, and a person can have a
  voice. A scene lists who is in it, and its picture is drawn from theirs with an edit model (FLUX.2 klein) and checked for likeness (`faces.py`).
- **Conversations**: a scene has one line (`speaker`, `narration`, `how`) and up to seven `replies` with the same fields. `film.turns()` gives them as
  scenes with one line each, so the voice code knows only single lines. Each line keeps its own recording in `narr.parts`; the scene's sound is these
  joined with a short pause, and mixing, trimming and export see it as one voice. Captions come per line. Lips stand still until a video model
  is known to keep the speakers apart (#114).
- **Direction**: shot, angle, lens, light, positions, camera move, the picture a scene ends on, and how it begins. An
  empty value leaves the choice to the model.
- **The look of the film** (`finish`): `finish.py` holds the looks as numbers. `graph` makes ffmpeg's filters of them (tone and colour in 10 bits, glow, darker
  corners, grain last), which `pipeline.concat_clips` puts over the joined film, before fades and text; `shown` gives the page the same tables, and `finish.js`
  hangs them up as SVG filters, so the quick preview has the look at once, without glow and grain. The writer picks one from the style, else `suits` does by its words; `natural` when nothing
  asks for another, `none` for drawn styles, for films cut from the user's own files and for films from before.
- **Encoding**: every step on the way to the film is nearly without loss (`finish.encode(False)`, CRF 10), and only the last one is encoded for people (CRF 17). `mix`
  knows which one that is: the join, or the pass that draws the text or enlarges. `SLATE_FINISH=0` gives back the old encoding and matching, without looks; `tools/compare_finish.py` joins clips both ways.
- **Matching colours** (`match`, on in new films, off in older ones): `grade.py` measures every take and gives it one gain for red, green and blue
  from its first to its last frame, so nothing flickers. A take moves towards the average of the film, in which takes count less the more they differ
  from it (`NEAR`, `TINT`), and not at all when both scenes name a light and it is not the same one. So accidental differences get smaller, and a
  night beside a dawn stays a night. Scenes that go on from the one before share one gain. `match_by` is the strength.
  Green never rises much above red (`GREEN`), so skin does not turn green. With `match_tone` (on in new films) black and contrast move towards the
  others too, by the same for all three colours, so that no colour changes with them.
- **Trim**: `trim` on a take is the seconds left out at its start and end, in whole frames; the clip stays whole. The mix
  applies it (picture, moving lips, captions, effects), so it needs no render. A scene that continues a trimmed one starts
  from the last frame that is shown; its take remembers which (`follows_cut`), and `jumps` says when that is no longer true.
- **Photos**: a scene with `photo` and an own picture needs no video model. Its take is the picture for `seconds` (0.5 to 60), still or with a camera move
  (`glides` in `/options`). Off, the same picture goes to the video model.
- **Edit** (`mode` "edit"): a film whose scenes are the user's own files. It has no writer, and `film.EDIT` holds its settings: models off, 1080p, 30 fps.
  Everything else is the same film: captions, titles, music, export. Splitting and copying send a new scene with `like`, the id of the one it is
  made from: `film.twin` gives it the same take with a trim of its own, and a copy of the voice file, because a new recording removes the old one.
  Own files are used in their original size when the film is saved larger than its scenes (`lines` on a take).
- **Speech**: a scene is spoken by the narrator or by someone from the cast. With `lips` the mouth follows the
  recording (LTX-2). Its prompt names only the people: words for things that are not in the picture make LTX-2 cut away.
  It also closes the mouth when it moves the camera, so it always films standing still, and `pipeline.glide` makes the
  move (`TALK_MOVES`) on the finished picture. Somebody tiny in a wide view makes it cut to a face of its own; `talk`
  notices (`Wandered`), and the film then uses a clip without moving lips.
- **Takes**: every render of a scene is kept, and `take` says which one is in the film. Changing the picture, camera,
  length or look of a rendered scene marks it *stale*.
- **Disk**: `need` says roughly how many bytes a render writes; `POST /film/{id}/render` answers 507 when they do not fit and 1 GB would not stay free. `DENSE` was measured with
  x264 on a generated film. `unused` finds what the film does not show: other takes, removed scenes, `_large`/`_1080`/`_2160` clips it is not made from. A file goes only when nothing that stays
  names it (`shows`). `DELETE /film/{id}/unused` deletes it for good and ends undo for the film; `number` never gives a new take the file name of a deleted one.
- **Status** is derived, never stored. `signature` lists what the finished file depends on; if it differs from the one
  saved with the file, the film is out of date.
- **Render** (`POST /film/{id}/render`) brings the film up to date and redoes only stale scenes. Work is done in stages
  (narration, cast, pictures, motion, checks, effects, music, mix), because every change of engine reloads gigabytes.
  `estimate` says how long the rest takes. `what` is one of:
  - `film`: everything that is stale, then the mix
  - `stills`: preview pictures only
  - `take`, `animate`, `image`: one scene with a new picture, with the same picture, or only a new picture
  - `rest`: one scene and those that continue its shot
  - `voice`, `sound`, `cast`, `end`, `score`: one spoken line, one scene's sound effects, one cast picture, one last picture, or another version of the music
  - `retouch`: change a picture with words; the rest of it stays
  - `speed`, `fit`: an uploaded clip faster or slower (0.25 to 8 times), or placed in the frame another way. Both are new takes cut from its `source`
- **Checking**: a new start picture is checked and redrawn before it is animated, then the clip is checked. A picture
  the user has already seen (previewed or uploaded) is never replaced.
- **Continuous shots**: a take records which clip it follows (`follows`). A scene made again between two that stay starts from the
  last frame of the one before and arrives at the first picture of the one after; the take records that one in `leads`. The video model
  takes a last picture only in clips without moving lips and without a led movement, and an ending the user has changed since goes
  first. In these cases the join is *broken* and the UI offers a repair: the scenes after it (`rest`), or the one before.
  The sway of a hand-held camera grows out of a joined picture and dies away towards one (`pipeline.handheld`).
- **Changing a video** (`change`, Bernini-R): the scene's clip and the words go in, with pictures of cast members if chosen, and a
  new take comes out; the old take stays. The clip is worked on at 16 pictures per second and about 832x480, then brought back to
  its own size, speed and length. Longer clips are changed in pieces: each piece gets the last picture of the one before as an
  extra reference, a seed of its own, and has its colours matched to it. With one seed for all pieces the colours grew stronger in every piece.
- **Fine detail**: with it, every take in the film is drawn again at 1080 lines (`detail`, SeedVR2) before the scenes are joined,
  and kept as `<clip>_large.mp4`. So another text, transition or volume does not draw anything again. 4K is that picture, enlarged.
  Long clips are drawn in pieces of about 49 frames, because all frames of a piece are in memory at once.
- **Sound effects**: made once from what is heard in a scene (`sound`, or its picture's description), so they do not follow the
  action to the moment. A new take keeps them while the words are the same and they are long enough.
  Another version keeps the ones before it (`noises` of the scene, the last `VERSIONS` made from the same words). The view offers those that are
  long enough (`effect.versions`; `effect.from`: the scene they were made for), and an edit with `noise` in that scene puts one back into the film.
  The sound goes on where the picture does (`goes_on`: the scene continues, or both are parts of one split clip). Scenes in a row that go on and
  sound the same share one recording (`shares_sound`), up to a minute long, made for the first of them; `recordings` says which one a scene has and
  where in it the scene begins, and nothing of that is stored. Other words: the old sound goes on under the new one and they cross with equal power
  (`CROSS`, never longer than half a scene or than what is left of the recording; an uploaded video has only what was trimmed off its end). A cut
  keeps a fade of 40 ms (`SOFT`), so that it does not click. `film.tracks` lays this out for the mix and the zip, `around` in `rough.js` for the
  quick preview. A film from before keeps its recordings and its file. If it has sound that goes on, it counts as changed until it is mixed
  again; nothing is drawn for that. A film with cuts only stays finished.
- **Narration**: recorded once per text, language and voice. A narrator nobody chose gets a voice made for the film (`film.tell`): `settings.manner`, how the film is told, describes it, and it says the
  film's first lines (or a longer sentence, `SAMPLE`), because a voice copied from one word has no melody. It is kept in `tellers`, with the tone and language it was `made` for, so undo finds it. The
  writer proposes `manner`. A chosen or recorded voice is copied without any direction: that sounded better. A film from before goes on like its first recording (`voice_key` is "").
  The writer says for each line of a character `how` it sounds: the state of the body and the feeling
  (`VOICE_HOW` in config.py has a direction for each word that was tried). A narrator has one only where the story turns, in other words than those; `planner.normalize_plan` drops them all when more than a third of the lines have one.
- **One breath**: the narrator's lines that follow each other are asked for together, up to `BREATH` letters, and cut at the rests between them (`film.breaths`, `P.g_lines`). A changed line is said with the ones
  beside it, which keep their recordings. When a line's end cannot be told, `g_lines` gives None and each line is said alone; so it is with an effect on the voice, which fills the rests.
- **Versions of a line**: a line said again keeps the recordings before it (`voices` of the scene: single lines, the last `VERSIONS` of each `narr_key`). `/render` `voice` with `text` says one line of a
  conversation again, by its number. The view offers what fits the take (`line.versions`, one list per line), and an edit with `spoken` (one file name per line) puts them into the film; no picture is made for it.
- **Rests**: `P.rests` puts the rests of a recording beside the marks in the text. `breathe` brings each to the length its mark asks for (`rest`), and leaves it alone when it is already between the shortest and the
  longest. A long rest without a mark is a reason for another take. Not for acted lines, and not for dubs, which have times of their own.
  A line with a `how` is Drama 3's when it is installed: `script()` writes the sounds of the body into it (`ACTING` in config.py), so
  it sobs, pants and shouts. The narrator is read by VoxCPM2, or by ZONOS3-Mini for who picks it (`settings.reader`). Only `g_voice` knows which engine that is, so another one takes its place there: the rests, the one breath and the made voice work with any; a character's calm line is ZONOS3-Mini's when it is installed, which speaks clearer but does not act. Both
  only copy a voice: VoxCPM2 makes it up, and says what they are not there for. All calm lines of a film are recorded first, so the
  models change once, and other lines copy the calm voice, never the sobs. Drama 3 needs llama.cpp's CUDA build to be fast (`setup.fast()`). Dubbing stays with VoxCPM2, because ZONOS3-Mini gets slow and unclear with a voice
  that spoke another language. `spoken.py` writes Turkish numbers as words, which both models misread, and names as they sound: the list in `data/names.json` counts for every
  film, voice and dub, because `P.g_voice` asks it. Subtitles keep the name as written. `film.narr_key` and `dub.said_as` hold the respelled line only when it differs, so a new name
  makes the lines it stands in count as not spoken yet, and no others.
- **The natural voice**: FireRedTTS3, once installed, reads the narrator and every calm line of a character. It needs a recording to copy *and its words*: `film.words_in` knows them for lines
  of the film and for a made narrator (`tellers[].said`), not for a recording that the user brought; that one goes on with VoxCPM2 or ZONOS3-Mini. `natural.py` loads the makers' code as it is and sets three things from outside:
  sdpa in place of flash_attn, the language model in bfloat16, and no word tables in the codec (1.6 GB that speech never reads). Where torchaudio is missing it stands in for the two functions that are used.
  On an RTX card with 16 GB a passage took about 2.2 times its length, and the model 8 GB. It sometimes goes on as another person: `P._say` compares how high each take speaks (`P.height`) with the recording, takes up to four, and keeps the nearest.
- **Uploads** (`POST /film/{id}/upload`): `use` says what the file is for.
  - `picture`: a picture becomes the scene's start picture. A video becomes a take with a `source`; it is never scored
    or redone, and is refitted from its source when the format or the narration changes. Without `scene`, a new scene
    is added.
  - `recording`: replaces the scene's narration.
  - `sound`: a piece of sound that lies at any second of the film (`at`). The film keeps them in `sounds`, with place, trim, volume, fade, and whether
    somebody speaks in it; `lay_sounds` puts them into the mix.
  - `music`: the film's music, looped or cut to length. With `remix` above 0, the music model reworks it.
  - `voice`: the sample a voice is copied from, the narrator's or a cast member's.
  - `cast`, `end`: your own picture of a cast member, or of how a scene ends.
- **In the frame**: what has another shape than the film fills the frame, or is seen whole before a blurred copy of itself (`fit`). Left to itself, the
  Edit room does the second when the shapes differ by more than half.
- `migrate` reads films made before this format.

## The stage
Seven folders of `examples/` say how a scene is filmed: cameras, angles, shots, lenses, lights, looks and transitions. The eighth,
`poses/`, says what the people in it do: `standing`, `sitting`, `ground`, `moving`, `gestures`, `fighting`, `things` (a table, a car) and `actions`.
A pose is one JSON file and the picture `python backend/stage.py` draws of it:

```json
{"name": "kneel", "words": "kneels on one knee", "lthigh": [0.12, -0.1, 1], "lshin": [0, -1, 0], "spine": [0, 1, 0.1], "tags": ["propose", "fix"]}
```

A limb is a direction as the person feels it: to their left, up, ahead. What a file leaves out hangs down or stands straight, and the bone lengths are in `stage.py`
(`BONES`, for 1.75 m, scaled with `tall`), so no pose can stretch an arm, and one file serves every camera and every height. Things have `thing` (width and depth, as shares of the
height) instead; an action has `from` and `to` (two poses) and `path` (metres to their left, metres ahead, degrees turned). A new file in the folder is a new pose, a new folder is a new group; `test_stage.py` checks it.
`head` turns, tilts and bows the head, in degrees: to their left, to their left shoulder, down (`stage.NECK` holds how far a neck goes). Without it the head goes where `gaze` looks; with it only the eyes do, up to 35 degrees away.
`twist` turns the chest and `hips` the hips, in degrees: below zero the left side comes forward. Tags are what people search for, in English and Turkish.
A pose with a `stance` (`orthodox`) also exists the other way round: `stage.mirrored` makes the southpaw from it, words and tags too, so only its preview is a file. `holds` says what was measured on people
(`elbow` of the arm that strikes, both `knees`, percent of the weight on the `front` foot: from, to) and its `source`; `test_stage.py` refuses a pose outside of it.

**Moves.** `choreo.py`: how a body goes from pose to pose, and when. A move is a file, `frontend/examples/moves/<group>/<name>.json`, for one person or for up to four who belong together:

- `name`, `words` (what happens, for the models), `tags`, `source` (where angles and times come from, and which are estimates), and `stance` when the mirrored move exists too, as with poses.
- `roles`: for each person `at` (metres to the left, metres ahead, degrees turned) and `keys`, the moments: `t` in seconds from 0, `moment` (its name) and any of: `pose` (a pose of the stage), `limbs` (what differs from it:
  directions of limbs, `head`, `nod`, `twist`, `hips`), `plant` (`l` or `r`: the foot that carries on the way there and stays where it stands), `go` (metres to the left and ahead), `turn` (degrees), `ease` (`in` faster and faster, `on` faster still after an `in`, `out` slower and slower, `even`; else softly).
  A moment without a `pose` lies on the way between two that have one; `way` says how far on it, 0 to 1, else its second does.
- `blows`: who (`from`, a number in `roles`) hits whom (`to`), `by` which hand, `at` the `face`, the `chin` or the `body`, at which second (`t`), and the `delay` until it is felt.

Between two moments limbs turn, so no arm gets shorter. `choreo.wrong` says in words what keeps a file from being a move; a blow that misses by more than 6 cm is one of these. `choreo.frames` draws a move with the mannequins, `test_choreo.py` checks every file.
A blow is fastest as it lands: the test holds the fist to the speeds measured on boxers. A file is written for two people of 1.75 m. The page does not offer moves yet.

**Two people as they are.** `choreo.fit(move, tall, at, other, apart)` gives the same move for two heights, a place where the blow lands (`choreo.AIMS`: face, chin, temple, stomach, liver, glove), the stance of the one who is hit, and the metres between them; who strikes steps in or out.
What gives, in this order: the distance, the knees as far as was measured, the arm, then deep knees. Up at a taller one the elbow of a straight punch opens first (to 160 degrees at most), then the shoulder turns; a hook and an uppercut keep their elbow. No arm goes steeper than 45 degrees from level, an estimate: beyond it the blow is refused. In opposite stances the other one stands at an angle, so that their feet do not meet. The times stretch until the fist lands as fast as before.
When it does not work the second answer says why, and `choreo.reaches` says where the blow can land instead. The result is a move like any other, with `tall` in its roles.

A scene keeps only this, for up to four people or things, at its beginning (`stage`) and its end (`stage_end`):
`{"id", "who", "pose", "x", "z", "turn", "gaze", "tall"}`. `gaze` is a direction, the camera, or the `id` of somebody else.

**One camera, so nothing contradicts.** Shot, angle, lens and camera move are never put beside a pose as words that may disagree with it:

1. `camera()` makes one camera from them: the shot says how much of a person fits, the angle where it stands, the lens how wide it sees,
   the move where it is at the end (an orbit has gone around, a dolly is nearer).
2. `setting()` puts the bodies in front of that camera, and `picture()` draws them as plain coloured mannequins. A low angle therefore *has*
   a low horizon and large hands. There is no flat skeleton that shows the pose from another side.
3. `words()` describes what this camera sees, from the same numbers: left and right are those of the picture, "from behind" is said
   when the camera is behind them, and who is outside the picture is not mentioned (`visible`).
4. `film.prompt` leaves out what is now decided: the words in "Where everyone is", and angles that say from which side (`stage.ROUND`).

FLUX.2 klein gets the mannequins as image 1 and the pictures of the cast after it, and replaces one by the other. ControlNet models for
Z-Image follow a pose more exactly, but do not know the cast's faces, and klein left the lines of a skeleton in the picture.

**The end.** Wan gets the first and the last picture and films the way between them. With one person the last picture is drawn like the first. With several, klein mixed them up, so
`film.one_by_one` lets it empty the place first, draws everybody who moves alone in it, matches the colours, and puts every part of the picture together from the drawing
of the nearest person; who stays comes from the first picture. A clip in several pieces is told about the end only in its last one,
else it happens twice.

**Changed poses.** Somebody may have `limbs` besides `pose`: the directions that differ from the file, in the same form, and `twist` (degrees the chest is turned against the hips). They come from two places:

- The dots in the picture of the camera. `POST /stage/pull` gets a joint and a point of the picture; `stage.pull` turns the bones so that the joint lies there. An elbow, a knee and the neck
  move around the joint before them, a hand and a foot take the whole arm or leg along. What the picture cannot tell, nearer or farther, has its own buttons.
- A photo. `posed.py` reads it with two small models on the processor (MediaPipe's person and pose models, Apache 2.0) and keeps only the limbs that are in the picture. The photo is not kept.

`stage.held` says in words only what was moved well away from the pose, so the text and the mannequin agree here too.

**What the models are told.** `film.prompt` (and `film.spoken`, when lips move) sends every part through `film.wording`, which puts in what the user wants to say instead: `reworded` on a scene,
`{part: {"text", "of"}}`. An empty `text` leaves the part out; `of` is what it stood in for, so the page can say when that has changed. `film.tells` runs the same functions and collects their parts for
`GET /film/<id>/told/<scene>`, so the page (`gets.js`) cannot show anything else than what is sent. A new part needs its name in `planner.PART`, and in `film.STILL` when the picture is drawn from it.

**Movement from a video.** A scene may have `follow`: a silent copy of the user's video, at most 30 s. `film.led` says whether it counts: not in a photo, and only with SCAIL-2 installed. `pipeline.follow`
then makes the clip instead of the usual video model: SAM 3.1 finds the people in the video and in the first picture, both from left to right, and SCAIL-2 moves the second like the first, in pieces of 81 frames.
The first picture may show another pose; the clip begins in the pose of the video. The video wins over the end pose, the words for the end and the lips. The camera makes only the moves it can make over a finished clip.

Limits: after an orbit the end is told in words only, because the picture model cannot draw a place from its other side. From a photo with several people the largest is read.

## Dubbing
One dub is `outputs/<id>_dub.json` with its files beside it: the uploaded video or recording (a recording is kept as FLAC, so that it has a length and every second is found), the voices alone, a sample of each speaker and one sound per
line. The finished video is `<id>.mp4`, a recording `.wav` or `.mp3`, a work of the library like any other. Two jobs, with the user between them:

1. `analyse`: `split.py` takes the voices out of the sound (Mel-Band RoFormer). sherpa-onnx finds out who speaks when, whisper.cpp writes down
   the words with their times, `lines()` makes lines of both, and the writer translates them (`planner.dub`) with a limit of letters
   for the time each line has.
2. The table: speaker, words, translation and time can be changed. A line without a translation keeps its original voice. `rearrange()` splits a line (the cut goes to the softest moment
   near it), joins, adds and takes out; `before` in the file is what the last of these can be undone to, until anything else changes.
3. `make`: copies each voice from its clearest 10 to 25 seconds, says the lines that are new or changed, and puts them in their place.

A line that is too long uses the pause after it, then the writer shortens it, then it is spoken up to 35% faster; if that is not enough,
the line says so. The user's own words are never shortened.

**What is behind the voices stays.** `lay()` starts from the original sound and changes only the lines that are said anew: there it subtracts the
separated voice, and adds the new one, as loud and from the same side. Every other sample is the original's, so `master_mix` is not used and
a mistake of the separation is heard nowhere else. The picture is not touched.

whisper.cpp, sherpa-onnx and their two small models come with the model set "Dubbing" (`setup.DUB_BUILDS`, `DUB_PARTS`) and run on the
processor. The separation, the writer and the voice need the graphics card one after the other.
On Windows both read names in the system's code page, so they run in the folder of their models and get only plain names (`lent()`); llama.cpp's server takes any path.
`tools/check_letters.py` starts all three in a folder named `Şükrü 日本`; CI runs it when they change.

Limits: singing counts as a voice, so it goes under the dubbed lines. Two people who talk at the same time become separate lines at best.
Somebody who says only a few words gets a voice that is less like theirs. The sound becomes stereo. Lips do not follow the new words.

## Frontend
- `app.js`: the pages `#/` and `#/film/<id>`, saving, undo.
- `timeline.js`: the timeline: its tools, the time scale, dragging, pulling edges, splitting, copying, keys and dropped files. Mouse, pen, finger and keyboard. On a phone three tools stand in front and the others are a list (`moreTools`).
  A transition starts at the cut and never changes how long the film is: under it the clip before goes on with what is trimmed off
  its end, picture and sound (`concat_clips`, `film.tracks`). Sliding a clip over the one before trims that one by as much (`overlap`, `blend`).
- `insert.js`: the + between two clips and at both ends: a scene from a sentence, files, a title, a black moment. A title and a black moment are photos of black, made in the browser.
- `channels.js`: the sound channels under the clips. `blocks()` says what lies where (a line, effects that may run on under several scenes, the music) and whether it is made; the panel of a block makes another version of it alone or takes an earlier one (`spoken`, `noise` and `tune` in what is saved). `muted` and `solo` are only for listening: while one is on, the quick preview plays instead of the finished film.
- `tones.js`: the user's own sounds under the clips: their lane, their settings, moving, trimming and splitting them.
- `stretch.js`: a sound longer than its file or at another speed (`POST /film/{fid}/sound/{sid}`), its fades and the line for how loud, and `carryTones`: when clips change, the sounds
  that begin in a clip stay with its picture. `change`, `upload` and a pulled edge call it; one switch turns it off, kept in the browser.
- `enhance.js`: “Take out breaths and pauses”: what `enhance.py` found, to choose from and to listen to, and the cut (`POST /film/{fid}/enhance`, then `/enhance/cut`).
- `improve.js`: “Improve sound and picture”: what `improve.py` measured, to choose from, how much, and the way back (`POST /film/{fid}/improve`, then `/improve/apply`).
- `captions.js`: “Captions” and “Correct the captions” for the user's own videos, and what TikTok, Reels and Shorts cover of an upright picture, over the viewer and the sample.
- `rough.js`: the play head (`T`), and playing a film before it is rendered: the browser shows the clips, voices and music one after another, with the words
  on a clip and the user's own sounds, and blends them as the film will (`mixed` follows the paces of ffmpeg's xfade). Titles and
  captions come with the render. When the film is up to date, the player shows the finished file, and the play head follows it.
- `trim.js`: the two handles under the player.
- `panels.js`: the settings of the film (look, cast, voice, music, finish, story) and of a scene (picture, movement, sound, text).
- `craft.js`: choosing by example, listening, and the voice dialog.
- `brushes.js`: choosing the picture model and a style add-on, with an example of each. It offers only add-ons that work with the chosen model (`draw.told` says to which family each belongs); the value stays in a hidden `<select>`, so forms, films and presets read it like any field.
- `vector.js`: draws an SVG into a PNG. `api()` does so with every SVG in a form, so the server never reads one; in an `<img>` nothing of it can run or load.
- `writer.js`: asking the writer, and putting its changes into the open film; other openings (`POST /film/{fid}/openings`), each of which becomes a copy (`/copy` with `opening`), and shorter versions (`POST /film/{fid}/shorter`, `/copy` with `shorter`). `writer.shorter` chooses scenes and words; `film.shorten` leaves the other scenes out of the copy; `film.into` trims the takes in the first mix, when the new words are spoken and their real length is known.
- `presets.js`: saving a film's settings, and using them in a new film or, as an edit that can be undone, in the open one.
- `names.js`: how names are said (`/names`), one dialog for films, the Voice room and dubs.
- `pictures.js`: the pictures in the brief of a new film (`POST /film/pictures`, a job: look at each, write, save the film).
- `cast.js`: who and what a new film is about (`DRAFT.cast`, ids of the library), products read from their web pages (`POST /page`), and one ad for each product.
- `script.js`: a finished script in the brief (`DRAFT.exact`): how it is divided into scenes, shown while it is typed (`POST /script`, `/script/file`).
- `export.js`: the Export dialog; what is not the film or a platform is a `fold`. `review.js`: the notes, in the panel Notes, in the scene and as marks above the timeline (`/film/{fid}/notes`). `post.js`: title, text and tags for the place where a film is put online (`POST /film/{fid}/post`), a picture taken out of a video, in the browser, and the poster of a film: `POST /film/{fid}/poster` in `web/posters.py` takes everything from the finished film (`writer.poster` for the words), so that both say the same. The text and the cover are kept in `<id>_post.json` beside the manifest, because a running job saves the manifest as it was. `parcel.js`: everything of a film in one zip; `web/packages.py` finds the versions by `root` in their manifests, which a copy with a name of its own gets. `filmfile.js`: copying a film, saving it as a file and opening one. `print.js`: the storyboard on paper, laid out only while the browser prints.
- `mentions.js`: whom the words of a scene name, also with Turkish endings: they are put into the scene while somebody types. `off` in a scene holds those the user took off.
- `gets.js`: what the models are told about a scene, part by part.
- `stage.js`: placing people: what the camera sees, a plan from above to drag them on, and the poses. The server draws and calculates (`POST /stage`, `/stage/pull`, `/stage/photo`).
- `home.js`: `#/`, the doors to the rooms. `works.js`: `#/work`, everything that was made: filter, order, and one thing done with many (`handful`: the chosen ids, marked in place). `ROOMS` lists the kinds of work: the menu, the doors, the filters
  and the addresses `#/make/<room>` come from it. `USES` says what a file can be used for. The same list serves a result ("Make it move") and the user's own
  file dropped on the page. `workTile()` draws one work in every list; its menu (`#deeds`, `fillActs`) stands outside the page, so that a repaint does not close it. `tilesOf()` draws a list that can be long: 60 tiles at first, more as its end comes near. A name of the user's own
  (`POST /item/{id}/name`) is marked `named` in the note; without one a result is called by the first words of the request, which stays whole in `asked.topic`. `carry()` takes the file to the room and `unpack()` puts it in that room's form; a use with `now` is ordered at once.
- `paint.js`: the brush over a picture, a dialog of its own (`paintOver`), and the buttons that open it. A place that wants it gives the picture and `use`, which puts the result where the old one was.
- `quick.js`: the rooms without a film, `#/make/<room>/<result>`: video, picture, music, voice. Each room keeps what was typed (`LEFT`), several orders can wait
  at once (`going`), and "Reuse settings" fills the form from `asked`, the fields the server kept with the result. Film and ad are in `app.js`.
  "Transparent background" ends in `pipeline.cutout`: BiRefNet and Lucida each find the subject, what either sees stays, and `own_colours` takes the old background out of
  the soft edges. Everywhere else `own_photo` puts white under clear ground, because the models would show the colours hidden there.
- `poster.js`: the poster room's result. `<id>.json` holds the design (words, style, colours, where the picture sits), never a finished picture; `backend/poster.py`
  lays it out anew for each size when it is asked for, so a change shows in all of them. `<id>.png` is the portrait size, for the lists. The further pictures of a post to swipe through are `pages` in the design: `poster.LEAF`
  names what each has of its own, `poster.page` puts one together with what all share. A page has a key, so its own picture (`<id>.<key>.picture.png`) follows it when the order changes.
- `logo.js`: the logo room's result, which stays open for changes. The model draws only the mark; `backend/logo.py` traces it into shapes (vtracer) and sets the
  name in a real font (uharfbuzz), so no letter is ever drawn by a model. `<id>.json` holds the shapes and the layout; each change (`POST /logo/<id>`) writes
  `<id>.svg` and `<id>.png` again. One-colour versions leave a gap where two colours met.
- `brands.js`: `#/brands` and `#/brands/<id>` with what was made with that brand, and `brandChips`, the choice in an open film and an open poster. Changes save themselves, one after another.
- `solid.js`: the 3D room's result, `<id>.glb`, shown by Google's model-viewer (`viewer/`, loaded with the first object). `solid.py` makes it and
  also draws `<id>.view.png`, which stands for it in lists; `yaw` in its note is the side it is first seen from. What goes on into another room is the view on the screen (`solidSeen`).
- `dub.js`: the dubbing room: `#/make/dub` starts one and lists them, `#/make/dub/<id>` is its video and the lines to correct.
- `flow.js`: the workflow room: `#/make/flow` adds and lists them, `#/make/flow/<id>` is the form of one, or a work it made with the settings of that work; `#flowrig` below the form makes it a model (rig.py).
- `looks.js`: the looks of a person, above the form of an entry; kept at once, without its Save button.
- `library.js`: `#/library`, recording a voice, and saving to and adding from the library.
  `models.js`: `#/models`. `freeing.js`: deleting models, one or many (room.py counts the same way). `finds.js`: what fits the card and newer versions, on that page. `accounts.js`: the keys of the two sites, on the Setup page. `setup.js`: `#/setup`, where a new user begins. `place.js`: its part about the folder of the films. `phone.js`: its section about phones and other devices, and what those see instead of the Setup page. `connect.js`: its section about the API, other computers and keys.
- `help.js`: the "?" at the top right of every page. A guide opens by itself once on each page (`slate.guide.seen` in the browser) and frames the parts of
- `search.js`: the search in the menu and on Ctrl+K. It builds one list (`huntAll`) from what the page has, and loads the rest while it is open. A new page, setting or kind of thing that people look for gets a line there; other words for it stand in `TAGS`.
  the page one by one; it covers nothing that must be used, and Esc closes it. The same panel holds "Ask Slate". A new page needs a part in `docs/help.md`
  whose steps end with the selector of a real element: `test_help.py` fails without it.
- `tell.js`: shows on every page what runs and what waits (`jobs` in `/health`), and tells of long jobs that ended (`ended` there), with a notification of the browser when the user allowed it and looks at something else.
  `trash.js`: deleting, Undo and “Recently deleted”. `siftBox` and `sift` in `works.js` are the search field of every shorter list (brands, workflows, presets, the dialogs). `kept.js`: the three dots on what is kept.
- `examples/`: one picture, clip or recording for each word of the vocabulary, made with Slate itself. `test_server.py` fails if a
  word has none.

`paint()` draws what the server derives and `paintFields()`
draws the form, so a refresh during a render never disturbs typing. Edits save themselves. If the server is away, they
wait and are sent when it returns.

## Engines: where this is going
- **ComfyUI stays.** It runs the picture, video, music and effect models and manages their memory. Slate installs
  and starts it.
- **VoiceStudio is gone** (December 2026). Its speech model was not licensed for ads. VoxCPM2 is, and runs in one small program
  that Slate downloads (#42). ZONOS3-Mini runs in the same program (#95).
- **Ollama could be next.** The same `llama-server` can run the writer's model.

## Principle
Planning, checking, media engine, film projects and HTTP are separate modules. A new capability extends the right one;
`web/` only passes requests on.
