# Slate Studio — Needs and improvements

Written 2026-12-22, updated 2026-12-23. What someone needs to get from an idea to a published film or ad, what Slate covers,
and what is worth building next. Priorities live in [ROADMAP.md](ROADMAP.md).

## Five studios in one

Slate Studio began with films and ads. It is meant to do the work of a film studio, an ad agency, a voice-over and music studio
and a graphics studio, and to be used by other programs as well:

| Studio | Covered | Next |
|---|---|---|
| Film and ads | See the table below; own videos, photos, music and sounds on a timeline, words and speed of a clip, transitions by sliding clips, freeze frames | |
| Voice-over | Voices designed or copied, how a line is said, moving lips, a video in another language with the sounds behind the voices kept | Lips that follow the dubbed words |
| Music | Songs and scores in versions, sound effects | |
| Graphics | Pictures from words or from your own, with people and products that stay the same; pictures without their background; logos with real lettering, as SVG and PNG; posters and social pictures, one design in six sizes, also as a post of up to ten pictures to swipe through; brands (logo, colours, lettering, voice, music, what the writer should know) that films, ads and posters share, made from the company’s web page if you like, with everything made for one in one place | |
| 3D | Objects from a picture or words, as GLB, with the photo itself on the front; turntable videos, and any view of them for a picture, a video or a poster | Several photos of one object, so that no side is made up |
| Other programs | A documented API with keys and callbacks, and the same as tools for AI assistants (MCP), see [api.md](api.md); your own ComfyUI workflows as simple forms | ComfyUI add-ons |

## Where Slate stands

Two open-source projects are close to Slate: **PotionUI** (a multi-user studio with a timeline and a library) and
**Video Producer** (M4-S4), the direct competitor. Both offer more hand controls. Slate's strength is the other end:
one click from a synopsis to a finished film, with a check that redoes weak scenes. New features should keep that
path short and put control behind it, not in front of it.

Both projects are GPL-3.0. Ideas may be taken from them, code may not: Slate is MIT and may be closed later.
SwarmUI is MIT, so its code may be reused with its notice.

Paid platforms show what people expect to control. **Higgsfield** leads with camera presets, light, a character that stays the
same and talking pictures. **LTX Studio** and **Katalist** build a film from a cast, with shot size and angle per
panel. Slate now has these controls too, locally. They all start on *Automatic*, so the short path stays short.

## Why people use it

To have a finished film or ad without learning an editor or a node graph, without paying per clip and without sending
the material to someone else. From that follows what matters most, in this order:

1. **It finishes.** A render never freezes the computer, survives a restart and says honestly how long it takes.
2. **The film tells the story.** The right character in the right scene, and the same face in all of them.
3. **Everything can be changed.** One scene, one line, one sound, without starting over.
4. **It may be used.** For an ad, every model needs a licence that allows it.
5. **It is easy to start.** One installer, no other programs to know about.

## What each stage needs

| Stage | Covered | Missing |
|---|---|---|
| Idea → storyboard | AI writer for films and ads, blank storyboard, edit, reorder, undo, scenes and script rewritten on request, saved presets, a storyboard from your own pictures and videos, or from a finished script without changing a word, other openings to compare, the storyboard on paper or as a PDF | |
| Look | Ready looks or your own words, a cast that keeps its face, shot, angle, lens and light, exact pose, place and gaze of up to four people at the beginning and the end, own picture or video per scene, changing a picture with words, matching colours between scenes, changing a video with words or with somebody from the cast, a pose taken from a photo, a movement taken from a video | |
| Models | Search and download from Civitai and Hugging Face, what suits this graphics card with one button, style add-ons, your own Wan 2.2 video models | Other families of video models and Wan add-ons in films (#46) |
| Motion | Any length, continuous shots, camera moves, a chosen last picture, transitions, 24 to 60 pictures per second, takes, trimming | Newer video models (#46) |
| Checking | Score per scene, automatic redo, keep the best take, the picture is checked before it is animated; people, things and places are compared across the scenes, and what looks different is shown and can be made to match | None known. A check of the joins was measured on 20 real cuts and dropped: no two pictures were too alike, and low likeness of faces came from small or turned faces |
| Voice | 12 languages, a voice made from a description and tried first, saved voices, characters with their own voice and moving lips, own recording or voice sample, how each line is said and how names sound, several people who answer each other in one scene, a licence for commercial use | Moving lips when several people talk in one scene |
| Music and effects | Genre, tempo, key, time and lyrics, versions to compare, your own song, effects from a description that can be tried first, volumes, ducking (also under speech in an uploaded video), loudness | |
| Publishing | 16:9, 9:16, 1:1, 21:9, 1080p and 4K, with detail drawn by AI, subtitles in several languages, end card and logo, export for several platforms at once and for a video editor, a copy of a film in another language, shorter versions of 6 to 60 seconds, title, text, tags, a cover picture and a poster for the post, everything in one zip for a client | |
| Running it | Survives restarts and failures, clear engine status, stop and continue, time estimate, a setup page that installs what is missing, no leftovers on the disk, a film or everything kept as one file for another computer, automatic tests on Windows and Linux | |

## The most important findings

**1. Everything can be used in ads (solved in December 2026, #42).** Slate has an ad mode, so this came first. MMAudio
(effects) and OmniVoice (narration) had non-commercial weights; Stable Audio 3 and VoxCPM2 took their places.

| Model | Used for | Licence | Commercial use |
|---|---|---|---|
| Wan 2.2 I2V 14B | video | Apache-2.0 | yes |
| Z-Image Turbo | pictures | Apache-2.0 | yes |
| FLUX.2 klein 4B | the cast, changing pictures | Apache-2.0 | yes |
| ACE-Step 1.5 (or v1) | music | MIT (v1: Apache-2.0) | yes |
| VoxCPM2 | the narrator, voices from words, dubbing, every line when the next two are missing | Apache-2.0 | yes |
| ZONOS3-Mini | calm lines of characters, and the narrator for who picks it | Apache-2.0 | yes |
| Drama 3 | lines that are acted | Fish Audio Community License | yes, below 500,000 US dollars of revenue a year; not for a voice service for others; name it: "Built with Fish Audio" |
| Stable Audio 3 medium | sound effects | Stability AI community licence | yes, below 1 million US dollars of revenue a year; read it first |
| SeedVR2 3B | fine detail when a film is enlarged | Apache-2.0 | yes |
| Bernini-R | changing a video with words | Apache-2.0 | yes |
| LTX-2 | moving lips, and quick videos for those who choose it | LTX-2 community licence | yes, below 10 million US dollars of revenue a year; read it first |
| Mel-Band RoFormer (Kimberley Jensen) | dubbing: takes the voices out of a sound | MIT | yes |
| Whisper large-v3-turbo (OpenAI), run by whisper.cpp | dubbing: writes down what is said | MIT, both | yes |
| pyannote segmentation 3.0, run by sherpa-onnx | dubbing: when somebody speaks | MIT; sherpa-onnx Apache-2.0 | yes |
| WeSpeaker ResNet34 | dubbing: who speaks | CC BY 4.0 | yes, name the authors |

Sources: the model cards. Not checked: RIFE, the writer and checker
models, and other picture models you select. Flux dev, for example, is non-commercial. This is a reading of the licences, not legal advice.

VoxCPM2 needs 6 to 9 GB of VRAM while it speaks, 3 to 4 seconds per line on an RTX 5070 Ti, and copies a voice from up to 30
seconds of sound. ZONOS3-Mini needs about 5 GB and 2 to 3 seconds. In 27 lines each, Whisper understood 95 % of the words of VoxCPM2 and
97 % of ZONOS3-Mini's; a model that guesses how natural a voice sounds (UTMOS) gave 2.8 and 3.8 of 5. These are guesses of programs, no
listening test. Drama 3 acts: an audio tagger (AudioSet) heard crying, panting or
shouting where VoxCPM2 gave none. It needs 12.5 GB and 5 to 8 seconds per line with llama.cpp's CUDA build, 30 to 50 with Vulkan.

Stable Audio 3 works from words, not from the picture, so a step or a door is not heard at the exact moment it is seen. In
return it hits what was asked for more often: on 7 clips, an audio tagger gave the expected sounds 0.52 (MMAudio 0.39) and
unwanted music or speech 0.01 (0.17), in about 2 seconds per effect instead of 7 to 10. Whether effects fit the action in time was not
measured, and 7 clips are few.

SeedVR2 was compared with Real-ESRGAN on two clips. Real-ESRGAN took 24.5 s and 49.9 s, SeedVR2 57 s and 59.6 s. But skin and beards
looked like plastic with Real-ESRGAN, and its colours moved further from the original. Of SeedVR2 the older 3B weights are used, because the newer ones drew
patterns on a sweater and on water. A 7-second clip at 1080p takes under 4 minutes on an RTX 5070 Ti and up to 27 GB of RAM, everything
else on the computer included. Where two pieces meet, no jump was measured.

Bernini-R was tried on scenes of this studio with an RTX 5070 Ti: a 5-second clip takes 275 to 353 seconds, needs 13 GB of VRAM and
about 30 GB of RAM, everything else included. Winter, night, watercolour and replacing a person all kept the movement.
These are few clips, judged by eye.

Dubbing was tried on two clips made with this studio's own engines, 43 s in Turkish and 51 s in English, each with two speakers and music behind them.
Every word and every speaker was recognised. The dubbed clips were written down again: 91 of 92 and 64 of 66 words were the intended ones.
Between the lines the sound differs from the original by about -55 dB, as much as saving it once more does; behind the new voices by -37 and
-43 dB. On an RTX 5070 Ti the analysis takes 42 to 46 s and the speaking 43 to 49 s, with up to 15.7 GB of VRAM, everything else included.
Not measured: recordings of real people, people who talk at the same time, and other languages. The translation is the weakest part: the writer
sometimes picks the wrong word, which is why every line can be corrected.

**2. Checking the picture first saves the most time (built, #43).** A check takes 9 to 18 seconds; animating a scene takes
minutes. Most failures (a wrong or missing subject) are already visible in the still. Check and redraw the still, and
animate only one that passes.

**3. Consistency was the biggest quality gap (built, #31).** Scenes shared only a text description, so a face changed at
every cut. Now each cast member has one picture, and FLUX.2 klein draws the scenes from it, in 7 to 8 seconds per
picture on an RTX 5070 Ti. The video step did not change.

**4. A newer video model was tested: a choice, not the new standard (December 2026, #46).** Six scenes of 5 seconds from the same first pictures, one try each, on an RTX 5070 Ti:

| | Frame | Time | Memory | What was seen |
|---|---|---|---|---|
| Wan 2.2 | 832×480 | 125 to 167 s | 13.5 to 15.8 GB | Closest to the picture and the words. Weak when somebody walks towards the camera |
| LTX-2, one pass | 832×480 | 38 to 50 s | | Makes things up: water runs out of the side of the kettle, a forest changes |
| LTX-2, two passes | 1280×704 | 60 to 62 s | 15.5 to 15.7 GB | Sharper, and makes up less. Still strays more: somebody turns away first, the camera jumps closer |

Slate's own check cannot tell them apart (98.6 to 99.2 of 100): it looks at one picture, and these faults are in the movement. So Wan 2.2 stays what
Automatic takes, and LTX-2 in two passes can be chosen. MiniMax H3 makes video with sound from reference
pictures, clips and sounds, and ComfyUI runs it, but Slate leaves it out: its licence of August 2, 2026 does not hold in the EU, the UK, the US and South Korea (I.5), its
outputs may not be shown there (V.4), and whoever offers a product with it must bind the users and keep safeguards (V.2, V.5). Look again when the licence changes.

**The camera is where they differ (December 2026).** One scene of 5 seconds at 832×480 on an RTX 5070 Ti, once from a wide first picture and once from a medium shot. One seed each:

| Camera move | Wan 2.2 | LTX-2 |
|---|---|---|
| static | good | good |
| aerial, crane up, from a wide picture | does not climb | very good |
| aerial, crane up, from a medium shot | does not climb | climbs, then comes back to the face; the place and the light change |
| crane down, from a medium shot | does not sink | sinks, from the face to the boots |
| crane down, from a wide picture | does not sink, creeps closer | does not sink, goes closer and high |
| truck left, truck right | holds the place well, moves little to the right | the person walks through the picture, the place changes |
| orbit | holds the place well | the place changes |
| zoom out | hardly moves | the place changes |
| tilt up, from a wide picture | does not happen | goes to the sky and comes back |

So Automatic gives aerial and crane up to LTX-2 when it is installed and the picture is wide, and everything else to Wan. When the scene names no shot, the first picture is drawn wide for these
moves. For crane down the scene says that the camera hardly goes down. What may help is a first and a last picture for such moves. `tools/compare_motion.py moves` tries it again.

**5. Two of the three engines could go, and are gone (December 2026).** SwarmUI only passed work on to ComfyUI, and of
VoiceStudio only the speech model was used. ComfyUI is worth keeping. The reasons and the steps are in #60 and in [architecture.md](architecture.md).

## Not planned

- **User accounts, teams, cloud.** Slate runs on one machine for one person.
- **Everything a professional video editor has.** The timeline is one row of clips, for people who know Movie Maker. Several video tracks, masks and key
  frames belong in a real editor, and the export opens there.
- **A plugin system.** The engines are already replaceable behind `pipeline.py`.
