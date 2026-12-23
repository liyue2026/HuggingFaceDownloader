<p align="center">
  <img src="../assets/hero-banner.png" alt="Hugging Face 下載器橫幅" width="100%" />
</p>

<p align="center">
  <strong>快速、透明、跨平台的 Hugging Face 桌面下載器：支援模型、資料集、Space 與 Bucket。</strong><br/>
  <sub>精準勾選量化版本、自動連動 GGUF 分卷、不佔用系統磁碟空間，並支援整頁批次下載作者全部儲存庫。</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/支援平台-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="支援平台" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/介面語言-13%20種-F59E0B?style=flat-square" alt="13 種語言" />
  <img src="https://img.shields.io/badge/授權條款-MIT-64748B?style=flat-square" alt="MIT" />
</p>

<p align="center">
  <a href="../README.md">English</a> ·
  <a href="../README.zh-CN.md">简体中文</a> ·
  <strong>繁體中文</strong> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.hi.md">हिन्दी</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ms.md">Bahasa Melayu</a> ·
  <a href="README.fil.md">Tagalog</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português (Brasil)</a>
</p>

---

> [!NOTE]
> **非官方開源社群工具**，建構於官方 `huggingface_hub` 與 `hf_xet` 引擎之上。零遙測、無背景服務、無閉源元件，歡迎檢視原始碼或透過 GitHub Actions 建置安裝包。

## 解決哪些常見問題

- **單一儲存庫含數十種量化檔**：網頁逐個點擊太慢，`hf download` 又需手寫精準過濾規則。
- **分卷 GGUF 漏一卷即無法載入**：`*-00001-of-00004.gguf` 只要缺少任一分卷便前功盡棄。
- **系統碟被隱藏快取塞爆**：預設 Hugging Face 與 Xet 分塊快取很容易佔滿系統磁碟。
- **網路或 CDN 失敗提示晦澀**：無法判斷是本地代理、鏡像或官方檔案 CDN 出問題。
- **無法一鍵收齊某位作者的全部作品**：官方頁面缺乏整號批次下載功能。

---

## 圖文快速教學

### 1. 單一儲存庫模式 — 瀏覽、篩選與斷點續傳

<p align="center">
  <img src="../assets/screenshots/tutorial-repo-en.png" alt="單一儲存庫模式操作圖解" width="96%" />
</p>

| 編號 | 區域 | 功能說明 |
| :---: | :--- | :--- |
| **①** | **頂部控制列** | 切換下載**線路**（`自動` / `官方源` / `中國大陸鏡像` / `自訂`）、設定 **Token**、開啟**設定**、**原地即時切換 13 種語言**（不關窗、不中斷下載）及切換**深淺主題**。 |
| **②** | **統一輸入列** | 貼上任何連結（`huggingface.co`、`hf.co`、`hf-mirror.com`、`/tree/…`、`/blob/…`、`hf download …` 指令）、`作者/名稱` 或作者主頁連結。 |
| **③** | **智慧篩選與分卷連動** | 依檔名或量化（`Q4_K_M`、`IQ2_XS`）搜尋，搭配一鍵篩選（**全部檔案**、**僅 GGUF**、**跳過全精度權重**、**僅設定與文件**），切換篩選不遺失勾選。 |
| **④** | **多層互動檔案樹** | 檢視 `Xet` / `LFS` / `分卷 i/n` 標籤與實際大小，並即時顯示本地狀態（`本地已完整`、`可續傳`、`未下載`）。 |
| **⑤** | **安全儲存路徑與空間校驗** | 首次啟動挑選非系統磁碟中剩餘空間最大者（macOS/Linux 預設 `~/Downloads/HF_Models`）；所有快取皆隔離在 `<目標資料夾>/.cache/huggingface/`，並進行 **1.05×** 空間校驗。 |
| **⑥** | **進度與下載控制** | 即時速度、預估剩餘時間與進度條；透過獨立下載子程序執行，隨時**開始**、**暫停**、**繼續**、**重試失敗項**或**取消**。 |

> [!TIP]
> **分卷安全防護：** 勾選任一分卷（`*-00001-of-00002.gguf`）會自動連動勾選整組所有分卷；若嘗試在未選全時啟動下載，程式會主動提醒並提供一鍵補齊。

---

### 2. 作者主頁批次模式 — 整頁佇列一次下載

<p align="center">
  <img src="../assets/screenshots/tutorial-author-en.png" alt="作者主頁批次模式圖解" width="96%" />
</p>

| 編號 | 區域 | 功能說明 |
| :---: | :--- | :--- |
| **①** | **自動切換批次頁籤** | 貼上作者或組織主頁（如 `https://huggingface.co/Qwen`）即自動切換至**作者主頁批次**頁籤。 |
| **②** | **類型與單倉檔案預設** | 篩選**模型 / 資料集 / Space / Bucket**，並指定每個儲存庫僅抓特定檔案（例如 **僅 GGUF**）。 |
| **③** | **儲存庫佇列清單** | 背景非同步統計大小（遇到 429 限速會依重置秒數自動退避重試），並依作者記住取消勾選的項目。 |
| **④** | **批次目錄與佇列控制** | 依序下載至 `<儲存目錄>/<作者>/<類型>/<儲存庫>`，完整沿用自動換線與斷點續傳能力。 |

---

## 下載與執行

前往 [**GitHub Releases**](../../../releases) 下載已封裝好的成品：

- **Windows 10 / 11 (x64)：** `HuggingFaceDownloader-Windows-x64-Setup.exe`（安裝版）或 `HuggingFaceDownloader-Windows-x64-Portable.zip`（免安裝綠色版）。
- **macOS (Apple Silicon)：** `HuggingFaceDownloader-macOS-arm64.dmg` / `.zip`（**社群測試版**，由 GitHub macOS 環境自動建置與自檢）。

> [!IMPORTANT]
> **macOS 首次開啟說明：** 個人開源版本未附帶付費 Apple 簽章，若系統提示無法驗證開發者，請右鍵點擊應用程式選擇**打開**，或在終端機執行 `xattr -cr /Applications/HuggingFaceDownloader.app`。

<details>
<summary>從原始碼執行與本地打包指令</summary>

- **Windows：** 雙擊 `run.bat`，或在終端執行 `pip install -r requirements.txt` 後以 `PYTHONPATH=src python -m hf_downloader` 啟動。
- **macOS / Linux：** 執行 `./run.sh`（或 `pip install -r requirements.txt` 後 `PYTHONPATH=src python3 -m hf_downloader`）。
- **本地測試：** `python -m pytest tests/ -m "not live" -q`。

</details>

## 授權條款

依 [MIT License](../LICENSE) 開源釋出。翻譯檔位於 [`src/hf_downloader/locales/`](../src/hf_downloader/locales/)，歡迎提交 PR 協助校對與改善！
