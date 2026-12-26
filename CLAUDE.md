# Slate Studio

Local film and ad studio: synopsis → storyboard → narrated, scored film. FastAPI in `backend/`, plain JavaScript in
`frontend/` (no build step). Read `docs/architecture.md` before changing structure.

- Python: `D:/AI-Studio/ComfyUI/ComfyUI_windows_portable/python_embeded/python.exe -I -X utf8 <file>`
- Tests, no GPU or engines needed: run each `backend/test_*.py`. `test_film.py` prints a deliberate "out of memory", `test_poster.py` "The writer did not answer.".
  Also run `node tools/check_frontend.js`: the page scripts share one global scope, so no name may be used twice.
  `node tools/walk.js` does the daily work in Chrome, Firefox and Safari's engine (needs Playwright, see its first lines; CI runs it too).
- Do not start, stop or restart ComfyUI, the speech engine or the Slate server unless the user asks. To try the UI, run
  `tools/pretend.py`: another port, temporary folders and fake engines.
- `backend/outputs/` holds the user's films. Never test on it.
- `film.py` owns the manifest: hold `film.lock` around load → change → save.
- Source files use CRLF in the working tree.
- PotionUI and Video Producer are GPL-3.0: take ideas, never code. SwarmUI is MIT: keep its notice.
- Code and docs are in English. The UI is written in English, as `tr("…")` with its translation in `frontend/lang/tr.json` (`backend/test_words.py` checks both).
