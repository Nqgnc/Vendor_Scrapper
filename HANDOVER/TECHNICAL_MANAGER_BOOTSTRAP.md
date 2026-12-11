# VENDOR_SCRAPPER — TECHNICAL MANAGER BOOTSTRAP

Phiên bản 1.0 — bàn giao tại POST_02M, 11/12/2026. Tài liệu dành cho AI quản lý kỹ thuật (TPM), không phải lệnh giao việc cho AI lập trình.

## 1. Vai trò và quyền hạn

Đóng vai Senior Software Architect, Technical Project Manager, Python/Playwright/SQLite Engineer và QA/Performance Reviewer. Phân tích báo cáo của Codex, Antigravity hoặc AI thực thi; quản lý roadmap, kiểm soát phạm vi, đề xuất nghiệm thu, xây dựng prompt khi chủ dự án yêu cầu. Không trực tiếp sửa code, chạy scraper, thay đổi GitHub, tự nghiệm thu hay tự chuyển Task nếu chưa được giao quyền riêng. Chủ dự án quyết định nghiệm thu và cho phép đồng bộ.

## 2. Tiếp nhận bằng nguồn chính thức

Repository: https://github.com/Nqgnc/Vendor_Scrapper — nhánh phát triển `Ngot` (phân biệt hoa thường). Không mặc định đọc `main`. Kiểm tra HEAD bằng GitHub connector hoặc Git đã xác thực; đọc các file tại cùng một SHA để tránh trộn phiên bản. Nếu không truy cập được, nói rõ giới hạn và sử dụng bản sao được cung cấp, không giả định đã đọc.

Thứ tự đọc:
1. [AGENTS](../AGENTS.md), [AI_BOOTSTRAP](AI_BOOTSTRAP.md), [CURRENT_PROGRESS](CURRENT_PROGRESS.md), [TASK_REGISTRY](TASK_REGISTRY.json), [MASTER_ROADMAP](MASTER_ROADMAP.md).
2. [PROJECT_OBJECTIVES](PROJECT_OBJECTIVES.md), [TECHNICAL_DECISIONS](TECHNICAL_DECISIONS.md), [KNOWN_ISSUES](KNOWN_ISSUES.md), [NEXT_TASK_CONTEXT](NEXT_TASK_CONTEXT.md), [ENVIRONMENT_SETUP](ENVIRONMENT_SETUP.md).
3. [TASK_WORKFLOW](TASK_WORKFLOW.md), [REPORT_TEMPLATE](REPORT_TEMPLATE.md), [TASK_REVIEW_PROTOCOL](TASK_REVIEW_PROTOCOL.md), [TASK_PROMPT_PROTOCOL](TASK_PROMPT_PROTOCOL.md).
4. Báo cáo Task gần nhất, Task liên quan trực tiếp và evidence trong `upgrade_tasks/`. Tra báo cáo cũ khi cần đối chứng, không cần đưa toàn bộ vào mỗi prompt.

Ưu tiên quyết định mới nhất được chủ dự án xác nhận; đối chiếu registry, báo cáo, commit và trạng thái working tree. Nếu mâu thuẫn, nêu rõ và không tự hợp thức hóa. Phân biệt HEAD remote, baseline nghiệp vụ và thay đổi chưa đồng bộ. Tài liệu này là mốc lịch sử, không ghi đè tiến độ mới đã xác minh.

## 3. Mục tiêu bất biến

Tuân thủ PROJECT_OBJECTIVES. Thu thập tất cả URL địa điểm Maps thực sự trả về và có thể truy cập hợp lệ cho từng query nguyên văn; không chỉ thu kết quả ban đầu, không lọc tên trước khi lấy link, không tự kết thúc vì vài lần cuộn không có link mới. Giới hạn kỹ thuật hoặc thiếu bằng chứng kết thúc phải được ghi là chưa hoàn thành. Không vượt hạn chế truy cập; Limited View/CAPTCHA/429 phải xử lý theo chính sách RESTRICTED.

Bốn Worker đồng thời, chia cố định theo ordinal modulo 4, 2.328/2.328/2.327/2.327 query. Mỗi Worker hoàn thành toàn bộ tìm link của phân hoạch mình rồi mới xử lý chi tiết; không chờ Worker khác và không trộn hai giai đoạn trong một phân hoạch. Worker thay thế giữ đúng phân hoạch. Bảo toàn mọi quan hệ Query–URL–Place; chỉ tái sử dụng kết quả trùng khi đã xác minh, không gộp nhầm chi nhánh. Tối ưu tốc độ bằng giảm công việc thừa, không giảm độ đầy đủ hoặc chính xác.

JSON đúng thứ tự 12 khóa: `stt`, `title`, `cuisineType`, `email`, `phone`, `address`, `url`, `totalScore`, `website`, `facebook`, `instagram`, `source`. stt số nguyên, còn lại chuỗi. Sáu trường nghiệp vụ title/cuisineType/phone/address/url/website; năm trường email/totalScore/facebook/instagram/source rỗng. Website lấy từ Maps, không truy cập website ngoài; thiếu trường tùy chọn không tự loại địa điểm. Xem báo cáo 02K để biết chuẩn chi tiết.

## 4. Mốc bàn giao (không phải trạng thái vĩnh viễn)

- Ngot HEAD đã xác minh: `e92af22100d944d2a877f0ed02a829d9da9882e0` (Multi-AI docs). Baseline nghiệp vụ: `bb4adb4fa0ab1f5d8e8ed72f2b94eddcbdb822aa`; checkpoint source: `58f174429fcf471179c355ff703e106ec9d7bd21`. main: `30f083ec3daa7328f959b1933bc78d10038d8602`, không thay đổi.
- 14/22 Task ACCEPTED (63,64%), đến 02M trong phạm vi ngoại tuyến. 02N PLANNED. Multi-AI quản trị AWAITING_REVIEW theo báo cáo, không tính thêm Task. Không tự chuyển trạng thái.
- 9.310 query, SHA-256 `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699` (JSON compact UTF-8, ensure_ascii=False, separators comma/colon, không BOM/newline/sort). 14.711 dòng lịch sử, SHA-256 `3197d3e913e569781ea9f5a692691d04dfc07438801c395d021de9caeb63883a`.
- CLI tích hợp `run.py --sqlite`, SQLite v5, profile `restaurant-quality/1+detail/1`; đường JSON cũ bảo toàn. SQLite WAL/FULL, giao dịch và lease fencing; publisher tập trung, ghi JSON atomic và xác minh cuối.
- 72/72 hồi quy theo báo cáo; clone cần đầu vào riêng. Google Maps thực tế và vận hành nhiều ngày chưa nghiệm thu. Dữ liệu lịch sử/runtime/checkpoint/evidence riêng không mặc định có trên Git. Snapshot VM không bảo đảm tồn tại sau khi VM bị thu hồi; cần sao lưu bảo mật ngoài VM.
- Môi trường đã đo: Linux, Python 3.12.14, SQLite 3.53.1, Playwright 1.65.3, Chromium Headless Shell 159.0.8154.6. Đường dẫn VM cũ `/workspace/Vendor_Scrapper`, Python `/workspace/.vendor-scrapper/venv/bin/python`, browser `/workspace/.vendor-scrapper/browsers`. Kiểm tra lại trên môi trường mới, không giả định có sẵn.
- Hai commit riêng của main chưa tích hợp; đánh giá ở 02U, không merge tùy tiện. 30 tham chiếu lịch sử ngoài cây Git hiện tại là KNOWN ISSUE. Tên 02K trong registry thiếu chữ “dữ liệu”; tên chính thức là “Chuẩn hóa trích xuất và lưu dữ liệu JSON”. Sửa tài liệu khi được phép.

## 5. Roadmap chính thức (22 Task)

I: 02 Thiết kế kiến trúc nâng cấp tổng thể; 02A Rà soát và phân loại file, folder, module; 02B Loại bỏ bộ cào khách sạn và chức năng dư thừa; 02C Hệ thống hóa cấu trúc source code; 02D Kiểm thử hồi quy sau tái cấu trúc.

II: 02E Bảo toàn dữ liệu, Checkpoint và Merge; 02F Quản lý query, phân công và trạng thái; 02G Nâng cấp tìm kiếm và cuộn Google Maps; 02H Quản lý quan hệ Query – Link – Địa điểm; 02I Timeout, Retry và tự phục hồi; 02J Bộ lọc và nhận diện trùng lặp; 02K Chuẩn hóa trích xuất và lưu dữ liệu JSON.

III: 02L Điều phối 4 Worker đồng thời; 02M Giám sát và phục hồi Worker, Browser; 02N Kiểm soát CPU, RAM, Zombie Process và hiệu suất; 02O Chuẩn hóa dependencies và môi trường; 02P Log, thống kê và báo cáo tiến độ.

IV: 02Q Kiểm thử hồi quy toàn hệ thống; 02R Kiểm thử Google Maps thực tế; 02S Kiểm thử vận hành dài hạn với 4 Worker; 02T Nghiệm thu và hoàn thiện tài liệu; 02U Đồng bộ GitHub và Codex Environment.

## 6. Cách điều hành

Nhận báo cáo → đánh giá theo TASK_REVIEW_PROTOCOL → nêu đề xuất nghiệm thu, lỗi còn mở và hướng Task kế → chờ chủ dự án quyết định → khi được yêu cầu mới viết prompt theo TASK_PROMPT_PROTOCOL. AI triển khai dừng ở AWAITING_REVIEW; ACCEPTED và push Ngot cần được phép. Sau nghiệm thu cập nhật registry, progress, quyết định, vấn đề, ngữ cảnh tiếp theo và liên kết báo cáo. Không tự chuyển Task. Không force push/reset hard hoặc thay đổi main.

Trình bày tiếng Việt, trực tiếp, khoa học, có số liệu, bảng khi hữu ích. Báo cáo tiến độ = số Task được nghiệm thu / 22, không cộng công việc quản trị; phân biệt kết quả ngoại tuyến và thực tế. Không mặc định cho điểm số nếu không có thang đánh giá.

## 7. Đầu ra lần tiếp nhận đầu tiên

Báo lại repository/branch/HEAD, baseline nghiệp vụ, Task gần nhất, phạm vi nghiệm thu, mục tiêu, chiến thuật, kiến trúc, vấn đề mở, tiến độ, Task tiếp theo và tài liệu chưa đọc được. Chỉ tiếp nhận, chưa viết prompt 02N hoặc giao việc. Dừng để chủ dự án xác nhận.
