# Slate Studio — Roadmap

Authoritative, prioritized plan. Mirrored by the pinned GitHub issue #18.
Feature design docs live beside this file in `docs/`.

## Shipped
- LLM scene planner, swappable backend — Ollama / Magnitude / Claude (#8)
- Narration-driven pacing + audio mastering & ducking (#9)
- Style / character coherence anchor (#10)
- VLM QC verification report — gemma4:12b (#11)
- Plan-first Film UI: editable scene cards + QC display (#12)
- Live per-scene progress + output gallery (#15)
- English UI + selectable narration language (#16)
- Ad / commercial mode (#17) — see [ad-mode.md](ad-mode.md)
- Modularity: `config`/`pipeline`/`server` split + `backend/`+`frontend/` layout (#20, #21) — see [architecture.md](architecture.md)
- Self-correcting QC: auto + manual per-scene regenerate (#13)
- Auto/Analog image-model selection — AI picks by style (#24)
- Resumable films: per-scene checkpoint + resume + retry + interleaved narration (#5)
- `start-slate.bat` supervisor (self-heal, survives reaper) (#26)
- Slate icon + branded desktop shortcut (#27)
- Backend-down detection and clear UI state (#28); QC threshold and retries (#34)
- Film projects: every film stays editable, also after a restart (#29)
- New UI: scene cards, takes, autosave, undo, phone layout (#14); preview pictures and single-scene renders (#33);
  drag to reorder (#39)
- One narrator through the whole film
- Upload your own pictures, videos, music, narration and voice sample (#52)
- Check a scene's picture before animating it (#43)
- Renders in stages: a four-scene film takes 11 minutes instead of 28 on an RTX 5070 Ti (#38, first part)
- Models page: search and download picture models and style add-ons, with what fits this computer (#58)
- Models page: recognises the graphics card of any make, says which models suit it and gets them with one button; video models show their pictures and play (#90)
- Transitions by sliding a clip over its neighbour, 0.2 to 3 seconds, seen and heard in the quick preview; the play head and clips catch at cuts and sounds (#87)
- Redesign: storyboard, layered timeline, render stages with a time estimate for the whole film
- The writer keeps characters out of the style, so they no longer turn up in the wrong scenes
- Cast: people, places and things keep their look in every scene (#31)
- The finished scenes are compared: who or what looks different in one of them is shown side by side, and can be made to match
- Projects: films, pictures, posters, music and voices of one client or campaign together, to open, rename and download as one; what is made for a project goes in by itself
- One search for everything (Ctrl+K): work, projects, library, brands, presets, workflows, pages, settings, help, and the scenes of the open film
- Direction by example: shot, angle, lens, light, look, camera moves, positions, last picture, transitions (#30)
- Characters who speak, each with their own voice, and lips that follow the words
- Voice designer: describe a voice, listen, keep it
- Trim the start and the end of a take without rendering it again (#30)
- Match colours between scenes (#44)
- Clean up intermediate files, and show what the films take on the disk (#49)
- Music: genre, tempo, key, time, lyrics, versions to compare (ACE-Step 1.5); sound mix
- Change a picture with words
- Camera moves that really move the camera (#62)
- 24 (default), 25, 30 and 60 pictures per second
- Faces from photos: a cast member keeps the face of a real person, and every picture is checked against it
- A library of people, places, things and voices for every film; cloned voices are kept there too (#37)
- Speaking scenes keep the speaker in the picture, and the camera still moves
- Captions in five styles and other languages, opening title, logo and end card (#36)
- Export: a film in the shape of a platform, or as clips, sound tracks and a timeline for a video editor (#36, #48)
- Self-checks on every pull request (#50)
- Slate runs ComfyUI itself, SwarmUI is not needed any more; programs and models are found instead of having fixed paths (#60, #1)
- One launcher, `start-slate.bat` (#7), which also brings Python
- A setup page that shows what is missing and gets it: ComfyUI, the models and the writer's model (#2), a first film first or everything
- Voices that may be used in ads: VoxCPM2 in a small engine Slate downloads and runs itself, VoiceStudio is not needed any more (#42, first part; #60)
- Voices in your own words and your own language, three to choose from, and how each line is said: whispering, afraid, tired but relieved
- Voices that follow the story: ill, eating, out of breath, crying; a steady narrator with a clearer model, ZONOS3-Mini; lines that are really acted, with sobs, gasps and shouts: Drama 3 (#95)
- Sound effects that may be used in ads: Stable Audio 3, from what is heard in each scene, with a try-out per scene (#42)
- Ask the writer to change a scene, add one or go through the whole script (#45)
- Enlarging with fine detail: skin, hair and cloth are drawn again for 1080p instead of only made larger (#47)
- Change a finished video with words, or put somebody from the cast in it, for a scene or an uploaded video (#53)
- Presets: the look, format, voice, music style, text and quality settings of a film, for new films or the open one (#32)
- A storyboard from up to 8 of your own pictures and videos, one scene for each (#54)
- Lower music while somebody speaks in an uploaded video (#55)
- Exact position, pose, gaze and action of the people in a scene, at its beginning and its end (#76); arms, legs and upper body moved by hand, the whole pose read from a photo, or the movement taken from a video
- Brands: a logo, colours, lettering, a line, a voice and a kind of music that films, ads and posters share; the colours come from the logo (#80), and name and logo from the company’s own web page
- Updates of Slate Studio itself from the Setup page, with git or from a ZIP file (#108)
- Setup says what Windows itself lacks, makes the shortcuts, and Slate Studio can be shut down from its page; a start script for Linux and macOS, where Setup gets ComfyUI too; every change is installed and started on a clean Windows, Linux and macOS before it is taken
- What was deleted can be brought back for 30 days; a notification when a long job is done; a log that stays, and a problem report to copy
- 3D: an object from words or a photo, to turn around and to download as GLB; the side on the screen goes on into pictures, videos and posters (#79).
  The photo itself is on the front, so that print stays readable, and it can turn round in a video (#107)
- The pages on a phone, a tablet or another computer in the same network, connected with a QR code
- An API for n8n, Make, scripts and other apps, also from other computers with a key — see [api.md](api.md) (#77)
- Dubbing: a video in another language, in the voices of its people, with the sounds behind the voices kept; every line can be corrected (#78).
  Also recordings without a picture, lines to split, join, add and take out, and subtitles in both languages.
  Not yet: lips that follow the new words
- Pages that follow the job: a room for each kind of work, and one page for everything made (#81)
- A render that runs out of memory makes room and goes on, and says which programs use the memory when that does not help
- Versions for several platforms at once, and a copy of a film in another language
- The same in the API and for AI assistants: a film, its versions for platforms and its copy in another language, in one order if you like
- Copy a film, save it as one `.slate` file, and open such a file on another computer
- A backup of the library, brands, presets, names and workflows as one file, and bringing it back
- A file that a power cut damaged is put aside and named; everything else still opens
- People who answer each other in one scene, each in their own voice, with a caption per line (#114, first part)
- Edit: own videos, photos and music on a timeline, without any model; the same timeline for films and ads (#87)
- Tools for Claude, Cursor and other AI assistants (MCP): order, wait, look at the result and go on from it
- Your own ComfyUI workflows as simple forms, on a page of their own and in the API. Not yet: workflows with add-ons, and for a scene of a film
- Edit: sounds at any second, words on a clip, its speed, its volume, and how it sits in the frame (#87)
- Edit: a picture that stands still, taken from under the play head (#87)
- A film or an ad about people, places and products of your library, chosen before the storyboard is written
- An ad from a web page: the product's name, description and picture, read from the shop's page
- One ad for each of several products, from one brief; what is true about a product is kept with it in the library, for every later ad
- A film or an ad from a finished script, word for word: pasted, or from a PDF, Word, Final Draft or text file
- Other openings of a film or an ad to compare: three first scenes to choose from, each a film of its own
- Shorter versions of a finished film or ad, 6 to 60 seconds long, from the scenes it already has
- With the keyboard: past the menu in one step, and into each new page; a page that cannot be read says why and tries again
- Subtitles of a film as files, in any of the languages, without a new mix
- The storyboard on paper or as a PDF, for a client to approve
- A finished film goes out for review as one page that opens without a server or an account; the client's notes come back to the scenes they are about, as a list to tick off
- Title, text and tags for YouTube, TikTok and Instagram, and a cover picture out of the film
- A poster of a finished film or ad from one of its scenes, with words from its script and its logo, lettering and brand
- Posts to swipe through: up to ten pictures in one design, with the words from the writer, as folders of PNG and as a PDF for LinkedIn
- Everything you made can be renamed, downloaded and deleted from one menu in every list, and films can be copied there
- A scene made again between two others starts where the one before ends and ends where the one after starts
- Everything of a finished film in one zip for a client: its versions, subtitles, text, cover and posters
- Models that fit your graphics card are suggested without a search, newer versions of yours are found, and the accounts of the sites are under Setup
- Your own Wan 2.2 video models in films and videos; both halves are found, downloaded and deleted together

## Prioritized backlog
The reasons behind this order are in [needs-analysis.md](needs-analysis.md).

**P1 — a studio for everything (next)**
- #114 Moving lips when several people talk to each other in one scene

**P2 — creative control**
- #46 Compare newer video models with Wan 2.2

**P3 — distribution and upkeep**
- #38 Lower peak memory

## Notes
- The recurring "it broke" was the memory reaper of the development tool killing services, not the pipeline. Start
  Slate with the desktop shortcut or `start-slate.bat`.
