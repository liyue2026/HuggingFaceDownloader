# Contributing

Thanks for helping. Bug reports, translations and code are all welcome.

## Reporting a bug

Please include:
- what you pasted (the link or `owner/name`) and which route you used (Auto / Official / China mainland mirror / Custom),
- the log lines around the error: open the log at the bottom of the window and click **Copy log** (tokens are masked automatically),
- your OS version (Windows / macOS / Linux) and whether you run from source or a packaged release.

## Development setup

```powershell
git clone <this repository>
cd HuggingFaceDownloader
pip install -r requirements.txt pytest
$env:PYTHONPATH = "src"
python -m hf_downloader
```

Run the tests before sending a change:

```powershell
python -m pytest tests/ -m "not live" -q   # offline, about a minute; this is what CI runs
python -m pytest tests/ -m live -q         # optional: real downloads of tiny public repos into a temp folder
```

UI tests create their own settings file in a temporary folder; they never touch your real `data/settings.json`.

## Ground rules for code

The core architectural rules that matter most:

- **`ui/` depends on `core/`, never the other way round.** `core/` must not import PySide6; it runs inside the download subprocess and in tests.
- **Downloads run in a separate process** (`core/download_worker.py`, started by `DownloadProcessController`). The cache and proxy environment variables must be set before `huggingface_hub` is imported, and pause/cancel must be able to kill the process instantly.
- **Never write large caches to `C:`.** All caches go under `<target folder>/.cache/huggingface/`.
- **Tokens never appear in plain text**: not in logs, files, command lines or error messages. Pass log text through `sanitize_secret_text`.
- **No hard-coded paths.** Derive paths from `Path(__file__)` in Python and `%~dp0` in `.bat` files.
- `.bat` files stay CRLF without a BOM, otherwise `cmd.exe` fails on the first line.

## Translations

The interface is available in 13 languages. Every visible string comes from a flat JSON file in [`src/hf_downloader/locales/`](src/hf_downloader/locales/), looked up with `t("some.key", name=value)`.

- `en.json` is the source language and the fallback. If a key is missing or a placeholder is wrong in another language, English is shown instead of a blank.
- `tests/test_i18n.py` checks that every language has exactly the keys of `en.json`, with the same `{placeholders}`, and that every `t("…")` key used in the code exists.

### Improve an existing translation

Edit the value in `src/hf_downloader/locales/<code>.json`, keep every `{placeholder}` exactly as it is, and run `python -m pytest tests/test_i18n.py -q`. Restart the app (or switch language in the top-right menu) to see the change.

Style that works well in this app:
- Write like a helpful person, not a manual: "Pause or cancel it before opening another repository", not "Operation not permitted".
- Keep button labels short; long sentences belong in tooltips (`*.tip` keys) and hints.
- Do not use `&` in any text. Qt buttons treat it as a keyboard-shortcut marker and hide it; write "and" instead (the test enforces this).
- Product names stay in English: Hugging Face, Xet, GGUF, Space, Bucket, token formats like `hf_…`.

### Add a new language

1. Copy `en.json` to `<code>.json` (use the same style of code as the existing files: `de`, `fr`, `pt_BR`, `zh_TW`) and translate every value.
2. Register it in `SUPPORTED_LANGUAGES` in `src/hf_downloader/core/i18n.py` with its native name, for example `("de", "Deutsch")`.
3. If Windows reports the language with a different tag than your code, add a mapping in `match_language` (see how `tl` maps to `fil`) and a case in `tests/test_i18n.py::test_match_language`.
4. If the script needs a specific Windows font, add it to `language_font_family`.
5. Run `python -m pytest tests/test_i18n.py -q`, then open the app in your language at the default window size and check that nothing is cut off.

### Add a new string in code

Add the key to `en.json` **and** to every other locale file in the same change (an English placeholder in the other files is fine if you can't translate it; mention it in the pull request). The tests fail otherwise.

## Pull requests

- Keep each pull request to one topic.
- Describe what you changed and how you checked it (tests run, screenshots for UI changes).
- CI runs the offline tests on Windows and macOS with Python 3.10 and 3.13.

By contributing you agree that your work is released under the [MIT License](LICENSE).
