# Trạng thái sau 02M

Task 02M đã nghiệm thu ngoại tuyến. CLI tích hợp là `run.py --sqlite`, SQLite schema v5, profile `restaurant-quality/1+detail/1`. Đường chạy JSON sản xuất cũ vẫn được bảo toàn. Nghiệm thu Google Maps thực tế còn mở.

72/72 bài hồi quy đạt. Mô hình toàn manifest đối soát 9.310 query, bốn phân hoạch 2.328 / 2.328 / 2.327 / 2.327 và 4.655 Place. Tổng dữ liệu lịch sử được bảo toàn riêng có 14.711 nhà hàng. Trong 20 lượt benchmark Chromium ngoại tuyến, mỗi lượt đối soát đủ 64 query, 67 URL, 176 quan hệ và 66 Place. Chênh lệch thời gian khỏe theo trung vị ghép cặp là +0,86%. Sau SIGKILL Worker ngay sau commit, phân hoạch tiếp tục sau trung vị 1,13 giây. [Số liệu](../upgrade_tasks/TASK_02M_WORKER_BROWSER_RECOVERY.md)

**Mốc nghiệp vụ POST_02M** trên Ngot là `bb4adb4fa0ab1f5d8e8ed72f2b94eddcbdb822aa`. Roadmap đạt **14/22**. 02N ở PLANNED, chờ giao. Các commit tài liệu sau baseline và nhiệm vụ thiết lập workflow được theo dõi riêng. [Registry](TASK_REGISTRY.json) · [Đối chứng GitHub](../upgrade_tasks/HANDOVER_GITHUB_POST_02M.md)
