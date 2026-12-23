<p align="center">
  <img src="../assets/hero-banner.png" alt="Баннер Hugging Face Downloader" width="100%" />
</p>

<p align="center">
  <strong>Быстрый и прозрачный кроссплатформенный загрузчик моделей, датасетов, Spaces и Buckets с Hugging Face.</strong><br/>
  <sub>Выбирайте нужные квантизации, автоматически связывайте многотомные GGUF-архивы, берегите системный диск и скачивайте целые профили авторов.</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Платформы-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="Платформы" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Языки-13-F59E0B?style=flat-square" alt="13 языков" />
  <img src="https://img.shields.io/badge/Лицензия-MIT-64748B?style=flat-square" alt="MIT" />
</p>

<p align="center">
  <a href="../README.md">English</a> ·
  <a href="../README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <strong>Русский</strong> ·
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
> **Неофициальный инструмент с открытым исходным кодом** на базе официальных библиотек `huggingface_hub` и `hf_xet`. Без телеметрии и скрытых фоновых служб.

## Визуальное руководство

### 1. Режим одного репозитория

<p align="center">
  <img src="../assets/screenshots/tutorial-repo-en.png" alt="Режим одного репозитория" width="96%" />
</p>

| № | Область | Возможности |
| :---: | :--- | :--- |
| **①** | **Верхняя панель** | Выбор **маршрута** (`Авто` / `Официальный` / `Зеркало` / `Свой`), настройка **Token**, **Настройки**, **мгновенная смена 13 языков без перезапуска окна** и переключение **темы**. |
| **②** | **Единая строка ввода** | Вставьте любую ссылку Hugging Face, команду `hf download …`, идентификатор `автор/репозиторий` или ссылку на профиль автора. |
| **③** | **Фильтры и связка частей** | Поиск по имени/квантизации (`Q4_K_M`, `IQ2_XS`), быстрые фильтры (**Только GGUF**, **Без полных весов** и др.) без сброса уже отмеченных файлов. |
| **④** | **Дерево файлов** | Теги `Xet` / `LFS` / `Часть i/n`, точный размер и локальный статус (готово, можно докачать с процентами, не загружено). |
| **⑤** | **Папка сохранения и контроль диска** | Выбор самого свободного несистемного диска; весь кэш Xet хранится внутри `<папка>/.cache/huggingface/`. Проверка места с запасом **1.05×**. |
| **⑥** | **Прогресс и управление** | Скорость (EMA), оставшееся время, мгновенные **Пауза**, **Продолжить**, **Повтор** и **Отмена** через отдельный процесс загрузки. |

---

### 2. Режим страницы автора — пакетная очередь

<p align="center">
  <img src="../assets/screenshots/tutorial-author-en.png" alt="Пакетная загрузка автора" width="96%" />
</p>

| № | Область | Возможности |
| :---: | :--- | :--- |
| **①** | **Автопереход во вкладку** | При вставке ссылки профиля (например, `https://huggingface.co/Qwen`) приложение само открывает пакетную вкладку. |
| **②** | **Типы и фильтр файлов** | Фильтрация по **Моделям, Датасетам, Spaces и Buckets**, а также выбор шаблона файлов внутри каждого репозитория. |
| **③** | **Таблица очереди** | Фоновый подсчёт объёма с автоматической паузой при ограничении 429; снятые галочки запоминаются для каждого автора. |
| **④** | **Управление очередью** | Последовательное скачивание в `<папка>/<автор>/<тип>/<репозиторий>`. |

---

## Скачивание и запуск

Готовые сборки доступны на странице [**GitHub Releases**](../../../releases):

- **Windows 10 / 11 (x64):** установщик `HuggingFaceDownloader-Windows-x64-Setup.exe` и портативный архив `HuggingFaceDownloader-Windows-x64-Portable.zip`.
- **macOS (Apple Silicon):** `HuggingFaceDownloader-macOS-arm64.dmg` / `.zip` (**предварительная сборка сообщества**, собирается и проверяется в облачном раннере GitHub macOS).

> [!IMPORTANT]
> **Первый запуск на macOS:** так как сборка не подписана платным сертификатом Apple, нажмите правой кнопкой → **Открыть** или выполните `xattr -cr /Applications/HuggingFaceDownloader.app`.

<details>
<summary>Запуск из исходников и тесты</summary>

- **Windows:** двойной клик по `run.bat` (нужен Python 3.10+).
- **macOS / Linux:** `./run.sh`
- **Автотесты:** `python -m pytest tests/ -m "not live" -q`

</details>

## Лицензия

Проект распространяется под лицензией [MIT](../LICENSE). Файлы локализации находятся в [`src/hf_downloader/locales/`](../src/hf_downloader/locales/).
