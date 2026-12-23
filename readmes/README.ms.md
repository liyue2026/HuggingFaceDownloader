<p align="center">
  <img src="../assets/hero-banner.png" alt="Sepanduk Hugging Face Downloader" width="100%" />
</p>

<p align="center">
  <strong>Pemuat turun desktop merentas platform yang pantas dan telus untuk model, set data, Space, dan Bucket Hugging Face.</strong><br/>
  <sub>Pilih kuantisasi dengan tepat, pautkan fail pecahan GGUF secara automatik, lindungi pemacu sistem, dan muat turun keseluruhan halaman pengarang.</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="Platform" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Bahasa-13-F59E0B?style=flat-square" alt="13 Bahasa" />
  <img src="https://img.shields.io/badge/Lesen-MIT-64748B?style=flat-square" alt="MIT" />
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
  <strong>Bahasa Melayu</strong> ·
  <a href="README.fil.md">Tagalog</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português (Brasil)</a>
</p>

---

> [!NOTE]
> **Alat sumber terbuka komuniti tidak rasmi** dibina di atas `huggingface_hub` dan `hf_xet`. Tiada telemetri atau perkhidmatan latar belakang tersembunyi.

## Panduan Bergambar

### 1. Mod Repositori Tunggal

<p align="center">
  <img src="../assets/screenshots/tutorial-repo-en.png" alt="Panduan Repositori Tunggal" width="96%" />
</p>

| Nombor | Bahagian | Kegunaan |
| :---: | :--- | :--- |
| **①** | **Bar Atas** | Tukar **Laluan**, urus **Token**, buka **Tetapan**, **tukar 13 bahasa serta-merta tanpa mulakan semula**, dan tukar tema **Cerah/Gelap**. |
| **②** | **Bar Input** | Tampal pautan Hugging Face, arahan `hf download …`, `pemilik/nama`, atau pautan profil pengarang. |
| **③** | **Penapis Pintar** | Tapis mengikut nama atau kuantisasi (`Q4_K_M`, `IQ2_XS`) atau guna penapis satu klik (**GGUF sahaja**) tanpa kehilangan tanda pilihan. |
| **④** | **Pepohon Fail** | Papar tag `Xet` / `LFS` / `Bahagian i/n`, saiz, dan status setempat. Pecahan GGUF dipautkan secara automatik. |
| **⑤** | **Folder Simpan & Semakan Ruang** | Cache diasingkan ke `<folder>/.cache/huggingface/` dengan semakan ruang kosong **1.05×**. |
| **⑥** | **Kawalan Muat Turun** | **Mula**, **Jeda**, **Sambung**, **Cuba lagi**, atau **Batal** melalui subproses berasingan. |

---

### 2. Mod Halaman Pengarang

<p align="center">
  <img src="../assets/screenshots/tutorial-author-en.png" alt="Panduan Halaman Pengarang" width="96%" />
</p>

| Nombor | Bahagian | Kegunaan |
| :---: | :--- | :--- |
| **①** | **Tab Automatik** | Menampal pautan pengarang (contoh `https://huggingface.co/Qwen`) bertukar ke tab kelompok secara automatik. |
| **②** | **Penapis Jenis & Pratetap** | Tapis **Model, Set Data, Space, Bucket** serta fail untuk setiap repositori. |
| **③** | **Jadual Giliran** | Mengira saiz di latar belakang dengan undur automatik jika dihadkan kadar (429). |
| **④** | **Kawalan Kelompok** | Muat turun mengikut turutan ke `<folder>/<pengarang>/<jenis>/<repo>`. |

---

## Muat Turun & Jalankan

Dapatkan binaan sedia guna di [**GitHub Releases**](../../../releases): Windows (`Setup.exe` / `Portable.zip`) dan macOS (`arm64.dmg` / `.zip`, Pratonton Komuniti).

> [!IMPORTANT]
> **Kali pertama di macOS:** klik kanan aplikasi → **Open**, atau jalankan `xattr -cr /Applications/HuggingFaceDownloader.app` di Terminal.

<details>
<summary>Jalankan daripada sumber & ujian</summary>

- **Windows:** klik dua kali `run.bat` (memerlukan Python 3.10+).
- **macOS / Linux:** jalankan `./run.sh`.
- **Ujian luar talian:** `python -m pytest tests/ -m "not live" -q`

</details>

## Lesen

Diterbitkan di bawah [Lesen MIT](../LICENSE). Fail terjemahan terdapat dalam [`src/hf_downloader/locales/`](../src/hf_downloader/locales/).
