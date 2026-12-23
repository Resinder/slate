# Ad / Commercial mode (#17)

Let users shoot **ads**, not only narrative films, reusing the whole render pipeline.

## Idea
An ad is just a film with a different *planning brief*: a hook in scene 1, a
product-focused middle, and a call-to-action at the end — short and punchy. So we
add a planner variant and reuse everything downstream (plan editing, render,
narration, music, QC, gallery).

## Design (modular, DRY)
- **planner.py** gains `plan_ad(brief, n_scenes, lang, cta)` — ad-tuned prompt
  (hook → product → CTA), returns the **same `{style, scenes}` shape** as
  `plan_film`, so the render path is unchanged.
- **/film/plan** gains `mode` (`film` | `ad`) and `cta`; routes to `plan_ad` when
  `mode=ad`. `/film/create` is untouched — it already renders any edited plan
  (`plan_json`).
- **UI (Film tab)** gains a **Type** selector (Narrative film / Ad). When *Ad*:
  show a Call-to-action field, nudge defaults (fewer scenes, shorter, 9:16/1:1),
  and change the hint. Everything else (editable scene cards, generate, QC,
  gallery) is reused as-is.

## Defaults for ads
- Scenes: 3 · Seconds/scene: ~3 · Format: Shorts 9:16 (social) · CTA in last scene.

## Sound level
The mix of every film, ads included, is mastered to −14 LUFS, the level YouTube and Spotify play at. Television asks for
−23 (Europe) or −24 (US): change the level in an editor for that.

## Out of scope (later)
- On-screen product name/logo overlay and end card.
- Brand kit (colors/logo/font) injected into the style anchor.
