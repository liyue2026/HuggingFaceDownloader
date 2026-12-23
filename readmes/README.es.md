<p align="center">
  <img src="../assets/hero-banner.png" alt="Banner de Hugging Face Downloader" width="100%" />
</p>

<p align="center">
  <strong>Descargador de escritorio multiplataforma rápido y transparente para modelos, conjuntos de datos, Spaces y Buckets de Hugging Face.</strong><br/>
  <sub>Elige cuantizaciones exactas, vincula partes GGUF divididas automáticamente, protege tu disco del sistema y descarga perfiles completos de autores.</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Plataformas-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="Plataformas" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Idiomas-13-F59E0B?style=flat-square" alt="13 Idiomas" />
  <img src="https://img.shields.io/badge/Licencia-MIT-64748B?style=flat-square" alt="MIT" />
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
  <a href="README.fil.md">Tagalog</a> ·
  <strong>Español</strong> ·
  <a href="README.pt-BR.md">Português (Brasil)</a>
</p>

---

> [!NOTE]
> **Herramienta comunitaria de código abierto no oficial** construida sobre `huggingface_hub` y `hf_xet`. Sin telemetría ni servicios ocultos en segundo plano.

## Guía Visual

### 1. Modo de Repositorio Único

<p align="center">
  <img src="../assets/screenshots/tutorial-repo-en.png" alt="Guía de Repositorio Único" width="96%" />
</p>

| Nº | Zona | Función |
| :---: | :--- | :--- |
| **①** | **Barra Superior** | Cambia la **Ruta**, gestiona tu **Token**, abre **Ajustes**, **cambia entre 13 idiomas en vivo sin reiniciar** o alterna entre tema **Claro/Oscuro**. |
| **②** | **Entrada Universal** | Pega cualquier enlace de Hugging Face, un comando `hf download …`, `autor/nombre` o la página de un autor. |
| **③** | **Filtros Inteligentes** | Busca por nombre o cuantización (`Q4_K_M`, `IQ2_XS`) y usa filtros rápidos (**Solo GGUF**, **Omitir pesos completos**) sin perder tus selecciones. |
| **④** | **Árbol Interactivo** | Revisa etiquetas `Xet` / `LFS` / `Parte i/n`, tamaños exactos y estado local (completo, reanudable, pendiente). Las partes GGUF divididas se marcan juntas. |
| **⑤** | **Carpeta Segura y Control de Disco** | Aísla la caché en `<destino>/.cache/huggingface/` y comprueba espacio libre **1.05×** antes de empezar. |
| **⑥** | **Progreso y Control** | **Iniciar**, **Pausar**, **Reanudar**, **Reintentar** o **Cancelar** en cualquier momento mediante un subproceso aislado. |

---

### 2. Modo Página Completa de Autor

<p align="center">
  <img src="../assets/screenshots/tutorial-author-en.png" alt="Guía de Página de Autor" width="96%" />
</p>

| Nº | Zona | Función |
| :---: | :--- | :--- |
| **①** | **Cambio Automático de Pestaña** | Al pegar un perfil (como `https://huggingface.co/Qwen`), cambia automáticamente a la pestaña de lotes. |
| **②** | **Filtros de Tipo y Archivos** | Filtra **Modelos, Datasets, Spaces y Buckets** y define qué archivos descargar de cada repositorio. |
| **③** | **Cola de Repositorios** | Mide tamaños en segundo plano (con espera automática ante límite 429) y recuerda los repositorios desmarcados. |
| **④** | **Controles de Lote** | Descarga secuencialmente en `<carpeta>/<autor>/<tipo>/<repo>`. |

---

## Descarga y Uso

Descarga los paquetes listos para usar en [**GitHub Releases**](../../../releases): Windows (`Setup.exe` / `Portable.zip`) y macOS (`arm64.dmg` / `.zip`, Vista Previa Comunitaria).

> [!IMPORTANT]
> **Primer inicio en macOS:** haz clic derecho en la aplicación → **Abrir**, o ejecuta `xattr -cr /Applications/HuggingFaceDownloader.app` en la Terminal.

<details>
<summary>Ejecutar desde código fuente y pruebas</summary>

- **Windows:** haz doble clic en `run.bat` (requiere Python 3.10+).
- **macOS / Linux:** ejecuta `./run.sh`.
- **Pruebas sin conexión:** `python -m pytest tests/ -m "not live" -q`

</details>

## Licencia

Publicado bajo la [Licencia MIT](../LICENSE). Las traducciones residen en [`src/hf_downloader/locales/`](../src/hf_downloader/locales/).
