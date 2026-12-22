# Slate Studio — Needs and improvements

Written 2026-12-22. What someone needs to get from an idea to a published film or ad, what Slate covers,
and what is worth building next. Priorities live in [ROADMAP.md](ROADMAP.md).

## Where Slate stands

Two open-source projects are close to Slate: **PotionUI** (a multi-user studio with a timeline and a library) and
**Video Producer** (M4-S4), the direct competitor. Both offer more hand controls. Slate's strength is the other end:
one click from a synopsis to a finished film, with a check that redoes weak scenes. New features should keep that
path short and put control behind it, not in front of it.

Both projects are GPL-3.0. Ideas may be taken from them, code may not: Slate is MIT and may be closed later.
SwarmUI is MIT, so its code may be reused with its notice.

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
| Idea → storyboard | AI writer for films and ads, blank storyboard, edit, reorder, undo | Rewrite one scene with AI (#45), saved styles (#32), a storyboard from uploaded files (#54) |
| Look | One style text for all scenes, own picture or video per scene, preview pictures | Same face or product in every scene (#31), colour match between scenes (#44), restyling an uploaded video (#53) |
| Models | Search and download from Civitai and Hugging Face, advice for this computer, style add-ons | Newer video and music models in the pipeline (#46) |
| Motion | Any length, continuous shots, camera moves, takes | Newer video models (#46), trimming and transitions (#30) |
| Checking | Score per scene, automatic redo, keep the best take, the picture is checked before it is animated | Check the joins between scenes |
| Voice | 12 languages, saved voices, the same narrator in every scene, own recording or voice sample | A licence for commercial use (#42), saving a cloned voice for other films (#37) |
| Music and effects | Music in the film's mood or your own, reworked by AI if wanted, effects from the picture, ducking, loudness | A licence for commercial use for effects (#42), volume controls (#30), lower music under speech in an uploaded video (#55) |
| Publishing | 16:9, 9:16, 1:1, 21:9, 1080p and 4K | Real AI upscale (#47), subtitles (#35), end card and logo (#36), export for a video editor (#48) |
| Running it | Survives restarts and failures, clear engine status, stop and continue, time estimate | Simple install (#1, #2), fewer engines (#60), disk cleanup (#49), automatic tests (#50) |

## The most important findings

**1. Narration and sound effects are not licensed for ads.** The weights of OmniVoice (narration) and MMAudio
(effects) are both CC-BY-NC: non-commercial. Slate has an ad mode, so this comes first. Until it is solved, a
commercial film should use neither.

| Model | Used for | Licence | Commercial use |
|---|---|---|---|
| Wan 2.2 I2V 14B | video | Apache-2.0 | yes |
| Z-Image Turbo | pictures | Apache-2.0 | yes |
| ACE-Step v1 3.5B | music | Apache-2.0 | yes |
| OmniVoice | narration | CC-BY-NC, plus tokenizer terms | **no** |
| MMAudio | sound effects | CC-BY-NC-4.0 | **no** |
| LTX-2 (installed, not used) | video with sound | LTX-2 community licence | conditions apply: read it first |

Sources: the model cards, and VoiceStudio's `model_licenses.json`. Not checked: RIFE, the writer and checker
models, and other picture models you select. Flux dev, for example, is non-commercial. This is a reading of the licences, not legal advice.

VoiceStudio already has engines for Apache-2.0 replacements. For speech, VoxCPM2 covers all 12 of Slate's languages
and needs about 8 GB of VRAM. For effects there is MOSS-SoundEffect v2, a 10.5 GB download. It works from text, not
from the picture, so effects will follow the action less closely.

**2. Checking the picture first saves the most time (built, #43).** A check takes 9 to 18 seconds; animating a scene takes
minutes. Most failures (a wrong or missing subject) are already visible in the still. Check and redraw the still, and
animate only one that passes.

**3. Consistency is the biggest quality gap.** Scenes share only a text description, so a character's face changes
at every cut. The route to try first: draw each start picture from a reference picture with an edit model, then
animate it as now. Nothing changes in the video step. Qwen Image Edit is Apache-2.0; Flux Kontext dev is
non-commercial. How well Qwen Image Edit fits in 16 GB still has to be measured.

**4. Newer video models deserve a test, not a switch.** LTX-2 files are already installed, and it makes sound together
with the picture. MiniMax H3 accepts reference pictures and sound, but according to Video Producer's README its
licence excludes the EU, the UK, the US and South Korea. Compare one fixed storyboard on time, memory and check score.

**5. Two of the three engines can go.** SwarmUI only passes work on to ComfyUI, and of VoiceStudio only the speech model
is used. ComfyUI is worth keeping. The reasons and the steps are in #60 and in [architecture.md](architecture.md).

## Not planned

- **User accounts, teams, cloud.** Slate runs on one machine for one person.
- **A full video editor.** Trims, transitions and volume cover most needs; for more, export to a real editor.
- **A plugin system.** The engines are already replaceable behind `pipeline.py`.
