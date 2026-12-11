# Bố trí mã nguồn và dữ liệu

| Đường dẫn | Vai trò |
|---|---|
| run.py → restaurant/orchestrator.py | CLI, chia query, chạy subprocess và merge hiện hành |
| restaurant/queries.py | Danh sách query chuẩn và thứ tự |
| restaurant/maps_scraper.py | Hai bước tìm link và đọc chi tiết, ghi tiến độ theo worker |
| restaurant/filters.py, restaurant/identity.py | Quy tắc F&B, xử lý tên và định danh URL |
| config/paths.py | Xác định gốc dự án từ vị trí package và xây đường dẫn dùng chung |
| data/ | Tổng data_restaurants.json và workbook khi xuất Excel |
| runtime/ | Flag_Worker/, links_workers/, crawl_data/, file query tạm và profile tùy chọn |
| tools/ | Export Excel, thống kê và đăng nhập |
| tests/ | Fixture HTML qua Playwright offline và kiểm tra CLI/end-to-end |
| upgrade_tasks/ | Báo cáo kỹ thuật và bằng chứng lịch sử theo từng task |

Khi tiếp tục phiên, sử dụng cùng bộ query, số worker và đích xuất. Giữ tổng, file worker, link và cờ cùng một lần sao lưu. Thư mục chạy lệnh có thể khác gốc dự án. Đối số --output tương đối được hiểu từ gốc dự án; tên chuẩn data_restaurants.json trỏ đến data/data_restaurants.json. Đổi --output không tạo một phiên checkpoint độc lập.

Trước khi ghi, worker và điều phối kiểm tra các thư mục data/, runtime/Flag_Worker/, runtime/links_workers/ và runtime/crawl_data/. Nếu gặp thư mục thiếu hoặc bộ trạng thái cũ ở gốc, chương trình dừng để người vận hành kiểm tra vị trí. Khi khôi phục, giải nén và đối chiếu cờ, link, worker và tổng trước khi chạy tiếp. Kiểm thử ngoại tuyến dùng bản sao source cùng thư mục riêng. Các harness lịch sử trong upgrade_tasks/ được giữ theo cấu trúc tại thời điểm thu bằng chứng.

Hai chế độ đã rút tiếp tục báo ngừng hỗ trợ. Cờ completed và hành vi khi Maps tải chậm còn các giới hạn đã ghi trong [Task 01A](../upgrade_tasks/TASK_01A_DATA_INTEGRITY.md).

Worker hiện ghi log ra console. Khi cần giữ log trên Linux, chuyển stdout/stderr của lệnh chạy vào một file riêng trong runtime/, ví dụ thêm `>> "$project/runtime/scrape.log" 2>&1`. Thư mục runtime/ và các file trạng thái phải thuộc cùng bản cài với package config, kể cả khi chạy lệnh từ nơi khác.

## Bảo toàn phiên và phục hồi

Trong chế độ JSON, runtime/session.json gắn query, output, cấu hình và số worker. Mỗi cờ có manifest riêng. Dữ liệu cũ thiếu manifest cần đối soát trên bản sao; CLI từ chối tự nhận tiến độ cũ. Giữ nguyên các file lịch sử và chọn một checkout/trạng thái riêng cho phiên mới. Không xóa manifest để đổi đích hoặc số worker.

Merge từ chối tổng hoặc nguồn sai schema. Khi tổng thay đổi, file .previous giữ nguyên byte của phiên bản trước. Sau công bố, worker chuyển sang .merged; bản .merged cũ khác nội dung được lưu theo SHA-256. Lỗi thì giữ nguồn để kiểm tra và thử lại trong cùng phiên. Khóa .lock do hệ điều hành quản lý; tên file vẫn có thể tồn tại sau khi nhả khóa. Dừng mọi writer, sao lưu cả bộ và so hash trước khi phục hồi từ .previous. Tránh chạy song song bản chương trình cũ dùng khóa theo sự tồn tại của tên file.

SQLite hiện là API thử nghiệm riêng ở restaurant/run_store.py. CLI sản xuất chỉ dùng JSON. Dùng backup()/restore() tới tên mới khi cần sao lưu nhất quán cả dữ liệu WAL. Không chép riêng file .sqlite khi còn writer.
