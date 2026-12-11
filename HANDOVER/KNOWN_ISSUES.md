# Giới hạn đã biết

- Khi SIGKILL cả coordinator, thử nghiệm 02M ghi nhận 18 zombie được tiến trình cha nhận nuôi và thu hồi. Coordinator mới có thể Resume dữ liệu nhưng không có quyền wait cho các PID đã đổi cha. SIGTERM có kết quả tốt hơn trong phép thử.
- CPU là số đo lấy mẫu. Tổng RSS có thể đếm chung các trang chia sẻ. Năm cặp mỗi chế độ chưa đủ để suy ra P95 dài hạn.
- Độ đầy đủ của Google Maps thực tế, SLA dài ngày, mất điện toàn VM và ngưỡng tài nguyên sản xuất vẫn cần xác minh. [Báo cáo 01D](../upgrade_tasks/TASK_01D_GOOGLE_MAPS_VALIDATION.md) · [Báo cáo 02M](../upgrade_tasks/TASK_02M_WORKER_BROWSER_RECOVERY.md)
- Một số harness cũ cần snapshot, file đối chứng lịch sử hoặc cấu trúc thư mục tại thời điểm thử. Git chứa mã, số liệu và fixture ngoại tuyến. Dữ liệu vận hành để riêng theo báo cáo đồng bộ.

Khi tiếp nhận, kiểm tra vấn đề theo [báo cáo Task nguồn](TASK_REGISTRY.json). Chỉ đóng vấn đề khi có ca tái hiện, kết quả sau sửa và phạm vi đã nghiệm thu.
