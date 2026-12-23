# Changelog

All notable changes to **HuggingFaceDownloader** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.1] - 2026-12-23

### Changed
- **Crisper, Halo-Free Brand & IP Artwork:** Replaced the app icon (`app_icon.png`, `assets/icon.png`, `assets/icon.ico`) with a borderless cutout version (removing the white die-cut sticker rim), and upgraded both welcome-screen mascots (`mascot_home.png`, `mascot_batch.png`) with natural color-decontaminated edges and cleaned enclosed hair gaps.
- **README Hero Banner & Screenshot Refresh:** Fixed alpha compositing in the GitHub hero banner (`assets/hero-banner.png`) so the mascot circle renders as a soft translucent backdrop instead of a transparent cutout hole on GitHub Light/Dark themes, and refreshed all 6 localized tutorial screenshots.
- **macOS Bundle Version Sync:** Wired `APP_VERSION` from the release tag into `scripts/hf_downloader.spec` for `CFBundleShortVersionString`.

### Added
- Community documentation and governance templates (`CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, GitHub Issue Forms, and Pull Request template).
- GitHub Actions CI status and latest release badges in the English and Simplified Chinese READMEs.

## [1.0.0] - 2026-12-18

### Added
- **Single Repository Mode:** Browse nested Hugging Face repository trees (models, datasets, Spaces, and Buckets), search and filter by quantization or preset pills (`All files`, `GGUF only`, `Skip full-precision weights`, `Configs and docs`), inspect `Xet` / `LFS` / `Part i/n` metadata, and see local completion/resume status.
- **Split GGUF Shard Linking:** Automatically selects all shards in a split `*-0000x-of-0000y.gguf` set and warns with a one-click fix if a partial selection is started.
- **Whole Author Page Mode:** Paste an author or organization URL to queue models, datasets, Spaces, and Buckets with per-repo file presets, background size probing with HTTP 429 rate-limit backoff, and per-author remembered exclusions.
- **Safe Save Folder & Disk Guard:** Picks the largest non-system drive on Windows (or `~/Downloads/HF_Models` on macOS/Linux), isolates caches under `<target>/.cache/huggingface/`, and verifies `1.05x` free disk space before downloading.
- **Smart Routing & Resume Engine:** Runs downloads in an isolated subprocess powered by `huggingface_hub` and `hf_xet`, probes Official (`huggingface.co`) and China mainland mirror (`hf-mirror.com`) in parallel, switches routes mid-download when a mirror redirects to an unreachable CDN, and falls back to HTTP Range if Xet fails.
- **13 UI Languages with Live Switching:** Reads native OS display language accurately on Windows, macOS, and Linux, and switches across 13 languages in place without restarting or interrupting active downloads.
- **Protected Token Storage:** Stores optional Hugging Face Read tokens using Windows DPAPI or macOS Keychain and masks secrets across logs and diagnostics.
- **Cross-Platform Packaging & CI/Release Pipelines:** Added Windows `Setup.exe` / `Portable.zip`, macOS `.app` / `.dmg` / `.zip`, `SHA256SUMS.txt` checksum generation, 13-language localized READMEs with annotated screenshots, and automated GitHub Actions CI and Release workflows.
