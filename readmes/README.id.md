<p align="center">
  <img src="../assets/hero-banner.png" alt="Spanduk Hugging Face Downloader" width="100%" />
</p>

<p align="center">
  <strong>Pengunduh desktop lintas platform yang cepat dan transparan untuk model, dataset, Space, dan Bucket Hugging Face.</strong><br/>
  <sub>Pilih kuantisasi dengan tepat, tautkan bagian GGUF terpisah secara otomatis, jaga drive sistem tetap bersih, dan unduh seluruh halaman kreator sekaligus.</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="Platform" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Bahasa-13-F59E0B?style=flat-square" alt="13 Bahasa" />
  <img src="https://img.shields.io/badge/Lisensi-MIT-64748B?style=flat-square" alt="MIT" />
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
  <strong>Bahasa Indonesia</strong> ·
  <a href="README.ms.md">Bahasa Melayu</a> ·
  <a href="README.fil.md">Tagalog</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português (Brasil)</a>
</p>

---

> [!NOTE]
> **Alat komunitas sumber terbuka tidak resmi** yang dibangun di atas `huggingface_hub` dan `hf_xet`. Tanpa telemetri dan tanpa layanan latar belakang.

## Panduan Visual

### 1. Mode Satu Repositori

<p align="center">
  <img src="../assets/screenshots/tutorial-repo-en.png" alt="Panduan Satu Repositori" width="96%" />
</p>

| Nomor | Area | Fungsi |
| :---: | :--- | :--- |
| **①** | **Kontrol Atas** | Ganti **Rute**, atur **Token**, buka **Pengaturan**, **ganti 13 bahasa secara langsung tanpa restart**, atau ubah tema **Terang/Gelap**. |
| **②** | **Bilah Input Universal** | Tempel tautan Hugging Face apa saja, perintah `hf download …`, `pemilik/nama`, atau tautan profil kreator. |
| **③** | **Filter Cerdas** | Cari nama atau kuantisasi (`Q4_K_M`, `IQ2_XS`) dan gunakan preset sekali klik (**Hanya GGUF**, **Lewati bobot penuh**) tanpa menghilangkan pilihan Anda. |
| **④** | **Pohon Berkas Interaktif** | Lihat tag `Xet` / `LFS` / `Bagian i/n`, ukuran, dan status lokal (lengkap, dapat dilanjutkan, belum diunduh). Bagian GGUF terpisah otomatis tertaut. |
| **⑤** | **Folder Simpan & Cek Disk** | Cache terisolasi di `<folder>/.cache/huggingface/` dengan pemeriksaan ruang kosong **1.05×**. |
| **⑥** | **Kontrol Unduhan** | **Mulai**, **Jeda**, **Lanjutkan**, **Coba lagi**, atau **Batalkan** secara instan melalui subproses terpisah. |

---

### 2. Mode Halaman Penuh Kreator

<p align="center">
  <img src="../assets/screenshots/tutorial-author-en.png" alt="Panduan Halaman Kreator" width="96%" />
</p>

| Nomor | Area | Fungsi |
| :---: | :--- | :--- |
| **①** | **Tab Otomatis** | Menempel tautan profil (mis. `https://huggingface.co/Qwen`) otomatis berpindah ke tab **Halaman penuh kreator**. |
| **②** | **Filter Jenis & Preset** | Saring **Model, Dataset, Space, Bucket** dan tentukan berkas yang diambil dari tiap repo. |
| **③** | **Tabel Antrean** | Mengukur ukuran secara asinkron di latar belakang (jeda otomatis bila terkena batas 429). |
| **④** | **Kontrol Antrean** | Mengunduh berurutan ke `<folder simpan>/<kreator>/<jenis>/<repo>`. |

---

## Unduh & Jalankan

Unduh paket siap pakai di [**GitHub Releases**](../../../releases): Windows (`Setup.exe` / `Portable.zip`) dan macOS (`arm64.dmg` / `.zip`, Pratinjau Komunitas).

> [!IMPORTANT]
> **Peluncuran pertama di macOS:** klik kanan aplikasi → **Buka**, atau jalankan `xattr -cr /Applications/HuggingFaceDownloader.app` di Terminal.

<details>
<summary>Jalankan dari sumber & uji</summary>

- **Windows:** klik ganda `run.bat` (memerlukan Python 3.10+).
- **macOS / Linux:** jalankan `./run.sh`.
- **Uji luring:** `python -m pytest tests/ -m "not live" -q`

</details>

## Lisensi

Dirilis di bawah [Lisensi MIT](../LICENSE). Berkas terjemahan tersedia di [`src/hf_downloader/locales/`](../src/hf_downloader/locales/).
