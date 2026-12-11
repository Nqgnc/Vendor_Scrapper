# Quy tắc chung cho AI làm việc trên Vendor_Scrapper

Bắt đầu từ [hồ sơ tiếp nhận](HANDOVER/AI_BOOTSTRAP.md). Dùng [registry](HANDOVER/TASK_REGISTRY.json) để xác định Task và báo cáo gần nhất; [quy trình](HANDOVER/TASK_WORKFLOW.md) quy định snapshot, kiểm thử và quyền chuyển trạng thái. Các quy tắc áp dụng cho mọi công cụ AI làm việc trong repo này.

- Xác minh repo, nhánh phân biệt hoa thường `Ngot`, HEAD, remote và thay đổi cục bộ. Giữ nguyên công việc của người khác. Khi baseline hoặc quyền thực hiện chưa rõ, ghi nhận chênh lệch và hỏi chủ dự án trước phần việc bị ảnh hưởng.
- Theo [mục tiêu nghiệp vụ](HANDOVER/PROJECT_OBJECTIVES.md), giữ đường chạy JSON cũ và tách dữ liệu thử khỏi dữ liệu gốc. Đối chiếu kết luận với source, báo cáo hoặc bằng chứng truy xuất được.
- Chỉ thực hiện Task được giao. Sau báo cáo, ghi AWAITING_REVIEW và dừng. Quyền nghiệm thu, cho phép commit/push và giao Task tiếp theo thuộc chủ dự án.
