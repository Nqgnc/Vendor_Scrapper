import os
import sys
import asyncio
from playwright.async_api import async_playwright

if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILE_DIR = os.path.join(BASE_DIR, "chrome_profile_master")
FLAG_FILE = os.path.join(PROFILE_DIR, ".activated")


async def main():
    os.makedirs(PROFILE_DIR, exist_ok=True)
    print("=" * 65)
    print("  KÍCH HOẠT TÀI KHOẢN GOOGLE CHO HỆ THỐNG CÀO DỮ LIỆU")
    print(f"  Thư mục profile gốc: {PROFILE_DIR}")
    print("=" * 65)

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
            ignore_default_args=["--enable-automation"],
        )

        page = context.pages[0] if context.pages else await context.new_page()

        print("\n[*] Đang mở Google Maps để kiểm tra & đăng nhập tài khoản...")
        await page.goto("https://www.google.com/maps", wait_until="domcontentloaded", timeout=30000)

        print("\n" + "-" * 65)
        print("BƯỚC 1: Trên cửa sổ Chromium, nếu chưa đăng nhập hãy bấm 'Đăng nhập'")
        print("        (hoặc chọn tài khoản Google của bạn nếu có sẵn trong danh sách).")
        print("BƯỚC 2: Hoàn tất đăng nhập & xác minh 2 bước (nếu có).")
        print("BƯỚC 3: Đảm bảo bạn ĐÃ THẤY AVATAR TÀI KHOẢN ở góc trên bên phải")
        print("        của trang Google Maps, rồi mới quay lại đây nhấn [ENTER].")
        print("-" * 65 + "\n")

        input("Nhấn phím [ENTER] sau khi thấy Avatar tài khoản trên Google Maps...")

        # Lưu thêm một nhịp chờ ngắn để Chromium flush cookies xuống đĩa
        await page.wait_for_timeout(2000)

        with open(FLAG_FILE, "w", encoding="utf-8") as f:
            f.write("activated")

        print("\n" + "=" * 65)
        print("  KÍCH HOẠT THÀNH CÔNG!")
        print(f"  Đã lưu phiên Google Maps tại: {PROFILE_DIR}")
        print("  Từ giờ mỗi lần chạy hệ thống sẽ nhận tài khoản ngay lập tức.")
        print("=" * 65)

        await context.close()


if __name__ == "__main__":
    asyncio.run(main())
