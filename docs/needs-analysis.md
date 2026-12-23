# Slate Studio — Needs and improvements

Written 2026-12-22, updated 2026-12-23. What someone needs to get from an idea to a published film or ad, what Slate covers,
and what is worth building next. Priorities live in [ROADMAP.md](ROADMAP.md).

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
| Idea → storyboard | AI writer for films and ads, blank storyboard, edit, reorder, undo, scenes and script rewritten on request, saved presets, a storyboard from your own pictures | A storyboard from uploaded videos (#54) |
| Look | Ready looks or your own words, a cast that keeps its face, shot, angle, lens and light, positions, own picture or video per scene, changing a picture with words | Colour match between scenes (#44), restyling an uploaded video (#53) |
| Models | Search and download from Civitai and Hugging Face, advice for this computer, style add-ons | Newer video and music models in the pipeline (#46) |
| Motion | Any length, continuous shots, camera moves, a chosen last picture, transitions, 24 to 60 pictures per second, takes | Newer video models (#46), trimming (#30) |
| Checking | Score per scene, automatic redo, keep the best take, the picture is checked before it is animated | Check the joins between scenes |
| Voice | 12 languages, a voice made from a description and tried first, saved voices, characters with their own voice and moving lips, own recording or voice sample, how each line is said, a licence for commercial use | Several people in one scene who talk to each other |
| Music and effects | Genre, tempo, key, time and lyrics, versions to compare, your own song, effects from the picture, volumes, ducking, loudness | A licence for commercial use for effects (#42), lower music under speech in an uploaded video (#55) |
| Publishing | 16:9, 9:16, 1:1, 21:9, 1080p and 4K, subtitles, end card and logo, export for platforms and for a video editor | Real AI upscale (#47) |
| Running it | Survives restarts and failures, clear engine status, stop and continue, time estimate, a setup page that installs what is missing | Disk cleanup (#49), automatic tests (#50) |

## The most important findings

**1. Sound effects are not licensed for ads (narration is, since December 2026).** The weights of MMAudio (effects) are
CC-BY-NC: non-commercial. Slate has an ad mode, so this comes first. Until it is solved, a commercial film should go without
them. Narration had the same problem with OmniVoice; VoxCPM2 took its place.

| Model | Used for | Licence | Commercial use |
|---|---|---|---|
| Wan 2.2 I2V 14B | video | Apache-2.0 | yes |
| Z-Image Turbo | pictures | Apache-2.0 | yes |
| FLUX.2 klein 4B | the cast, changing pictures | Apache-2.0 | yes |
| ACE-Step 1.5 (or v1) | music | MIT (v1: Apache-2.0) | yes |
| VoxCPM2 | narration and dialogue | Apache-2.0 | yes |
| MMAudio | sound effects | CC-BY-NC-4.0 | **no** |
| LTX-2 | moving lips | LTX-2 community licence | yes, below 10 million US dollars of revenue a year; read it first |

Sources: the model cards. Not checked: RIFE, the writer and checker
models, and other picture models you select. Flux dev, for example, is non-commercial. This is a reading of the licences, not legal advice.

VoxCPM2 needs about 7 GB of VRAM while it speaks, 1 to 4 seconds per line on an RTX 5070 Ti, and copies a voice from up to 30
seconds of sound. For effects there is MOSS-SoundEffect v2 (Apache-2.0), a 10.5 GB download. It works from text, not
from the picture, so effects will follow the action less closely.

**2. Checking the picture first saves the most time (built, #43).** A check takes 9 to 18 seconds; animating a scene takes
minutes. Most failures (a wrong or missing subject) are already visible in the still. Check and redraw the still, and
animate only one that passes.

**3. Consistency was the biggest quality gap (built, #31).** Scenes shared only a text description, so a face changed at
every cut. Now each cast member has one picture, and FLUX.2 klein draws the scenes from it, in 7 to 8 seconds per
picture on an RTX 5070 Ti. The video step did not change.

**4. Newer video models deserve a test, not a switch.** LTX-2 is already used for moving lips, and
it makes sound together with the picture. MiniMax H3 accepts reference pictures and sound, but according to Video Producer's README its
licence excludes the EU, the UK, the US and South Korea. Compare one fixed storyboard on time, memory and check score.

**5. Two of the three engines could go, and are gone (December 2026).** SwarmUI only passed work on to ComfyUI, and of
VoiceStudio only the speech model was used. ComfyUI is worth keeping. The reasons and the steps are in #60 and in [architecture.md](architecture.md).

## Not planned

- **User accounts, teams, cloud.** Slate runs on one machine for one person.
- **A full video editor.** Trims, transitions and volume cover most needs; for more, export to a real editor.
- **A plugin system.** The engines are already replaceable behind `pipeline.py`.
