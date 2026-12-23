<p align="center">
  <img src="../assets/hero-banner.png" alt="Hugging Face Downloader 배너" width="100%" />
</p>

<p align="center">
  <strong>Hugging Face 모델, 데이터셋, Space, Bucket을 빠르고 투명하게 내려받는 크로스 플랫폼 데스크톱 다운로더.</strong><br/>
  <sub>원하는 양자화만 고르고, 분할 GGUF 파일을 자동으로 묶어 체크하며, 시스템 드라이브 용량을 안전하게 지킵니다.</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/지원%20OS-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="지원 OS" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/지원%20언어-13개-F59E0B?style=flat-square" alt="13개 언어" />
  <img src="https://img.shields.io/badge/라이선스-MIT-64748B?style=flat-square" alt="MIT" />
</p>

<p align="center">
  <a href="../README.md">English</a> ·
  <a href="../README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <strong>한국어</strong> ·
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
> 공식 `huggingface_hub` 및 `hf_xet` 엔진 기반의 **비공식 오픈소스 커뮤니티 도구**입니다. 텔레메트리나 백그라운드 서비스가 없으며 전체 소스를 직접 확인할 수 있습니다.

## 한눈에 보는 사용 가이드

### 1. 단일 저장소 모드 — 선택, 필터링, 이어받기

<p align="center">
  <img src="../assets/screenshots/tutorial-repo-en.png" alt="단일 저장소 사용 안내" width="96%" />
</p>

| 번호 | 영역 | 설명 |
| :---: | :--- | :--- |
| **①** | **상단 제어 바** | 다운로드 **경로**(자동 / 공식 / 중국 미러 / 사용자 지정), **Token**, **설정**, **13개 언어 실시간 전환**(재시작 없음), **라이트/다크 테마**를 즉시 변경합니다. |
| **②** | **통합 입력창** | `huggingface.co`, `hf.co`, `/tree/…`, `/blob/…`, `hf download …` 명령어, `owner/name` 또는 작성자 프로필 링크를 그대로 붙여넣으세요. |
| **③** | **스마트 필터 & 분할 연동** | 파일명/양자화(`Q4_K_M`, `IQ2_XS`) 검색 및 원클릭 프리셋(**GGUF만**, **원본 가중치 제외** 등) 전환 시에도 기존 체크 항목이 유지됩니다. |
| **④** | **계층형 파일 트리** | `Xet` / `LFS` / `분할 i/n` 태그, 용량, 로컬 상태(완료·이어받기 가능·미다운로드)를 한눈에 확인합니다. |
| **⑤** | **안전 저장 경로 & 1.05× 용량 검사** | 시스템 드라이브가 아닌 여유 공간 최대 드라이브(macOS/Linux는 `~/Downloads/HF_Models`)를 기본 추천하며 모든 캐시를 `<대상 폴더>/.cache/huggingface/` 안에 격리합니다. |
| **⑥** | **진행률 & 제어 버튼** | 별도 다운로드 하위 프로세스로 작동하여 **시작 · 일시 정지 · 계속 · 실패 재시도 · 취소**가 즉시 반응합니다. |

---

### 2. 작성자 전체 페이지 모드 — 대기열 일괄 다운로드

<p align="center">
  <img src="../assets/screenshots/tutorial-author-en.png" alt="작성자 일괄 다운로드 안내" width="96%" />
</p>

| 번호 | 영역 | 설명 |
| :---: | :--- | :--- |
| **①** | **자동 탭 전환** | `https://huggingface.co/Qwen` 같은 작성자 주소를 열면 자동으로 일괄 다운로드 탭으로 전환됩니다. |
| **②** | **유형 & 저장소별 필터** | **모델 / 데이터셋 / Space / Bucket** 필터와 각 저장소 내 대상 프리셋(예: **GGUF만**)을 지정합니다. |
| **③** | **저장소 대기열 표** | 백그라운드에서 용량을 자동 계산하며(429 제한 시 자동 대기 후 재시도) 작성자별로 해제한 항목을 기억합니다. |
| **④** | **대기열 제어** | `<저장 경로>/<작성자>/<유형>/<저장소>` 구조로 순서대로 안전하게 다운로드합니다. |

---

## 다운로드 및 실행

[**GitHub Releases**](../../../releases) 페이지에서 설치 파일이나 포터블 압축 파일을 받을 수 있습니다:

- **Windows 10 / 11 (x64):** `HuggingFaceDownloader-Windows-x64-Setup.exe` 또는 `HuggingFaceDownloader-Windows-x64-Portable.zip`
- **macOS (Apple Silicon):** `HuggingFaceDownloader-macOS-arm64.dmg` / `.zip` (**커뮤니티 프리뷰** — GitHub macOS 환경에서 자동 빌드 및 실행 검증됨)

> [!IMPORTANT]
> **macOS 처음 실행 시:** 서명되지 않은 오픈소스 앱 경고가 뜨면 우클릭 → **열기**를 누르거나 터미널에서 `xattr -cr /Applications/HuggingFaceDownloader.app`을 실행하세요.

<details>
<summary>소스 코드로 실행 및 테스트</summary>

- **Windows:** `run.bat` 더블 클릭 (Python 3.10+ 필요)
- **macOS / Linux:** `./run.sh` 실행
- **오프라인 테스트:** `python -m pytest tests/ -m "not live" -q`

</details>

## 라이선스

[MIT License](../LICENSE)에 따라 배포됩니다. UI 번역 파일은 [`src/hf_downloader/locales/`](../src/hf_downloader/locales/)에 있습니다.
