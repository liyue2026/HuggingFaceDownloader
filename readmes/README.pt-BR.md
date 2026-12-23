<p align="center">
  <img src="../assets/hero-banner.png" alt="Banner do Hugging Face Downloader" width="100%" />
</p>

<p align="center">
  <strong>Downloader de desktop multiplataforma rápido e transparente para modelos, datasets, Spaces e Buckets do Hugging Face.</strong><br/>
  <sub>Escolha quantizações exatas, vincule partes GGUF divididas automaticamente, proteja seu disco do sistema e baixe perfis inteiros de autores.</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Plataformas-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="Plataformas" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Idiomas-13-F59E0B?style=flat-square" alt="13 Idiomas" />
  <img src="https://img.shields.io/badge/Licença-MIT-64748B?style=flat-square" alt="MIT" />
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
  <a href="README.es.md">Español</a> ·
  <strong>Português (Brasil)</strong>
</p>

---

> [!NOTE]
> **Ferramenta comunitária de código aberto não oficial** construída sobre `huggingface_hub` e `hf_xet`. Sem telemetria e sem serviços ocultos em segundo plano.

## Guia Visual

### 1. Modo Repositório Único

<p align="center">
  <img src="../assets/screenshots/tutorial-repo-en.png" alt="Guia de Repositório Único" width="96%" />
</p>

| Nº | Área | O que faz |
| :---: | :--- | :--- |
| **①** | **Barra Superior** | Alterne a **Rota**, configure o **Token**, abra **Configurações**, **mude entre 13 idiomas ao vivo sem reiniciar** ou alterne o tema **Claro/Escuro**. |
| **②** | **Entrada Universal** | Cole qualquer link do Hugging Face, comando `hf download …`, `autor/nome` ou link de perfil de autor. |
| **③** | **Filtros Inteligentes** | Filtre por nome ou quantização (`Q4_K_M`, `IQ2_XS`) e use predefinições rápidas (**Apenas GGUF**, **Ignorar pesos completos**) sem perder itens marcados. |
| **④** | **Árvore de Arquivos** | Veja etiquetas `Xet` / `LFS` / `Parte i/n`, tamanhos exatos e status local. Arquivos GGUF divididos são vinculados automaticamente. |
| **⑤** | **Pasta Segura e Espaço em Disco** | Cache isolado em `<destino>/.cache/huggingface/` com verificação de **1.05×** do espaço livre antes de baixar. |
| **⑥** | **Progresso e Controles** | **Iniciar**, **Pausar**, **Retomar**, **Tentar falhas** ou **Cancelar** a qualquer instante via subprocesso isolado. |

---

### 2. Modo Página Completa do Autor

<p align="center">
  <img src="../assets/screenshots/tutorial-author-en.png" alt="Guia da Página do Autor" width="96%" />
</p>

| Nº | Área | O que faz |
| :---: | :--- | :--- |
| **①** | **Troca Automática de Aba** | Colar o link de um autor (como `https://huggingface.co/Qwen`) abre automaticamente a aba de lote. |
| **②** | **Tipos e Predefinições** | Filtre **Modelos, Datasets, Spaces e Buckets** e escolha quais arquivos baixar de cada repositório. |
| **③** | **Tabela da Fila** | Mede tamanhos em segundo plano (com espera automática em limite 429) e memoriza itens desmarcados. |
| **④** | **Controles do Lote** | Baixa sequencialmente em `<pasta>/<autor>/<tipo>/<repo>`. |

---

## Baixar e Executar

Baixe pacotes prontos em [**GitHub Releases**](../../../releases): Windows (`Setup.exe` / `Portable.zip`) e macOS (`arm64.dmg` / `.zip`, Prévia da Comunidade).

> [!IMPORTANT]
> **Primeira execução no macOS:** clique com o botão direito no app → **Abrir**, ou execute `xattr -cr /Applications/HuggingFaceDownloader.app` no Terminal.

<details>
<summary>Executar pelo código-fonte e testes</summary>

- **Windows:** clique duas vezes em `run.bat` (requer Python 3.10+).
- **macOS / Linux:** execute `./run.sh`.
- **Testes offline:** `python -m pytest tests/ -m "not live" -q`

</details>

## Licença

Distribuído sob a [Licença MIT](../LICENSE). As traduções ficam em [`src/hf_downloader/locales/`](../src/hf_downloader/locales/).
