<p align="center">
  <img src="../assets/hero-banner.png" alt="Banner ng Hugging Face Downloader" width="100%" />
</p>

<p align="center">
  <strong>Mabilis, malinaw, at cross-platform na desktop downloader para sa mga modelo, dataset, Space, at Bucket sa Hugging Face.</strong><br/>
  <sub>Pumili ng eksaktong quantization, awtomatikong i-link ang mga split GGUF part, panatilihing malinis ang system drive, at i-download ang buong pahina ng may-akda.</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Mga%20Platform-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="Mga Platform" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Mga%20Wika-13-F59E0B?style=flat-square" alt="13 Wika" />
  <img src="https://img.shields.io/badge/Lisensya-MIT-64748B?style=flat-square" alt="MIT" />
</p>

<p align="center">
  <a href="../README.md">English</a> ·
  <a href="../README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.hi.md">हिन्दी</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ms.md">Bahasa Melayu</a> ·
  <strong>Tagalog</strong> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português (Brasil)</a>
</p>

---

> [!NOTE]
> **Hindi opisyal na open-source community tool** na binuo gamit ang `huggingface_hub` at `hf_xet`. Walang telemetry at walang nakatagong background service.

## Gabay na may Larawan

### 1. Single Repository Mode

<p align="center">
  <img src="../assets/screenshots/tutorial-repo-en.png" alt="Gabay sa Single Repository" width="96%" />
</p>

| Bilang | Bahagi | Gamit |
| :---: | :--- | :--- |
| **①** | **Top Toolbar** | Magpalit ng **Ruta**, magtakda ng **Token**, buksan ang **Settings**, **magpalit ng 13 wika nang direkta nang hindi nagre-restart**, at magpalit ng **Light/Dark** theme. |
| **②** | **Input Bar** | Mag-paste ng kahit anong link ng Hugging Face, `hf download …` command, `may-ari/pangalan`, o profile link ng may-akda. |
| **③** | **Smart Filters** | Maghanap ayon sa pangalan o quantization (`Q4_K_M`, `IQ2_XS`) at gumamit ng one-click filter (**GGUF lang**) nang hindi nawawala ang mga naka-check. |
| **④** | **Interactive File Tree** | Tingnan ang mga tag na `Xet` / `LFS` / `Bahagi i/n`, laki, at lokal na status. Awtomatikong magka-link ang mga split GGUF part. |
| **⑤** | **Save Folder at Disk Check** | Nakahiwalay ang cache sa `<folder>/.cache/huggingface/` at may **1.05×** free-space check bago magsimula. |
| **⑥** | **Download Controls** | **Start**, **Pause**, **Resume**, **Retry**, o **Cancel** anumang oras gamit ang hiwalay na download subprocess. |

---

### 2. Whole Author Page Mode

<p align="center">
  <img src="../assets/screenshots/tutorial-author-en.png" alt="Gabay sa Author Page" width="96%" />
</p>

| Bilang | Bahagi | Gamit |
| :---: | :--- | :--- |
| **①** | **Auto Tab Switch** | Kapag nag-paste ng author link (`https://huggingface.co/Qwen`), kusa itong lilipat sa batch tab. |
| **②** | **Uri at File Preset** | I-filter ang **Mga Modelo, Dataset, Space, Bucket** at piliin kung anong mga file ang kukunin sa bawat repo. |
| **③** | **Queue Table** | Sinusukat sa background ang laki (may auto backoff sa 429 rate limit) at naaalala ang mga inalis na check. |
| **④** | **Batch Controls** | Sunod-sunod na dina-download sa `<save folder>/<may-akda>/<uri>/<repo>`. |

---

## I-download at Patakbuhin

Kunin ang mga handang installer at archive sa [**GitHub Releases**](../../../releases): Windows (`Setup.exe` / `Portable.zip`) at macOS (`arm64.dmg` / `.zip`, Community Preview).

> [!IMPORTANT]
> **Unang pagbukas sa macOS:** i-right-click ang app → **Open**, o patakbuhin ang `xattr -cr /Applications/HuggingFaceDownloader.app` sa Terminal.

<details>
<summary>Patakbuhin mula sa source at mga test</summary>

- **Windows:** i-double click ang `run.bat` (kailangan ng Python 3.10+).
- **macOS / Linux:** patakbuhin ang `./run.sh`.
- **Offline tests:** `python -m pytest tests/ -m "not live" -q`

</details>

## Lisensya

Inilabas sa ilalim ng [MIT License](../LICENSE). Ang mga file ng pagsasalin ay nasa [`src/hf_downloader/locales/`](../src/hf_downloader/locales/).
