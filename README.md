<p align="center">
  <img src="assets/hero-banner.png" alt="Hugging Face Downloader Banner" width="100%" />
</p>

<p align="center">
  <strong>A fast, transparent, cross-platform desktop downloader for Hugging Face models, datasets, Spaces, and Buckets.</strong><br/>
  <sub>Pick exact quantizations, link split GGUF parts automatically, keep your system drive clean, and batch-download an entire author page.</sub>
</p>

<p align="center">
  <a href="https://github.com/liyue2026/HuggingFaceDownloader/actions/workflows/ci.yml"><img src="https://github.com/liyue2026/HuggingFaceDownloader/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/liyue2026/HuggingFaceDownloader/releases"><img src="https://img.shields.io/github/v/release/liyue2026/HuggingFaceDownloader?style=flat-square&label=Release" alt="Latest Release" /></a>
  <img src="https://img.shields.io/badge/Platforms-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="Platforms" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/UI%20Languages-13-F59E0B?style=flat-square" alt="13 Languages" />
  <img src="https://img.shields.io/badge/License-MIT-64748B?style=flat-square" alt="MIT License" />
</p>

<p align="center">
  <strong>English</strong> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="readmes/README.zh-TW.md">繁體中文</a> ·
  <a href="readmes/README.ja.md">日本語</a> ·
  <a href="readmes/README.ko.md">한국어</a> ·
  <a href="readmes/README.ru.md">Русский</a> ·
  <a href="readmes/README.hi.md">हिन्दी</a> ·
  <a href="readmes/README.vi.md">Tiếng Việt</a> ·
  <a href="readmes/README.id.md">Bahasa Indonesia</a> ·
  <a href="readmes/README.ms.md">Bahasa Melayu</a> ·
  <a href="readmes/README.fil.md">Tagalog</a> ·
  <a href="readmes/README.es.md">Español</a> ·
  <a href="readmes/README.pt-BR.md">Português (Brasil)</a>
</p>

---

> [!NOTE]
> **Unofficial open-source community tool** built on the official `huggingface_hub` and `hf_xet` libraries. Zero telemetry, zero background services, and no bundled closed-source binaries — inspect the source, run it directly, or build installers via GitHub Actions.

## Why Choose HuggingFaceDownloader? (What Today's Tools Still Miss)

Most ways to pull weights from Hugging Face today — whether clicking in a web browser, running raw CLI commands, or using typical lightweight GUI wrappers — still leave everyday pain points unsolved. **HuggingFaceDownloader** was crafted to bring every missing safeguard together in one thoughtfully maintained desktop app:

| Real User Pain Point | Common Gap in Typical Tools Today | How HuggingFaceDownloader Solves It |
| :--- | :--- | :--- |
| **Archiving a whole author or org** | Typically limited to single-repo URLs — grabbing an author's full catalog requires manual scripting. | **One-click Whole Author Page queue** lists every model, dataset, Space, and Bucket with per-repo file presets (e.g., `GGUF only`), async 429 rate-limit backoff, and per-author remembered selections. |
| **Split GGUF / multi-part shard traps** | Downloading `*-00001-of-00004.gguf` alone leaves an unrunnable model unless you manually hunt down every shard. | **Automatic shard-group linking** ticks all matching parts together across folders, warns before download if any part is missing, and offers a one-click fix. |
| **Hidden `C:` bloat & disk-full crashes** | Default Hub/Xet caches quietly fill up your OS drive, and downloads often fail hours later with out-of-space errors. | **Zero system-drive pollution + 1.05× disk guard**: automatically defaults to your largest non-system drive (or `~/Downloads/HF_Models` on macOS/Linux), isolates all `HF_HOME` / `HF_XET_CACHE` inside `<target>/.cache/huggingface/`, and checks free space up front. |
| **Mirror CDN stalls & Xet network errors** | Mirrors redirect large weights to inaccessible CDNs or Xet channels hang on restrictive networks, surfacing raw stack traces. | **Parallel dual-route auto-probe & live failover**: tests official (`huggingface.co`) and China mirror (`hf-mirror.com`) in parallel, switches routes mid-download without losing resume progress, falls back cleanly from Xet to HTTP Range, and explains issues in plain language. |
| **Cluttered multi-quantization repos** | Clicking dozens of files one by one in the browser or writing fragile CLI include globs is slow and error-prone. | **Interactive tree + non-destructive filters**: search or filter (`GGUF only`, `Skip full-precision weights`, `Configs and docs`) without ever wiping already-checked files, with live local `Already complete` / `Partly downloaded · will resume` status. |
| **Language barriers, token safety & UX** | Often English-only (or restart-required), plaintext config tokens, and awkward thread cancellation. | **13-language live switching + OS-grade security**: detects OS UI language automatically and translates UI, banners, and logs in place with zero restart; protects optional tokens via Windows **DPAPI** / macOS **Keychain**; lets you **Pause / Resume / Cancel** cleanly via an isolated download subprocess. |

---

## Visual Walkthrough

<p align="center">
  <img src="assets/screenshots/tutorial-home-en.png" alt="Hugging Face Downloader Cozy Welcome Screen" width="96%" />
</p>

### 1. Single Repository Mode — Browse, Filter, and Resume

<p align="center">
  <img src="assets/screenshots/tutorial-repo-en.png" alt="Single Repository Mode Tutorial" width="96%" />
</p>

| Callout | Area | What you can do here |
| :---: | :--- | :--- |
| **①** | **Top Controls** | Switch **Route** (`Auto` / `Official` / `China mirror` / `Custom`), manage your optional **Token**, open **Settings**, switch between **13 UI languages live** (zero restart), or toggle **Light / Dark** theme. |
| **②** | **Universal Input Bar** | Paste any link (`huggingface.co`, `hf.co`, `hf-mirror.com`, `/tree/…`, `/blob/…`, a copied `hf download …` command), a bare `owner/name`, or an author profile URL. |
| **③** | **Smart Filters & Shard Linking** | Search by keyword or quantization (`Q4_K_M`, `IQ2_XS`), use one-click pills (**All files**, **GGUF only**, **Skip full-precision weights**, **Configs and docs**), and keep **Select all parts of split files together** on. |
| **④** | **Interactive File Tree** | Expand nested folders, inspect `Xet` / `LFS` / `Part i/n` tags and exact sizes, and see real local status (`Already complete`, `Partly downloaded · will resume`, `Not downloaded`). |
| **⑤** | **Safe Save Folder & Disk Guard** | First launch picks your largest non-system drive (Windows) or `~/Downloads/HF_Models` (macOS/Linux). Caches live inside `<target>/.cache/huggingface/`. Live **1.05× free-space check** warns before starting. |
| **⑥** | **Download Controls & Progress** | Real-time EMA speed, ETA, and file count. **Start**, **Pause**, **Resume**, **Retry failed**, or **Cancel** cleanly at any moment via an isolated download subprocess. |

> [!TIP]
> **Split GGUF Safety:** Tick any single shard (`*-00001-of-00002.gguf`) and the entire shard group checks together automatically. If you ever try to start with an incomplete set, the app warns you and offers a one-click fix.

---

### 2. Whole Author Page Mode — Queue an Entire Profile

<p align="center">
  <img src="assets/screenshots/tutorial-author-en.png" alt="Whole Author Page Mode Tutorial" width="96%" />
</p>

| Callout | Area | What you can do here |
| :---: | :--- | :--- |
| **①** | **Automatic Tab Routing** | Paste an author/organization link (such as `https://huggingface.co/Qwen`) and the app automatically switches to **Whole author page** inside the same window. |
| **②** | **Type & Per-Repo File Presets** | Toggle **Models**, **Datasets**, **Spaces**, and **Buckets**, filter repositories by name, and pick what to grab from each repo (e.g., **GGUF only**). |
| **③** | **Live Queue Table** | Repository sizes are measured asynchronously in the background (with automatic 429 rate-limit backoff). Unchecked repos are remembered per author across restarts. |
| **④** | **Queue Controls** | Downloads sequentially into `<save folder>/<author>/<type>/<repo>`, sharing the same auto-route fallback, Xet/HTTP resume, and cache isolation. |

---

## Download & Install

Grab ready-to-run builds from the [**GitHub Releases**](../../releases) page:

| Platform | Package | Notes |
| :--- | :--- | :--- |
| **Windows 10 / 11 (x64)** | `HuggingFaceDownloader-Windows-x64-Setup.exe` | Standard installer with Start Menu & optional Desktop shortcut (per-user install supported). |
| **Windows 10 / 11 (x64)** | `HuggingFaceDownloader-Windows-x64-Portable.zip` | Extract anywhere and run `HuggingFaceDownloader.exe`. Settings stay portable in `data/settings.json`. |
| **macOS (Apple Silicon)** | `HuggingFaceDownloader-macOS-arm64.dmg` / `.zip` | **Community Preview** — built and smoke-tested automatically on GitHub macOS runners. Feedback from Mac users is very welcome! |

> [!IMPORTANT]
> **First launch on macOS (unsigned open-source build):** Because this project is self-published without a paid Apple Developer ID certificate, macOS Gatekeeper may show *"cannot be opened because the developer cannot be verified"* or *"is damaged"*.
>
> <details>
> <summary>Click to view the 10-second fix</summary>
>
> 1. Drag `HuggingFaceDownloader.app` into **Applications** (or unzip it).
> 2. **Option A:** Right-click (or Control-click) `HuggingFaceDownloader.app` → **Open** → click **Open** in the confirmation dialog.
> 3. **Option B (Terminal):** remove the download quarantine attribute:
>    ```bash
>    xattr -cr /Applications/HuggingFaceDownloader.app
>    ```
>
> </details>

### Run from Source (Windows · macOS · Linux)

<details>
<summary>Expand source launch & local build commands</summary>

**Requirements:** Python **3.10 or newer**.

- **Windows:** double-click `run.bat` (auto-installs `requirements.txt` on first launch), or run:
  ```powershell
  pip install -r requirements.txt
  $env:PYTHONPATH = "src"
  python -m hf_downloader
  ```
- **macOS / Linux:**
  ```bash
  chmod +x run.sh
  ./run.sh
  ```
  Or manually:
  ```bash
  pip install -r requirements.txt
  PYTHONPATH=src python3 -m hf_downloader
  ```

**Build standalone packages locally:**
- **Windows portable folder:** `pip install pyinstaller` then run `scripts\build_exe.bat` → `dist\HuggingFaceDownloader\HuggingFaceDownloader.exe`.
- **Windows installer (requires Inno Setup 6):** `iscc /DAppVersion=1.0.0 scripts\installer.iss`.
- **macOS `.app` bundle (on a Mac):** `pip install pyinstaller pillow` then `python3 -m PyInstaller --noconfirm --clean scripts/hf_downloader.spec`.

</details>

---

## Troubleshooting

| Symptom | Likely Cause & Fix |
| :--- | :--- |
| **Large files stall on the China mirror while small files finish** | `hf-mirror.com` redirects large files to Hugging Face's CDN (`*.cdn.hf.co`, `cas-bridge.xethub.hf.co`). Use the **Auto** route (switches automatically) or **Official** with a system/manual HTTP or SOCKS5 proxy. |
| **HTTP 429 — Too many requests** | Anonymous Hugging Face API calls are IP rate-limited. Wait for the displayed cooldown, or add a free **Read** token via the **Token** button. |
| **HTTP 403 — Access denied** | Gated repository (e.g. Llama, Gemma). Open the repo in your browser, accept its terms, then configure a **Read** token in **Settings**. |
| **Xet transfer errors** | In default **Auto** mode, the downloader falls back to standard HTTP automatically. You can also force HTTP-only under **Settings → Download engine → Xet acceleration → Off**. |

> [!WARNING]
> **Portable vs. Installed Settings Location:** Running from source or the Windows portable ZIP stores `data/settings.json` next to the app. When installed inside a protected system folder (`Program Files` or macOS `/Applications`), settings automatically live in your user profile (`%LOCALAPPDATA%\HuggingFaceDownloader` on Windows, `~/Library/Application Support/HuggingFaceDownloader` on macOS, `~/.config/HuggingFaceDownloader` on Linux).

---

## Contributing & License

Pull requests, bug reports, macOS testing feedback, and translation improvements are welcome! See the [Contributing Guide](CONTRIBUTING.md), [Security Policy](SECURITY.md), and [Changelog](CHANGELOG.md).

- **Run offline tests:** `python -m pytest tests/ -m "not live" -q`
- **Translations:** UI strings live in [`src/hf_downloader/locales/`](src/hf_downloader/locales/). Edit any language JSON while keeping `{placeholders}` intact and avoiding `&` in button labels, then verify with `python -m pytest tests/test_i18n.py -q`.
- **Architecture note:** Platform-specific APIs stay isolated in `src/hf_downloader/core/platform_compat.py`, and core modules avoid UI imports so the download engine remains portable and testable.

Released under the [MIT License](LICENSE).
