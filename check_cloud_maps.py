"""Check Google Maps connectivity using the environment's configured proxy."""

import shutil
import subprocess
import sys


MAPS_URL = "https://www.google.com/maps/search/hotel"


def main():
    curl = shutil.which("curl")
    if curl is None:
        print("Không tìm thấy curl trong môi trường hiện tại.", file=sys.stderr)
        return 2

    result = subprocess.run(
        [
            curl, "--silent", "--show-error", "--max-time", "20",
            "--output", "NUL" if sys.platform == "win32" else "/dev/null",
            "--write-out", "%{http_connect} %{response_code}", MAPS_URL,
        ],
        capture_output=True,
        text=True,
    )
    connect_code, _, http_code = result.stdout.strip().partition(" ")
    print(f"Proxy CONNECT: {connect_code or 'không rõ'} | Google Maps HTTP: {http_code or 'không rõ'}")

    if connect_code == "403":
        print(
            "Proxy Cloud từ chối www.google.com. Trong cấu hình môi trường Codex Cloud, "
            "kiểm tra Additional allowed domains, Republish và mở tác vụ mới. "
            "Nếu vẫn bị từ chối, yêu cầu quản trị viên kiểm tra chính sách mạng.",
            file=sys.stderr,
        )
        return 3

    if result.returncode:
        print(result.stderr.strip() or f"curl thoát với mã {result.returncode}.", file=sys.stderr)
        return 2

    if http_code.startswith(("2", "3")):
        print("Đã nhận phản hồi HTTP từ Google Maps. Hãy kiểm tra trang bằng Chromium trước khi scrape.")
        return 0

    print("Google Maps trả về mã HTTP không thành công.", file=sys.stderr)
    return 4


if __name__ == "__main__":
    sys.exit(main())
