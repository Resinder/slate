# Working on Slate Studio

Thank you for looking. Reports, ideas and code are all welcome.

**Something does not work?** Click the engine lights (Picture, Voice, Writer), choose “Make a report”, read it, and put it into a
[new issue](https://github.com/Resinder/slate-studio/issues/new/choose). **Something is missing?** The same page has a form for ideas.
[docs/ROADMAP.md](docs/ROADMAP.md) says what is planned. For more than a small change, open an issue first, so that nobody works for nothing.

## Set it up

You need Python 3.13 and, for one check, Node. No graphics card, no models and no engines: every page opens without them, and the tests
pretend to have them.

```
git clone https://github.com/Resinder/slate-studio
cd slate-studio
python -m venv .venv
.venv\Scripts\activate          (Linux: source .venv/bin/activate)
pip install -r requirements.txt
python -X utf8 backend/server.py
```

Then open http://127.0.0.1:7860. There is no build step: reload the page to see a change in `frontend/`, start the server again for one in `backend/`.

## Check a change

```
python -X utf8 backend/test_film.py     (one test file; there is one for each part)
node tools/check_frontend.js            (the page scripts share one scope: no name twice)
python -X utf8 tools/pretend.py         (a studio with pretend engines on http://127.0.0.1:7898, to try the pages without a graphics card)
```

Every `backend/test_*.py` runs by itself, without a test runner. A pull request runs all of them on Windows, Linux and macOS, installs
and starts the program as a new user would, and does the daily work in the engines of Chrome, Firefox and Safari (`tools/walk.js`). Some tests print errors on purpose, such as “out of memory”; what counts is how they end.

## What to know before you change something

- [docs/architecture.md](docs/architecture.md) says which file does what. Read it before you move things about.
- [docs/usability.md](docs/usability.md) says what people expect of everything they make: a name, a copy, a download, an undo. Every page also works by keyboard and on a phone, and an error says what to do next.
- Whatever comes from a user, a film or a site goes through `esc()` before it goes into the page.
- A film's file belongs to `film.py`: hold `film.lock` while you load, change and save it.
- New logic brings a small test with it. New packages need a good reason; there are few, and it should stay that way.
- Never copy code from programs under the GPL: Slate Studio is MIT. Ideas are fine. A model needs a line about its licence in [docs/needs-analysis.md](docs/needs-analysis.md).
- The code and the docs are in English. A text on a page is `tr("English")`, with its translation in `frontend/lang/`; `backend/test_words.py` says what is missing. Another language is one more file there. If you change what a button does, change [docs/help.md](docs/help.md) too: it is the help inside the program.

A pull request says what somebody needed, what is new, what you checked and what you did not.
