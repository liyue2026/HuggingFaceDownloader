<p align="center">
  <img src="assets/hero-banner.png" alt="Hugging Face 下载器横幅" width="100%" />
</p>

<p align="center">
  <strong>快速、透明、跨平台的 Hugging Face 桌面下载器：支持模型、数据集、Space 与 Bucket。</strong><br/>
  <sub>精确勾选量化版本、自动联动 GGUF 分卷、拒绝占用系统 C 盘，还支持整页批量下载作者全部仓库。</sub>
</p>

<p align="center">
  <a href="https://github.com/liyue2026/HuggingFaceDownloader/actions/workflows/ci.yml"><img src="https://github.com/liyue2026/HuggingFaceDownloader/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/liyue2026/HuggingFaceDownloader/releases"><img src="https://img.shields.io/github/v/release/liyue2026/HuggingFaceDownloader?style=flat-square&label=Release" alt="Latest Release" /></a>
  <img src="https://img.shields.io/badge/支持平台-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="支持平台" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/界面语言-13%20种-F59E0B?style=flat-square" alt="13 种语言" />
  <img src="https://img.shields.io/badge/开源协议-MIT-64748B?style=flat-square" alt="MIT 协议" />
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <strong>简体中文</strong> ·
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
> **非官方开源社区工具**，基于官方 `huggingface_hub` 与 `hf_xet` 引擎构建。无遥测上报、无后台驻留服务、无任何闭源二进制文件——欢迎审查全部源码、从源码运行，或通过 GitHub Actions 直接构建安装包。

## 为什么选择 HuggingFaceDownloader？（解决当前工具普遍缺失的痛点）

当前从 Hugging Face 下载模型时，无论直接用浏览器点击、敲命令行，还是用市面上常见的简易桌面下载工具，往往都要面对一系列现实痛点。**HuggingFaceDownloader** 从真实日常使用场景打磨而来，把这些常见工具尚未兼顾的能力一次做全：

| 真实使用痛点 | 当前常见下载工具的普遍缺失 | 本项目如何一次性彻底解决 |
| :--- | :--- | :--- |
| **一键收齐作者全部公开仓库** | 大多只支持单个仓库链接，想批量下载某位作者的全部模型和数据集通常要自己写脚本。 | **整号批量排队页签**：粘贴作者主页链接即可自动列举其名下全部模型、数据集、Space 与 Bucket，支持统一指定每个仓库只下「仅 GGUF」、自动 429 限速冷却退避，并按作者永久记住取消勾选状态。 |
| **分卷 GGUF 漏下一卷就废掉** | 面对 `*-00001-of-00004.gguf` 等分卷模型常靠手动点选，漏掉任何一卷都会导致本地无法加载。 | **分卷自动联动与防呆校验**：勾选任意一卷即自动联动同组全部分卷；若手动漏选，点击开始前弹窗提醒并支持一键补齐缺失分卷。 |
| **C 盘悄悄爆满、下载中途空间不足** | 默认把动辄几十 GB 的 Hub / Xet 缓存塞进系统 C 盘，或下到一半才报错磁盘空间耗尽。 | **零 C 盘污染 + 1.05× 空间拦截**：首次启动自动挑选除 C 盘外空间最大的硬盘（macOS/Linux 指向 `~/Downloads/HF_Models`）；所有临时分块与 `HF_XET_CACHE` 严格隔离在 `<目标目录>/.cache/huggingface/`；启动前按剩余所需体积 × 1.05 提前校验。 |
| **镜像 302 跳转卡死与 Xet 报错** | 大文件跳转 CDN 不通、或受限网络下 Xet 通道阻塞时只会干等或甩出晦涩报错。 | **启动双线实测 + 途中无缝换线**：并行探测官方源（`huggingface.co`）与镜像站（`hf-mirror.com`），下载途中某一线路卡住自动切换备用线路并保留断点继续，Xet 异常自动回退 HTTP Range，异常日志用大白话给出排查建议。 |
| **几十种量化版本杂乱、切换筛选丢勾选** | 网页翻找耗时，或一切换筛选条件就把之前选好的文件全部清空。 | **交互式多层文件树 + 无损筛选**：支持按量化关键词、分卷、`仅 GGUF`、`跳过全精度权重` 等条件实时筛选而不丢失已勾选文件，并实时标出「本地已完整（秒跳过） / 可断点续传」。 |
| **语言障碍、凭据明文与启停困难** | 仅支持单语或切语言需重启；Token 明文落盘；底层线程卡死无法干净暂停。 | **13 国语言热切换 + 系统级加密**：首次准确识别系统显示语言，切换语言时**窗口不关闭、历史日志与报错横幅同步原地重译、下载不中断**；Token 走 Windows **DPAPI** / macOS **钥匙串**加密并全日志脱敏；独立下载子进程随时秒级暂停、继续与取消。 |

---

## 图文快速教程

<p align="center">
  <img src="assets/screenshots/tutorial-home-zh-CN.png" alt="Hugging Face 下载器二次元迎宾首页" width="96%" />
</p>

### 1. 单个仓库模式 — 精准筛选、分卷联动、断点续传

<p align="center">
  <img src="assets/screenshots/tutorial-repo-zh-CN.png" alt="单个仓库模式操作图解" width="96%" />
</p>

| 编号 | 功能区域 | 操作说明 |
| :---: | :--- | :--- |
| **①** | **顶部状态与快捷开关** | 随时切换下载**线路**（`自动` / `官方源` / `中国大陆镜像` / `自定义`）、查看/填写 **Token**、打开**设置**、**原地无感切换 13 种界面语言**（无需重启、不打断下载），以及切换**深浅主题**。 |
| **②** | **统一输入栏** | 支持粘贴任意链接（`huggingface.co`、`hf.co`、`hf-mirror.com`、`/tree/…`、`/blob/…`、复制的 `hf download …` 命令），也可直接输入 `作者/仓库名` 或作者主页链接。 |
| **③** | **智能筛选与分卷开关** | 按名称或量化关键词（如 `Q4_K_M`、`IQ2_XS`）实时搜索，配合一键筛选按钮（**全部文件**、**仅 GGUF**、**跳过全精度权重**、**仅配置与文档**）；切换筛选条件**绝不会清空已勾选文件**。 |
| **④** | **多层交互式文件树** | 展开目录树查看 `Xet` / `LFS` / `分卷 i/n` 标签与精准体积，并实时显示本地状态（`本地已完整`、`已下载 xx%，可续传`、`未下载`）。 |
| **⑤** | **安全落盘与 1.05× 空间检查** | 首次启动自动选择除 C 盘外空间最大的硬盘（macOS/Linux 默认指向 `~/Downloads/HF_Models`）；所有缓存均隔离在 `<目标目录>/.cache/huggingface/`；开始前按**实际剩余体积 × 1.05** 校验空间。 |
| **⑥** | **下载进度与启停控制** | 实时显示平滑网速、剩余时间（ETA）与完成文件数；通过独立下载子进程执行，随时一键**开始**、**暂停**、**继续**、**重试失败项**或**取消**。 |

> [!TIP]
> **分卷模型防漏机制：** 只要勾选任意一卷（如 `*-00001-of-00002.gguf`），同组全部分卷会自动一起勾上；如果关闭联动后不小心漏选，点击开始时系统也会弹窗提醒并支持一键补齐。

---

### 2. 作者主页批量模式 — 整号排队一键下载

<p align="center">
  <img src="assets/screenshots/tutorial-author-zh-CN.png" alt="作者主页批量模式操作图解" width="96%" />
</p>

| 编号 | 功能区域 | 操作说明 |
| :---: | :--- | :--- |
| **①** | **自动路由至批量页签** | 在顶部输入栏粘贴作者或组织主页链接（如 `https://huggingface.co/Qwen`），软件会自动切到**作者主页批量**页签，无需手动切换。 |
| **②** | **仓库类型与单仓文件规则** | 按**模型 / 数据集 / Space / Bucket** 勾选并搜索过滤；下方「每个仓库下载」下拉框可统一指定每个仓库只下哪些文件（例如全部只下 **仅 GGUF**）。 |
| **③** | **批量仓库列表与体积统计** | 后台自动异步统计每个仓库体积（遇到 429 限速会自动按重置时间退避重试）；取消勾选的仓库会按作者自动记住，下次打开依然生效。 |
| **④** | **批量目录结构与队列控制** | 仓库会依次下载到 `<保存目录>/<作者>/<类型>/<仓库名>`，全程复用智能换线、Xet/HTTP 断点续传与缓存隔离能力。 |

---

## 下载与安装

前往本项目的 [**GitHub Releases**](../../releases) 页面直接下载打包好的成品：

| 适用系统 | 安装包 / 压缩包 | 说明 |
| :--- | :--- | :--- |
| **Windows 10 / 11 (x64)** | `HuggingFaceDownloader-Windows-x64-Setup.exe` | 标准安装向导，支持单用户免管理员安装、生成开始菜单与可选桌面快捷方式。 |
| **Windows 10 / 11 (x64)** | `HuggingFaceDownloader-Windows-x64-Portable.zip` | **免安装绿色版**：解压后直接双击 `HuggingFaceDownloader.exe` 即可使用，设置保存在程序旁的 `data/settings.json`。 |
| **macOS (Apple Silicon)** | `HuggingFaceDownloader-macOS-arm64.dmg` / `.zip` | **社区预览版** — 由 GitHub 官方 macOS 云端环境自动编译并通过自检，欢迎 Mac 用户试用并反馈体验！ |

> [!IMPORTANT]
> **macOS 首次打开提示「无法验证开发者 / 已损坏」怎么办？**
> 由于个人开源项目未购买每年 \$99 的 Apple 开发者签名证书，macOS 系统会默认拦截从网页下载的未签名应用。
>
> <details>
> <summary>点此展开 10 秒解决方法</summary>
>
> 1. 将 `HuggingFaceDownloader.app` 拖入「应用程序」文件夹（或解压出来）。
> 2. **方法 A（图形界面）：** 按住 `Control` 键或鼠标右键点击 `HuggingFaceDownloader.app` → 选择**打开** → 在弹窗中再点一次**打开**。
> 3. **方法 B（终端一行命令）：** 清除下载隔离标记后即可正常双击启动：
>    ```bash
>    xattr -cr /Applications/HuggingFaceDownloader.app
>    ```
>
> </details>

### 从源码运行（Windows · macOS · Linux）

<details>
<summary>展开源码启动与本地打包命令</summary>

**基础环境要求：** Python **3.10 或更高版本**。

- **Windows：** 直接双击根目录的 `run.bat`（首次启动会自动安装 `requirements.txt` 依赖），或在终端执行：
  ```powershell
  pip install -r requirements.txt
  $env:PYTHONPATH = "src"
  python -m hf_downloader
  ```
- **macOS / Linux：**
  ```bash
  chmod +x run.sh
  ./run.sh
  ```
  或手动运行：
  ```bash
  pip install -r requirements.txt
  PYTHONPATH=src python3 -m hf_downloader
  ```

**本地自行打包：**
- **Windows 绿色便携版：** 先 `pip install pyinstaller`，再运行 `scripts\build_exe.bat`，产物生成在 `dist\HuggingFaceDownloader\HuggingFaceDownloader.exe`。
- **Windows 安装向导（需安装 Inno Setup 6）：** `iscc /DAppVersion=1.0.0 scripts\installer.iss`。
- **macOS `.app` 应用包（在 Mac 上运行）：** `pip install pyinstaller pillow` 后执行 `python3 -m PyInstaller --noconfirm --clean scripts/hf_downloader.spec`。

</details>

---

## 常见问题排查

| 现象 | 原因与处理建议 |
| :--- | :--- |
| **中国大陆镜像小文件很快，大文件卡住不动** | 社区镜像 `hf-mirror.com` 会将部分大文件 302 跳转到官方 CDN（`*.cdn.hf.co`、`cas-bridge.xethub.hf.co`）。建议顶栏选择**自动**线路（卡住会自动切换），或切换为**官方源**并开启系统代理 / 手动 HTTP·SOCKS5 代理。 |
| **报错 429 — 请求过于频繁** | 匿名访问受 IP 速率限制。按提示秒数稍等，或在**设置 / Token** 中填入一个免费的 Hugging Face **Read** 权限 Token 即可大幅提高限额。 |
| **报错 403 — 访问被拒绝** | 属于受限仓库（如 Llama、Gemma 等）。需先在浏览器打开该模型页面并点击同意使用协议，再在软件里配置 **Read** Token。 |
| **Xet 加速通道报错** | 默认「自动」模式下遇到 Xet 异常会自动退回普通 HTTP 下载；也可以在**设置 → 下载引擎 → Xet 加速**中直接选为**关闭**。 |

> [!WARNING]
> **配置文件保存位置说明：** 从源码或 Windows 便携压缩包运行时，设置保存在程序旁边的 `data/settings.json`；如果软件被安装到系统受保护目录（Windows 的 `Program Files` 或 macOS 的 `/Applications`），配置会自动保存到用户数据目录（Windows：`%LOCALAPPDATA%\HuggingFaceDownloader`，macOS：`~/Library/Application Support/HuggingFaceDownloader`，Linux：`~/.config/HuggingFaceDownloader`）。

---

## 参与贡献与开源协议

欢迎提交 Issue、Pull Request、macOS 实测反馈或改进多语言翻译！详见 [贡献指南](CONTRIBUTING.md)、[安全政策](SECURITY.md) 与 [更新日志](CHANGELOG.md)。

- **运行离线测试：** `python -m pytest tests/ -m "not live" -q`
- **完善多语言翻译：** 词条位于 [`src/hf_downloader/locales/`](src/hf_downloader/locales/)，修改时请保留 `{占位符}` 原样且不要在按钮文案中使用 `&`，改完后可运行 `python -m pytest tests/test_i18n.py -q` 校验一致性。
- **跨平台设计：** 所有系统差异均收敛在 `src/hf_downloader/core/platform_compat.py`，核心下载与校验逻辑不依赖界面库，方便长期向更多平台扩展。

本项目基于 [MIT 协议](LICENSE) 开源。
