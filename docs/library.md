# The library: one character, many looks, many episodes

A design. Step 1, the shape of an entry, is built; the rest is not. Today a film makes its people, and they stay in it unless somebody presses "Save to the library"; an entry has one picture and one voice. Whoever makes a series needs it the other way round: a character is made once, with its voice, and every scene of every episode shows that same person, whatever they wear and however they are.

## What somebody can do then

1. Make a character in the library, with a face and a voice, before there is any film.
2. Give it looks: a coat, short hair, ill, ten years older. The face stays.
3. Say in a scene which look it shows. The writer proposes it from the story.
4. Start the next episode with the same people, places, voices and style, and with what has happened so far.
5. Change a character later without changing an episode that is finished.

## Decisions, and why

**Looks are a list inside the entry, not entries of their own.** Ayşe with short hair is not a second Ayşe. As entries of their own they would stand side by side in the library, each with a voice that drifts apart, and a film could not tell that they are one person. The price is that one entry holds more files; with a small picture for the lists that costs nothing on the page.

**What stays and what changes are two groups of fields.** Today `look` is one text: "a woman of 34, long dark hair, green coat". With a look "short hair" the picture model would get both. So:

| Stays (identity) | Changes (look) |
|---|---|
| age, face, eyes, skin, height, marks; way of speaking and story in `about`, as today | hair, build, clothes, state (ill, tired, hurt), years older or younger |

A look states only what is different; everything else comes from the usual look. An old entry keeps its one text as it is. "Sort this into fields" has the writer do it once, and the user sees the result before it is kept.

**A look is always drawn from the base picture, never from another look.** Copies of copies drift: after three steps the face is somebody else's. "Ill and with short hair" is therefore a look with both words. The user's own photo can be the picture of a look too.

**A new base picture makes the looks old, it does not delete them.** They are marked "Drawn from an earlier picture", with one button that draws them all again. `from_film` changes the base picture today without asking, so this happens in daily work.

**The face is checked with what is there (`faces.py`), against the base.** `SAME` (0.363) and above: kept. Below: drawn again, at most twice more, and the likest one is kept. Under `STRANGER` (0.2) it is marked "Looks like somebody else" and no scene takes it by itself. Between the two it says "Close. Have a look yourself". For "older" or "much heavier" a lower number is normal, so a mark never forbids anything: the user may say "This is them".

In a scene the face is compared with the picture of the look that is worn, because that is what the viewer saw before.

**A child is an entry of its own.** A face at 8 and at 40 cannot be compared by the model, and voice and height differ too. The two can be tied together ("Ayşe as a child").

**A film keeps its copies.** That is so today, and it is what a series needs: a finished episode never changes by itself. The copy remembers which files it came from. When the library has others now, the film says so and offers three things: compare, take it over (with the number of scenes that are drawn again and the time that takes), or leave this episode as it is. Only another picture, voice or look counts as newer; a new name or tag does not.

**A series is a project with a cast.** No new kind of thing beside projects: "Make this a series" on a project. It keeps who is in it and which look each one has now, the places and things, a preset (look, format, narrator, music style), theme music, and what has happened so far. A project of today is only a name that goes with its last film; a series stays, also without an episode.

**The state goes along.** Hair that is cut in episode 2 is short in episode 3. A new episode starts with the look that each person wore in the last scene of the one before, says so in one line per person, and lets the user change it.

**What has happened so far is a text that the user owns.** After an episode the writer adds two or three sentences. The user can change every word, and what they changed is never written over. The writer gets at most about 400 words of it; older episodes are pulled together, not cut off.

**Places have views and light, things have views.** Both use the same list as looks.
- Light (day, evening, night, rain, snow) is drawn from the base picture: same walls, other light.
- Another side of a room is made up: nobody has seen it. It is made once and then kept, so that it is the same wall every time. The page says so.
- Views of a thing come from its 3D model when TRELLIS.2 is installed (`solid.py`): then the back is the same in every picture. Without it they are drawn, like the sides of a place.
- A place has one sound of its own (ambience) that runs on under all scenes there.

**Sounds and music are entries too.** They have a sound and no picture, as "voice" does now. A theme is a music entry.

**The voice stays, how it is said changes.** An entry has one base voice. A look may say how it speaks ("weak, hoarse"), and that goes into the way of speaking that a line has already. Older by twenty years may have a sample of its own. Recordings in several moods are samples of the same voice, not other voices. Making and comparing voices is a page of its own.

## What is said, not promised

These stand in the app, in the place where they matter:

- **Several people in one picture**: at most four references go into a picture. From three people on, faces and clothes get mixed up more often. Two at a time work best.
- **Small faces**: a face narrower than about 28 pixels cannot be checked or mended. In a wide shot a person is known by hair and clothes, so a look should differ clearly there.
- **Moving video**: the face is checked in the first picture, not in every frame. It can change when somebody turns around.
- **Large changes**: much heavier, thinner or older changes the face as well. The likeness is a measurement, not a proof: the eye decides.
- **Voices**: a voice stays recognisable when it whispers or is ill, but less so when it screams.

The trial on a real card (26 December 2026, FLUX.2 klein 4B, six drawn people with six looks each, one try, 6 seconds a picture): 34 of 36 reached 0.363 and one stayed under 0.2. What it changed:

- **Hair and clothes work**, with the same person every time.
- **Heavier and thinner came back unchanged**, and so with the highest numbers (0.886 to 0.954; what did change had 0.946 at most, and nearly always under 0.83). So a very high number is no success: from 0.88 on (`looks.STILL`) a look that is not only clothes counts as "Hardly changed" and is drawn again with stronger words and without the close-up of the face, which holds the weight too.
- **"20 years older" made everybody 70.** Older is asked by the age itself, from the age in the facts. Low numbers are normal here.
- **A "red nose" became a clown's.** Illness is described by skin, eyes and hair.

Not measured: whether the stronger words are enough, several tries, a face from the side.

## How it is kept

One folder per entry, as now. `entry.json` gets fields; none is renamed or taken away:

```
facts     {age, face, eyes, skin, height, build, hair, marks, clothes, rest}   short texts, all optional; others for places and things (library.FACTS)
said      the look that the facts make
pictures  [{id, file, role}]            role: face, front, side, back, body; for places and things: a side or view
looks     [{id, name, words, changes: {hair, build, clothes, state, age, ...}, file, of, after, made, alike, agreed, still, how}]     still: hardly changed; of: the picture it was drawn from; after: the side of a place it is the light of; made: a side that Slate made up
samples   [{id, mood, wav, name, sec}]  more recordings of the same voice
sight     {of, inside, light, far, seen, opposite}      only of a place: what the writer saw in its picture
tags      [text]      liked  true/false      from  {fid, title}   only when a film made it
```

`image`, `look` and `sample` stay what they are: the base. The facts make the `look`, so films need to know nothing about them. When a film or an older Slate writes another look, that one counts and the fields are empty again. A look whose `of` is not the present `image` was drawn from an earlier picture. An entry without the new fields is a character with one look.

The sound of a place is its `sample`, with `air`: true, so that it is never taken for a voice. In a film, a cast member gets `looks`: copies `{id, name, look, how, of, file}`, with the words already put together and `of`, the file it was copied from. A scene gets `wears`: `{cast id: look id}`, for people, places and things alike; nothing there means the base.

`DATA/series.json` holds, by the name of the project: the cast (`{id, look, after}`), whom the user took out, the preset, the theme and the order of the episodes. Whoever is in an episode belongs to it without being written there. A look that the user chose counts until a later episode than `after` shows something else. The story so far is `story`, `{episode: {title, text, by, of}}`: `by` says who wrote it last, and `of` what the writer had read, so that a changed episode is told again. `older` keeps the first episodes pulled together, as soon as all of them are more than 400 words.

Three things to mind in the code of today:
- `library.put` deletes every file in the folder that it does not know. It knows the new ones now (`library.extras`); a new list with files goes there.
- `backup.py` checks every entry that it brings back. New fields and files need a place there (`library.one`), or a backup loses them without a word.
- An older Slate that opens the same data and saves an entry would delete the pictures of its looks. So these files are in `more/` inside the entry, which the old code cannot delete (it only unlinks files).

## With one entry and with five hundred

- Empty: a starter cast to add, or "Make a character".
- The lists show small pictures (about 320 px), made when a list first asks for it, so that old entries have one too.
- Search in name, words, tags and looks; a filter for the kind, for tags and for favourites. 60 at a time, then "Show more".
- What came from films by itself is folded behind "From your films", so that it never buries what somebody made.

## Order of building

1. **The shape**: new fields, files, backup, small pictures. Nothing new on the page yet. All the others need it.
2. **Looks** in the library, and the scene says which one (done).
3. **Kept by themselves**: what a film makes goes to the library.
4. **Places and things**: light, views, ambience (done).
5. **Series**: cast and state and story so far (done); "newer in the library".
6. **Voices**, and the **starter cast** with fields, tags and more ways in: both can run beside 2 to 5 once 1 is there.
