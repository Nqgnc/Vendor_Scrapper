# Ngữ cảnh cho Task 02N

Mốc tiếp theo là **TASK 02N – KIỂM SOÁT CPU, RAM, ZOMBIE PROCESS VÀ HIỆU SUẤT**. Mốc bắt đầu là checkpoint POST_02M trên Ngot. Đọc báo cáo 02L, 02M, kiểm tra commit và đối chiếu manifest trước khi tạo phiên thử.

Đối chứng sẵn có gồm benchmark 02L/02M ghép cặp, timeline từng phân hoạch, thống kê writer, RSS, CPU và ca coordinator bị SIGKILL. Xem upgrade_tasks/evidence_02m/benchmark-release.jsonl và audit.log. Ưu tiên so sánh cùng workload và phân biệt zombie do coordinator còn sống với zombie do tiến trình ngoài nhận nuôi. Phạm vi triển khai và tiêu chí nghiệm thu 02N chờ yêu cầu chính thức.

Trạng thái 02N là PLANNED. Đầu vào cho người nhận gồm [báo cáo 02M](../upgrade_tasks/TASK_02M_WORKER_BROWSER_RECOVERY.md), [benchmark ghép cặp](../upgrade_tasks/evidence_02m/benchmark-release.jsonl) và [giới hạn đã biết](KNOWN_ISSUES.md).
