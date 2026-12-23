<p align="center">
  <img src="../assets/hero-banner.png" alt="Banner Hugging Face Downloader" width="100%" />
</p>

<p align="center">
  <strong>Trình tải xuống Hugging Face đa nền tảng nhanh, minh bạch cho mô hình, tập dữ liệu, Space và Bucket.</strong><br/>
  <sub>Chọn đúng bản lượng tử hóa, tự động liên kết các phần GGUF chia nhỏ, giữ ổ hệ thống sạch sẽ và tải hàng loạt cả trang tác giả.</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Nền%20tảng-Windows%20%7C%20macOS%20%7C%20Linux-2563EB?style=flat-square" alt="Nền tảng" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-10B981?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Ngôn%20ngữ-13-F59E0B?style=flat-square" alt="13 ngôn ngữ" />
  <img src="https://img.shields.io/badge/Giấy%20phép-MIT-64748B?style=flat-square" alt="MIT" />
</p>

<p align="center">
  <a href="../README.md">English</a> ·
  <a href="../README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.hi.md">हिन्दी</a> ·
  <strong>Tiếng Việt</strong> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ms.md">Bahasa Melayu</a> ·
  <a href="README.fil.md">Tagalog</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português (Brasil)</a>
</p>

---

> [!NOTE]
> **Công cụ mã nguồn mở không chính thức** xây dựng trên `huggingface_hub` và `hf_xet`. Không thu thập dữ liệu, không dịch vụ chạy ngầm.

## Hướng dẫn trực quan

### 1. Chế độ một kho lưu trữ

<p align="center">
  <img src="../assets/screenshots/tutorial-repo-en.png" alt="Hướng dẫn một kho" width="96%" />
</p>

| Số | Khu vực | Chức năng |
| :---: | :--- | :--- |
| **①** | **Thanh công cụ trên** | Đổi **Tuyến** (`Tự động` / `Chính thức` / `Mirror Trung Quốc` / `Tùy chỉnh`), cấu hình **Token**, **Cài đặt**, **đổi ngay 13 ngôn ngữ không cần khởi động lại** và đổi **giao diện Sáng/Tối**. |
| **②** | **Ô nhập đa năng** | Dán bất kỳ liên kết Hugging Face, lệnh `hf download …`, `tác_giả/tên_kho` hoặc trang tác giả. |
| **③** | **Bộ lọc thông minh & ghép phần** | Tìm theo tên hoặc mức lượng tử hóa (`Q4_K_M`, `IQ2_XS`), dùng nút lọc nhanh (**Chỉ GGUF**, **Bỏ trọng số gốc**, …) mà không mất các mục đã chọn. |
| **④** | **Cây thư mục tương tác** | Xem thẻ `Xet` / `LFS` / `Phần i/n`, dung lượng và trạng thái cục bộ (đã đủ, tải tiếp từ phần dở, chưa tải). |
| **⑤** | **Thư mục lưu & kiểm tra ổ đĩa** | Cách ly cache vào `<thư mục>/.cache/huggingface/` và kiểm tra dung lượng trống **1.05×** trước khi tải. |
| **⑥** | **Tiến trình & điều khiển** | Tốc độ EMA, thời gian còn lại, hỗ trợ **Bắt đầu**, **Tạm dừng**, **Tiếp tục**, **Thử lại lỗi** và **Hủy** thông qua tiến trình con độc lập. |

---

### 2. Chế độ tải cả trang tác giả

<p align="center">
  <img src="../assets/screenshots/tutorial-author-en.png" alt="Hướng dẫn tải trang tác giả" width="96%" />
</p>

| Số | Khu vực | Chức năng |
| :---: | :--- | :--- |
| **①** | **Tự động chuyển tab** | Dán liên kết trang tác giả (ví dụ `https://huggingface.co/Qwen`) để tự mở tab tải hàng loạt. |
| **②** | **Lọc loại & tệp mỗi kho** | Lọc **Mô hình, Bộ dữ liệu, Space, Bucket** và chọn quy tắc tệp cho từng kho (ví dụ **Chỉ GGUF**). |
| **③** | **Bảng hàng đợi** | Tự đo dung lượng nền (tự chờ khi gặp giới hạn 429) và nhớ các kho đã bỏ chọn theo từng tác giả. |
| **④** | **Điều khiển hàng đợi** | Tải tuần tự vào `<thư mục lưu>/<tác giả>/<loại>/<tên kho>`. |

---

## Tải về & Chạy thử

Tải bản đóng gói tại [**GitHub Releases**](../../../releases): Windows (`Setup.exe` / `Portable.zip`) hoặc macOS (`arm64.dmg` / `.zip`, bản xem trước cộng đồng).

> [!IMPORTANT]
> **Lần đầu mở trên macOS:** nếu hệ thống báo chưa xác minh nhà phát triển, hãy nhấp chuột phải → **Mở** hoặc chạy `xattr -cr /Applications/HuggingFaceDownloader.app` trong Terminal.

<details>
<summary>Chạy từ mã nguồn & kiểm thử</summary>

- **Windows:** nhấp đúp `run.bat` (cần Python 3.10+).
- **macOS / Linux:** chạy `./run.sh`.
- **Kiểm thử ngoại tuyến:** `python -m pytest tests/ -m "not live" -q`

</details>

## Giấy phép

Phát hành theo [Giấy phép MIT](../LICENSE). Các tệp dịch nằm trong [`src/hf_downloader/locales/`](../src/hf_downloader/locales/).
