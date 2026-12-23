<p align="center">
  <img src="../assets/hero-banner.png" alt="Hugging Face Downloader バナー" width="100%" />
</p>

<p align="center">
  <strong>Hugging Face のモデル・データセット・Space・Bucket を高速かつ安全に取得できるクロスプラットフォーム対応デスクトップダウンローダー。</strong><br/>
  <sub>必要な量子化だけを正確に選択し、分割 GGUF ファイルを自動連動、システムドライブを汚さず著者ページ全体も一括ダウンロード。</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/対応OS-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="対応OS" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/対応言語-13言語-F59E0B?style=flat-square" alt="13言語" />
  <img src="https://img.shields.io/badge/ライセンス-MIT-64748B?style=flat-square" alt="MIT" />
</p>

<p align="center">
  <a href="../README.md">English</a> ·
  <a href="../README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <strong>日本語</strong> ·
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
> 公式 `huggingface_hub` と `hf_xet` を利用した**非公式コミュニティ製オープンソースツール**です。テレメトリ送信やバックグラウンド常駐はなく、すべてのソースコードを公開しています。

## ビジュアルガイド

### 1. 単一リポジトリモード — ファイルツリー選択・フィルタ・レジューム

<p align="center">
  <img src="../assets/screenshots/tutorial-repo-en.png" alt="単一リポジトリモード図解" width="96%" />
</p>

| 番号 | エリア | 機能説明 |
| :---: | :--- | :--- |
| **①** | **上部ツールバー** | **ルート**（`Auto` / `Official` / `China mirror` / `Custom`）、**Token**、**設定**、**13言語の即時切り替え**（再起動不要・ダウンロード中断なし）、**ライト／ダークテーマ**を切り替え。 |
| **②** | **ユニバーサル入力欄** | Hugging Face URL（`huggingface.co`, `hf.co`, `/tree/…`, `/blob/…`, `hf download …` コマンド）、`owner/name`、または著者プロフィール URL をそのまま貼り付け。 |
| **③** | **スマートフィルタ & 分割連動** | ファイル名や量子化（`Q4_K_M`, `IQ2_XS`）で絞り込み。**GGUF のみ**などのワンクリックフィルタを切り替えても選択済みチェックは維持されます。 |
| **④** | **階層型ファイルツリー** | `Xet` / `LFS` / `Part i/n` タグ、ファイルサイズ、ローカル状態（完了済み・レジューム可能・未取得）を一覧表示。 |
| **⑤** | **保存先と 1.05× 空き容量チェック** | 初回起動時にシステムドライブ以外の空き容量が最大のドライブ（macOS/Linux は `~/Downloads/HF_Models`）を提案。キャッシュも `<保存先>/.cache/huggingface/` に隔離します。 |
| **⑥** | **進捗バー & 実行コントロール** | 独立ダウンロード子プロセスにより、いつでも即座に**開始・一時停止・再開・失敗再試行・キャンセル**が可能です。 |

> [!TIP]
> **分割 GGUF の取りこぼし防止：** `*-00001-of-00002.gguf` のいずれか 1 つをチェックすると、同じグループの全パーツが自動でチェックされます。

---

### 2. 著者ページ一括モード — 公開リポジトリを順番に一括取得

<p align="center">
  <img src="../assets/screenshots/tutorial-author-en.png" alt="著者ページ一括モード図解" width="96%" />
</p>

| 番号 | エリア | 機能説明 |
| :---: | :--- | :--- |
| **①** | **自動タブ切替** | `https://huggingface.co/Qwen` などの著者ページ URL を貼り付けると自動でバッチタブに切り替わります。 |
| **②** | **種別 & リポジトリ別フィルタ** | **Models / Datasets / Spaces / Buckets** ごとの絞り込みと、各リポジトリから取得する対象（例: **GGUF のみ**）を指定。 |
| **③** | **リポジトリキュー一覧** | バックグラウンドでサイズを計測（429 レート制限時は自動待機後に再試行）。除外チェックは著者ごとに保存されます。 |
| **④** | **保存構成 & キュー操作** | `<保存先>/<著者>/<種別>/<リポジトリ>` へ順番にダウンロードします。 |

---

## ダウンロード & クイックスタート

[**GitHub Releases**](../../../releases) からビルド済みパッケージを入手できます：

- **Windows 10 / 11 (x64):** `HuggingFaceDownloader-Windows-x64-Setup.exe`（インストーラ）または `HuggingFaceDownloader-Windows-x64-Portable.zip`（ポータブル版）。
- **macOS (Apple Silicon):** `HuggingFaceDownloader-macOS-arm64.dmg` / `.zip`（**コミュニティプレビュー版** — GitHub macOS ランナーで自動ビルド・起動検証済み）。

> [!IMPORTANT]
> **macOS 初回起動時の Gatekeeper について：** 未署名オープンソースアプリのため警告が出た場合は、右クリック → **開く** を選ぶか、ターミナルで `xattr -cr /Applications/HuggingFaceDownloader.app` を実行してください。

<details>
<summary>ソースからの実行とテスト</summary>

- **Windows:** `run.bat` をダブルクリック（初回起動時に依存パッケージを自動インストール）。
- **macOS / Linux:** `./run.sh` を実行（Python 3.10 以上が必要）。
- **テスト実行:** `python -m pytest tests/ -m "not live" -q`

</details>

## ライセンス

[MIT License](../LICENSE) の下で公開されています。翻訳ファイルは [`src/hf_downloader/locales/`](../src/hf_downloader/locales/) にあり、PR による翻訳改善も歓迎します。
