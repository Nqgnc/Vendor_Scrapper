# Task 01C – Kiểm định máy ảo cho Google Maps Restaurant Scraper

**Kết luận ngày 10/12/2026.** Máy ảo chạy được Chromium headless và lưu, đọc lại tiến độ trên Linux. Với tải HTML nhỏ, hai worker dùng thêm 339,6 MiB ở đỉnh quan sát và đều kết thúc thành công. Rủi ro thu thiếu đã tái hiện ngay với một worker và không cần lỗi mạng. Khi liên kết thứ hai xuất hiện muộn, worker đánh dấu hoàn tất sau khi chỉ lưu 1/2 liên kết. Vì vậy, dư RAM và HTTP 200 đều chưa đủ để xác nhận đã thu hết kết quả.

**Phạm vi.** Checkout `/workspace/Vendor_Scrapper`, commit `a20b938`. Đối tượng là 9.310 query nhà hàng của `build_full_query_list()`. Các phép đo dùng worker thật, dữ liệu giả trong thư mục riêng, hai lượt kiểm tra tài liệu chính Maps và không chạy bộ query thực. Căn cứ kế thừa gồm [kiến trúc và điều kiện chạy](TASK_01_CODE_UNDERSTANDING.md), [lỗi checkpoint và merge](TASK_01A_DATA_INTEGRITY.md), [selector và bộ lọc](TASK_01B_DATA_QUALITY.md), [chuẩn nghiệp vụ và số query](TASK_01B1_BUSINESS_LOGIC.md).

## 1. Tài nguyên và runtime

| Hạng mục | Quan sát tại máy được giao |
|---|---|
| Hệ điều hành, CPU | Debian 13, Linux 6.18.64 x86_64. `nproc=5`, cpuset 0–4. Cgroup v2 `cpu.max=400000 100000` cấp tối đa tương đương **4 lõi** theo chu kỳ 100 ms. |
| RAM | `free -m` thấy 18.007 MiB tổng, 17.383 MiB khả dụng tại lần đọc, swap hệ thống 0. Cgroup `memory.max=17179869184` (16 GiB), `memory.current` ban đầu 76,9 MiB. Sau thử, `memory.events` có 0 lần OOM và 0 lần OOM kill. |
| Lưu trữ | `df -B1 /workspace` còn 31.997.259.776 byte trên overlay. Workspace và /tmp cùng mount gốc, /dev/shm có 8,8 GiB. Dự án hiện chiếm 56 MiB theo `du -sh`; chưa đo nhu cầu đĩa cho cả 9.310 query. |
| Tiến trình và file mở | Ban đầu `pids.current=74` tác vụ, `pids.max=max` ở cgroup đang đọc. Giới hạn mềm của shell là 71.955 tiến trình/người dùng, 16.384 mô tả file/tiến trình. Kernel `pid_max=4194304`. |
| Python | `/workspace/.vendor-scrapper/venv/bin/python`, CPython 3.12.14. `uv pip check --offline` xác nhận 8 gói tương thích. Venv không chứa module pip. |
| Dependency đã đo | Playwright 1.65.3, greenlet 3.5.6, pandas 3.1.2, numpy 2.5.5, openpyxl 3.1.5, python-dateutil 4.0.0, et-xmlfile 2.0.0, tzdata 2026.6 theo `uv pip freeze`. Danh sách này mô tả venv chung của dự án. |
| Browser | Đặt `PLAYWRIGHT_BROWSERS_PATH=/workspace/.vendor-scrapper/browsers`. Cache có Chromium và headless shell revision 1255, ffmpeg revision 1013. Worker báo Chromium **159.0.8154.6**. `ldd` trên headless shell có 0 thư viện báo “not found”. Shell đầu phiên chưa đặt biến cache. |

## 2. Mạng và Google Maps

Chỉ kiểm tra `https://www.google.com/maps`. Chính sách Cloud báo `unrestricted / enforced`. Shell có proxy HTTP(S). Giữ nguyên proxy và kiểm tra chứng chỉ theo cấu hình hiện hữu.

| Phép đo | Kết quả | Ý nghĩa |
|---|---|---|
| DNS hệ điều hành | Một lần `socket.getaddrinfo("www.google.com",443)` trả 16 địa chỉ phân biệt trong 5.015,8 ms. | Đã phân giải được tên. Mẫu đơn không cho biết tỷ lệ DNS chậm hoặc DNS lỗi của worker. |
| HTTPS qua curl | CONNECT 200, HTTP 200, 222.538 byte, xác minh TLS trả 0. Mốc cộng dồn từ lúc bắt đầu lần lượt là DNS 0,26 ms, TCP 1,02 ms, TLS 18,36 ms, byte đầu 192,47 ms, hoàn tất 212,56 ms. | Thời gian DNS của curl ở đường qua proxy không tương đương phép phân giải tên Google tại máy. |
| Playwright headless | Một điều hướng tài liệu chính, các request phụ bị chặn trong phép thử. HTTP 200, tiêu đề “Google Maps”, DOMContentLoaded sau 256 ms, TLS 1.3, subject www.google.com, issuer openai.com. | Xác nhận Chromium nhận HTML qua đường TLS hiện có. Phép đo không tải feed, không thử tìm kiếm, phân trang hoặc chi tiết địa điểm. |

Hai lượt HTTP trên không cho phân bố độ trễ, tỷ lệ 429, CAPTCHA, lỗi TLS gián đoạn hoặc tốc độ tải JavaScript của Maps. Chưa có bằng chứng quy các timeout trong dữ liệu cũ cho mạng của máy này.

## 3. Chi phí và vòng đời Browser theo số worker

Mỗi tiến trình gọi hàm gốc `scrape_google_maps_multi` với một query giả, một link và một trang chi tiết HTML. Playwright trả HTML ngay trong tiến trình bằng route, không gửi request ra ngoài. Mỗi worker dùng một browser trắng, một context, một page; đi hết hai bước và ghi JSON, cờ, danh sách link. Khởi động đồng thời để quan sát tải đỉnh; bộ điều phối thật khởi động cách nhau 2 giây. [Khởi tạo và đóng browser](../map_scraper_restaurant.py#L705) · [Cách tạo worker](../run.py#L251)

| Worker | Thời gian cả nhóm | RAM cgroup nền → đỉnh (tăng), MiB | CPU cả cgroup, giây | Chu kỳ bị throttle tăng | Tiến trình cây worker ở đỉnh | Worker exit 0 |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 8,12 s | 95,6 → 265,1 (+169,5) | 1,58 | 0 | 8 | 1/1 |
| 2 | 8,17 s | 95,9 → 435,4 (+339,6) | 2,90 | 1 | 16 | 2/2 |
| 4 | 8,40 s | 95,9 → 777,8 (+681,8) | 5,03 | 7 | 32 | 4/4 |

Đọc `memory.current` và cây hậu duệ qua /proc mỗi khoảng 100 ms, lấy chênh `cpu.stat` đầu/cuối. Đây là đỉnh **quan sát** trong một lượt so sánh mỗi cấu hình. RAM cgroup gồm cả tiến trình nền. Mỗi worker thu 1/1 dòng. Sau khi đóng, cây tiến trình đã theo dõi còn lần lượt **2, 4, 8 tiến trình zombie**, RSS 0; không thấy hậu duệ còn chạy. Kiểm tra lại mẫu PID cho thấy trạng thái Z, PPID 1. RAM hoạt động đã được giải phóng nhưng chưa xác minh khi nào PID 1 thu hồi các PID này. Mẫu kéo dài khoảng 8 giây không đánh giá được rò bộ nhớ trong nhiều giờ, profile đăng nhập hoặc nhiều nghìn link tích lũy.

## 4. Phân biệt nguyên nhân dừng sớm, timeout và mất tiến độ

| Quan sát | Phân loại và hệ quả |
|---|---|
| HTML giả có A ngay, thêm B sau bộ hẹn giờ 8 s. Trang đối chứng có 1 link ban đầu và thấy 2 sau 8,44 s. Worker trên cùng HTML ghi 1 link, 1 khóa, 1 dòng, cờ completed. | **Lỗi tiêu chí kết thúc đã tái hiện.** Worker đếm số URL mới được chấp nhận. Sau 4 lần đếm không tăng thì dừng, giữa các lần cuộn ngủ 1,2 s. Khóa trùng hoặc kết quả bị lọc cũng không làm số đếm tăng. B bị bỏ dù browser hoạt động. [Vòng cuộn và ghi cờ](../map_scraper_restaurant.py#L791) |
| Điều hướng đợi DOMContentLoaded tối đa 20 s/lần. Feed có 8 s, tiêu đề có 4 s. Hết thời gian chờ selector, code vẫn tiếp tục. | **Nguồn gây chậm chưa xác định trên Maps thật.** Phải đo riêng kết nối, tải trang, thời điểm xuất hiện feed và link mới. Tải JavaScript muộn, selector đổi và CPU bị throttle có thể cho biểu hiện giống nhau. Chỉ tái hiện tải muộn bằng fixture. [Điều hướng query](../map_scraper_restaurant.py#L772) · [Trang chi tiết](../map_scraper_restaurant.py#L913) |
| Task 01A T01, T02, T04, T08, T09: hết retry hoặc ngắt giữa cờ và dữ liệu làm mất phần việc. T20a/b: tổng lỗi có thể bị merge ghi đè. Task 01B E3: HTML có trường nhưng selector đọc rỗng. | **Lỗi xử lý trong source đã kiểm chứng ở task trước.** Mạng hoặc browser có thể kích hoạt nhánh lỗi. Thêm CPU, RAM hay worker không sửa cách ghi trạng thái, merge hoặc selector. |

## 5. Ngắt phiên, checkpoint, log và chuyển máy

**Thử SIGINT và phục hồi.** Một worker xử lý A, B giả. Gửi SIGINT trong lúc mở A. Worker hoàn tất A, exit 0, lưu hai link, một dòng, một khóa A, chỉ mục 0, trạng thái bước 2 và không tạo .done. Đã chép 4 file (output, cờ, link, log 2.370 byte) từ thư mục thử sang thư mục mới trong /workspace/scratch và so khớp từng byte. Tiến trình mới dùng cùng cấu hình chỉ mở B; sau đó có **2/2 dòng, 2 khóa phân biệt, chỉ mục 1, một .done**. Log tồn tại vì bộ thử chuyển stdout/stderr ra file và flush. Nhánh scrape của run.py dùng Popen kế thừa terminal; muốn giữ nhật ký qua đóng terminal cần chuyển luồng ra file ngay từ đầu. [Tạo tiến trình](../run.py#L263) · [Ghi khi ngắt](../map_scraper_restaurant.py#L1125)

**Giới hạn của phép thử.** Chép giữa hai thư mục trên cùng VM xác minh tính di chuyển của bộ file thử. Chưa tắt, tái tạo VM hoặc tháo volume. Overlay và os.replace không xác lập cam kết lưu bền qua hủy máy. Ba hàm ghi thay từng file qua .tmp và os.replace, không có fsync hay giao dịch chung. SIGKILL và sự cố giữa các lần ghi đã có bằng chứng tại Task 01A. [Ghi dữ liệu](../map_scraper_restaurant.py#L474) · [Ghi link](../map_scraper_restaurant.py#L507) · [Ghi cờ](../map_scraper_restaurant.py#L571)

**Điều kiện chuyển máy**

1. Giữ đúng revision source và chế độ restaurant. Dừng ghi trước khi chụp bản sao. Mang theo file tổng, crawl_data/ (kể cả .merged, .done nếu có), links_workers/, Flag_Worker/, các file query từng worker còn tồn tại và log riêng. Bảo toàn bản tốt trước merge. Kiểm tra byte/hash, JSON, số khóa, thứ tự link, chỉ mục và dữ liệu mỗi worker. Kiểm tra khóa .lock còn sót theo T23 của Task 01A trước khi cho phép merge.
2. Giữ nguyên số worker, thứ tự query, cách chia/đảo thứ tự, tên output và thư mục làm việc tương ứng. Cờ phụ thuộc ID worker; T12–T15 của Task 01A đã chứng minh đổi cấu hình có thể bỏ sót. Hai cờ gốc ở checkout đã ở trạng thái hoàn tất theo Task 01. Dùng thư mục riêng cho lần xác minh sạch.
3. Chuẩn bị Linux tương thích, Python, các phiên bản package và revision browser đã ghi ở mục 1. Venv hiện chiếm 271 MiB, cache browser 700 MiB. Python trong venv là symlink tuyệt đối tới runtime Codex; sao chép riêng venv có thể để lại liên kết hỏng. Checkout chưa có manifest/lock dependencies được Git theo dõi. Trên máy đích, xác minh interpreter, import, uv pip check, ldd, quyền ghi, cache, kiểm tra TLS và khởi chạy/đóng thử một worker offline trước khi resume.
4. Log và trạng thái đang chạy cần được lưu cùng bản sao trên nơi lưu trữ có thời hạn giữ dữ liệu đã xác nhận. Chưa thực hiện chuyển sang VM thứ hai hay xác nhận chính sách giữ dữ liệu khi hủy VM. Không có chrome_profile_master trong checkout hiện tại; thử nghiệm chỉ bao phủ headless không đăng nhập.

## 6. Cấu hình đề xuất và phạm vi Task 01D

**Cho lần thử thực địa đầu tiên:** dùng **1 worker headless, --no-auth**, venv và cache ở mục 1, thư mục trạng thái mới và log ghi ra file. Cấu hình này đã chạy hết vòng đời, không ghi nhận chu kỳ CPU bị throttle trong lượt đo. **2 worker** là ứng viên tiếp theo nếu lần thử 1 worker đối soát đủ link và khóa; đã đo được mức tăng khoảng 340 MiB trên fixture. Chưa có căn cứ chọn 4 worker cho Maps thật hoặc dự báo thời gian thu đủ 9.310 query. Mọi thay đổi số worker cần bộ trạng thái riêng.

**Đề xuất Task 01D, chờ phê duyệt.** Chọn một query nguyên văn từ bộ chuẩn. Với 1 worker, ghi thời gian điều hướng, feed đầu, từng lần cuộn, số link DOM, khóa mới, lý do dừng và dấu hiệu cuối danh sách. Đối chứng bằng quan sát cùng feed sau cửa sổ dừng của worker. Chọn tối đa hai link để đối chiếu khóa, dữ liệu trên Maps, JSON, cờ và log. Ghi riêng HTTP lỗi, timeout, consent hoặc CAPTCHA; dừng phép thử khi bị giới hạn truy cập. Chỉ sau khi mẫu đầu đối soát được mới cân nhắc mẫu 2 worker độc lập. Kết quả 01C chưa xác nhận tỷ lệ thu đủ trên Maps, độ ổn định nhiều giờ hoặc độ bền dữ liệu sau hủy VM.
