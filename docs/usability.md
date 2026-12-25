# Usability

What a person expects to be able to do with anything they made or keep, whatever kind it is. This page says where Slate Studio stands, so that a new kind of thing is not added with half of it.

## What everything needs

1. **A name** of the user's own, and a readable one before that (never "Untitled").
2. **A copy**, for what can be edited further.
3. **A download**, with that name.
4. **Deleting that can be undone**: no question first, "Undo" at once, and 30 days in "Recently deleted". A question is only for what is gone for good.
5. **Finding it again**: search, a filter, an order; and in the search of the whole studio (Ctrl+K, `search.js`).
6. **The same place for all of this**: the three dots on its tile.
7. **Doing it with many at once**, where there can be many.
8. **Keeping together what belongs together**: what is made goes into a project (`projects.py`), and a copy goes where the first one is.
9. **A choice that needs no knowledge**: a model or a style is chosen by an example and a few words on what it is good at. Only what works with the rest is offered, and Automatic stands first and says what it takes (`brushes.js`).

## Where it stands

| | Name | Copy | Download | Undo a delete | Search and order | Many at once |
|---|---|---|---|---|---|---|
| Films, logos, posters | yes | yes | yes | yes | yes | yes |
| Clips, pictures, music, voices, objects, dubs | yes | "Again" makes another | yes | yes | yes | yes |
| Library | yes | yes | in the backup | yes | yes | yes |
| Brands | yes | yes | in the backup | yes | Ctrl+K | – |
| Presets | yes | "Save as preset" makes another | in the backup | yes | Ctrl+K | – |
| Workflows | yes | – (nothing in one can be changed) | in the backup | yes | Ctrl+K | – |

Of brands, presets and workflows there are few, so nobody needs to choose many at once there.

## Rules that came out of it

- State what is going on, not how the program works: "Ready, starts when needed", not "resting".
- Never say that there is nothing more when nobody has looked.
- A key, a folder or an account is set on Setup, and the place that needs it leads there.
- A question about unsaved work stands in the same dialog, with what was typed still there; never in the browser's own window.
- The same choice looks the same everywhere: the format of a film and of a single video are the same drawn tiles.
- A field that has no effect at the moment is not shown: a voice from the library needs no gender, age or tone.
- What a page promises ("also with your own voice") can be done from that page.
- A place in the window is named by what stands there, not by a corner: the corner is another one on a phone.
- A new page starts at its top; Back returns to where one was.
- A name has two lines before it is cut: on a phone, one line hides what tells two things apart.
- What cannot be used here is folded away, with its size, and does not stand between the things that can.
- Searching does not mind capitals or accents: "istanbul" finds "İstanbul" (`hasWords` in `craft.js`).
- What is chosen is always visible: changing a filter takes hidden things out of the choice, so nothing is deleted unseen.
