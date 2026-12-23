<p align="center">
  <img src="../assets/hero-banner.png" alt="Hugging Face Downloader बैनर" width="100%" />
</p>

<p align="center">
  <strong>Hugging Face मॉडल, डेटासेट, Space और Bucket के लिए तेज़, सुरक्षित और क्रॉस-प्लेटफ़ॉर्म डेस्कटॉप डाउनलोडर।</strong><br/>
  <sub>सटीक क्वांटाइज़ेशन चुनें, स्प्लिट GGUF फ़ाइलों को साथ जोड़ें, सिस्टम ड्राइव को साफ़ रखें, और पूरे लेखक पेज को एक साथ डाउनलोड करें।</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/प्लेटफ़ॉर्म-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="प्लेटफ़ॉर्म" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/भाषाएँ-13-F59E0B?style=flat-square" alt="13 भाषाएँ" />
  <img src="https://img.shields.io/badge/लाइसेंस-MIT-64748B?style=flat-square" alt="MIT" />
</p>

<p align="center">
  <a href="../README.md">English</a> ·
  <a href="../README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.ru.md">Русский</a> ·
  <strong>हिन्दी</strong> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ms.md">Bahasa Melayu</a> ·
  <a href="README.fil.md">Tagalog</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português (Brasil)</a>
</p>

---

> [!NOTE]
> आधिकारिक `huggingface_hub` और `hf_xet` पर आधारित **अनौपचारिक ओपन-सोर्स टूल**। कोई टेलीमेट्री या छिपी बैकग्राउंड सेवा नहीं है।

## विज़ुअल गाइड

### 1. सिंगल रिपॉज़िटरी मोड

<p align="center">
  <img src="../assets/screenshots/tutorial-repo-en.png" alt="सिंगल रिपॉज़िटरी गाइड" width="96%" />
</p>

| क्रमांक | भाग | उपयोग |
| :---: | :--- | :--- |
| **①** | **ऊपरी टूलबार** | **रूट** (`Auto` / `Official` / `China mirror` / `Custom`), **Token**, **सेटिंग्स**, **बिना रीस्टार्ट के 13 भाषाओं में तुरंत स्विच**, और **लाइट/डार्क थीम**। |
| **②** | **यूनिवर्सल इनपुट** | कोई भी Hugging Face लिंक, `hf download …` कमांड, `owner/name` या लेखक का प्रोफ़ाइल लिंक पेस्ट करें। |
| **③** | **स्मार्ट फ़िल्टर** | नाम या क्वांटाइज़ेशन (`Q4_K_M`, `IQ2_XS`) से खोजें और **GGUF only** जैसे फ़िल्टर इस्तेमाल करें (चुनी हुई फ़ाइलें सुरक्षित रहती हैं)। |
| **④** | **इंटरैक्टिव फ़ाइल ट्री** | `Xet` / `LFS` / `Part i/n` टैग, आकार और लोकल रेज़्यूमे स्थिति देखें। स्प्लिट GGUF का एक हिस्सा चुनने पर सभी हिस्से साथ चुने जाते हैं। |
| **⑤** | **सेव फ़ोल्डर और डिस्क जांच** | सारा कैश `<सेव फ़ोल्डर>/.cache/huggingface/` में रहता है और डाउनलोड से पहले **1.05×** खाली जगह की जांच होती है। |
| **⑥** | **प्रगति और नियंत्रण** | अलग डाउनलोड सबप्रोसेस के साथ तुरंत **शुरू**, **रोकें**, **जारी रखें**, **दोबारा प्रयास** या **रद्द** करें। |

---

### 2. लेखक पेज बैच मोड

<p align="center">
  <img src="../assets/screenshots/tutorial-author-en.png" alt="लेखक बैच गाइड" width="96%" />
</p>

| क्रमांक | भाग | उपयोग |
| :---: | :--- | :--- |
| **①** | **ऑटो टैब स्विच** | लेखक लिंक (`https://huggingface.co/Qwen`) पेस्ट करते ही बैच टैब अपने आप खुल जाता है। |
| **②** | **प्रकार और फ़ाइल प्रीसेट** | मॉडल, डेटासेट, Space और Bucket फ़िल्टर करें और हर रिपॉज़िटरी के लिए फ़ाइल प्रीसेट चुनें। |
| **③** | **कतार तालिका** | बैकग्राउंड में आकार गिनता है (429 लिमिट पर अपने आप रुककर फिर प्रयास करता है)। |
| **④** | **बैच नियंत्रण** | `<सेव फ़ोल्डर>/<लेखक>/<प्रकार>/<रिपॉज़िटरी>` में क्रम से डाउनलोड करता है। |

---

## डाउनलोड और इंस्टॉल

[**GitHub Releases**](../../../releases) से Windows (`Setup.exe` / `Portable.zip`) और macOS (`arm64.dmg` / `.zip`, कम्युनिटी प्रीव्यू) बिल्ड डाउनलोड करें।

> [!IMPORTANT]
> **macOS पर पहली बार खोलते समय:** यदि बिना सर्टिफिकेट वाली ऐप के कारण चेतावनी आए, तो राइट-क्लिक → **Open** चुनें या टर्मिनल में `xattr -cr /Applications/HuggingFaceDownloader.app` चलाएँ।

<details>
<summary>सोर्स कोड से चलाएँ</summary>

- **Windows:** `run.bat` पर डबल-क्लिक करें (Python 3.10+ आवश्यक)।
- **macOS / Linux:** `./run.sh` चलाएँ।
- **ऑफ़लाइन टेस्ट:** `python -m pytest tests/ -m "not live" -q`

</details>

## लाइसेंस

[MIT License](../LICENSE) के अंतर्गत उपलब्ध। अनुवाद फ़ाइलें [`src/hf_downloader/locales/`](../src/hf_downloader/locales/) में हैं।
