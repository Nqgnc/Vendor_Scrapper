# Hướng Dẫn Cài Đặt & Chạy Trên macOS (Nhánh `Mac`)

## 1. Yêu cầu trên máy Mac
- **macOS** (hỗ trợ cả chip Apple Silicon M1/M2/M3/M4 và Intel).
- **Python 3.10 trở lên**:
  - Khuyên dùng Homebrew: `brew install python`
  - Hoặc tải bản cài đặt chính thức tại: https://www.python.org/downloads/macos/

---

## 2. Cài đặt lần đầu (chỉ làm 1 lần)
1. Mở **Terminal** tại thư mục dự án (hoặc kéo thư mục vào cửa sổ Terminal sau lệnh `cd `).
2. Cấp quyền chạy và mở khóa file (nếu tải dạng `.zip` hoặc AirDrop):
   ```bash
   chmod +x cai_dat_mac.command menu_mac.command
   xattr -dr com.apple.quarantine .
   ```
3. Chạy cài đặt tự động:
   ```bash
   ./cai_dat_mac.command
   ```
   *(Script sẽ tự tạo môi trường ảo `.venv`, cài toàn bộ thư viện trong `requirements.txt` và tải Chromium cho Playwright).*

---

## 3. Kích hoạt tài khoản Google & Bắt đầu cào
1. Mở menu điều khiển (click đúp `menu_mac.command` trong Finder hoặc chạy `./menu_mac.command` trong Terminal).
2. Chọn **`[9]`** để đăng nhập tài khoản Google Maps lần đầu trên máy Mac (tạo `chrome_profile_master` mới tương thích macOS Keychain).
3. Chọn **`[1]`–`[4]`** để bắt đầu cào dữ liệu (menu đã tự động bật `caffeinate -i` để máy Mac không bị sleep giữa chừng).

---

## 4. Theo dõi log & dừng an toàn
- Khi chạy nhiều worker trên macOS, log chi tiết của từng worker được lưu riêng trong thư mục `logs/` (ví dụ `logs/scrape_restaurant_worker_1.log`).
- Để xem log trực tiếp trong Terminal khác:
  ```bash
  tail -f logs/scrape_restaurant_worker_1.log
  ```
- Nhấn **`Ctrl + C`** trong cửa sổ `menu_mac.command` để gửi tín hiệu dừng mềm cho các worker lưu tiến độ và gộp dữ liệu an toàn.
