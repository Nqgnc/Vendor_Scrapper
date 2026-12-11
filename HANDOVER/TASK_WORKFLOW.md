# Từ giao việc đến nghiệm thu

1. Đọc [bootstrap](AI_BOOTSTRAP.md), xác minh baseline, Git status và remote. Đối chiếu yêu cầu hiện hành với ID trong [registry](TASK_REGISTRY.json).
2. Đọc đề bài, báo cáo trước đó và [vấn đề còn mở](KNOWN_ISSUES.md). Ghi rõ đầu ra, giới hạn và điều kiện thành công.
3. Tạo snapshot ngoài repo gồm source, thay đổi chưa commit và dữ liệu/trạng thái liên quan. Với SQLite còn writer, dùng cơ chế backup nhất quán. Giải nén hoặc khôi phục thử vào vị trí riêng và so checksum.
4. Khi được giao, đổi PLANNED thành IN_PROGRESS trong working tree. Phân tích nguyên nhân rồi thực hiện đúng phạm vi. Dùng thư mục thử riêng.
5. Chạy kiểm thử chức năng, hồi quy và benchmark phù hợp trên workload đối chứng. Ghi lệnh, đầu vào, baseline, kết quả, sai lệch và giới hạn. Với Task tài liệu, kiểm tra liên kết, trạng thái và phạm vi diff; ghi lý do khi benchmark không áp dụng.
6. Lập báo cáo theo [mẫu](REPORT_TEMPLATE.md) và lưu evidence trong upgrade_tasks/. Cập nhật registry và CURRENT_PROGRESS thành AWAITING_REVIEW trong working tree. Bàn giao rồi **dừng chờ nghiệm thu**.
7. Chỉ đổi thành ACCEPTED khi chủ dự án xác nhận. Nếu cần sửa, trở về IN_PROGRESS cho đúng Task. Chỉ commit/push lên Ngot khi được phép; xác minh remote SHA và cập nhật roadmap, tiến độ, quyết định, vấn đề, thông tin chuyển tiếp sau nghiệm thu. Có thể ghi nhận nghiệm thu cục bộ trong lúc chờ quyền push.
8. Task kế tiếp ở PLANNED đến khi được giao riêng. Việc quản trị ngoài roadmap được báo cáo riêng, không làm tăng bộ đếm 22 Task.

Đường dẫn báo cáo trong registry tính từ gốc repo. Khi bàn giao giữa hai AI, ghi rõ commit đã đồng bộ và phần đang nằm ở working tree để AI sau biết phải tiếp nhận từ đâu.
