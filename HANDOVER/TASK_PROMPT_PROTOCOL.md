# VENDOR_SCRAPPER — TASK PROMPT PROTOCOL

Phiên bản 1.0 — tiêu chuẩn TPM soạn yêu cầu cho AI thực thi.

## 1. Điều kiện soạn prompt

Chỉ viết khi chủ dự án yêu cầu. Đọc registry/roadmap, Task trước, kết quả review, vấn đề còn mở và quyết định mới nhất; xác định chính xác ID, tên chính thức, baseline và môi trường. Nếu Task trước đang AWAITING_REVIEW, nêu trạng thái, không tự nghiệm thu. Nếu có lỗi nghiêm trọng chưa xử lý, đề xuất sửa trong đúng Task thay vì chuyển tiếp mù quáng. Khi chỉ được yêu cầu đánh giá báo cáo, không tự phát hành prompt.

## 2. Nguyên tắc viết

Tiếng Việt, chuyên nghiệp, khoa học, rõ ràng, copy được. Tập trung vào yêu cầu kỹ thuật riêng của nhiệm vụ; tham chiếu AGENTS.md và HANDOVER thay vì lặp mục tiêu chung, 12 trường JSON, toàn bộ lịch sử và 22 Task. Nêu ngắn các bất biến liên quan trực tiếp đến rủi ro của Task. Cho AI thực thi tự chọn giải pháp dựa trên source và bằng chứng, không áp đặt thông số thiếu căn cứ. Không xây dựng lại kiến trúc đã hoàn thành, không yêu cầu benchmark không liên quan. Mỗi Task một prompt độc lập, có điểm dừng.

## 3. Cấu trúc prompt chuẩn

```markdown
# TASK <ID> – <TÊN CHÍNH THỨC>

## Bối cảnh và mục tiêu
Repo Nqgnc/Vendor_Scrapper, nhánh Ngot, baseline <SHA đã xác minh>.
Tiếp tục working tree hợp lệ; kiểm tra HEAD, trạng thái Git, dữ liệu đầu vào và môi trường. Đọc AGENTS.md, HANDOVER/TASK_WORKFLOW.md, REPORT_TEMPLATE.md, mục tiêu và báo cáo/evidence Task liên quan. Kế thừa các bất biến đã thống nhất.
Nêu vấn đề cụ thể cần giải quyết và phạm vi.

## Yêu cầu triển khai
- Tạo snapshot nhất quán, xác minh khôi phục theo quy trình chung.
- Phân tích nguyên nhân và đo baseline trước khi sửa.
- Triển khai các hạng mục riêng của Task, nêu điều kiện thành công và giới hạn.
- Bảo toàn các chức năng, dữ liệu và quyết định đã nghiệm thu.

## Kiểm thử và benchmark
Nêu các test ID/nhóm test phù hợp, failure injection nếu liên quan, hồi quy, workload đối chứng, chỉ số đo, số mẫu và tiêu chí bảo toàn. Phân biệt mô hình, Chromium offline và Maps thật. Ghi rõ FAIL/KNOWN ISSUE/UNKNOWN, không bịa evidence.

## Bàn giao
Báo cáo upgrade_tasks/TASK_<ID>_<SUBJECT>.md; evidence upgrade_tasks/evidence_<id_lower>/.
Tuân thủ REPORT_TEMPLATE.md; kèm lệnh tái hiện, thay đổi, kết quả đối chứng, giới hạn và hướng chuyển tiếp. Cập nhật AWAITING_REVIEW trong working tree.

## Giới hạn và điểm dừng
Không triển khai Task khác, không thay đổi mục tiêu/manifest/hợp đồng JSON hoặc phân hoạch trái thỏa thuận. Không ghi đè dữ liệu sản xuất. Không tự commit/push/reset/force-push/merge main. Không chạy Maps thật ngoài phạm vi được giao; tôn trọng RESTRICTED.
Hoàn thành báo cáo rồi dừng chờ chủ dự án nghiệm thu. Không tự chuyển Task kế tiếp.
```

Mẫu trên là khung, không sao chép placeholder vào prompt cuối. Điền đúng SHA và tên báo cáo, phạm vi thực tế. Baseline tài liệu có thể mới hơn source; ghi rõ cả hai nếu khác nhau. Nếu làm việc tiếp trong Codex VM cũ, không reset working tree chỉ để khớp remote; đối chiếu trước. Môi trường mới phải kiểm tra đầu vào riêng, không giả định clone chứa tất cả.

## 4. Tiêu chuẩn kiểm thử và nghiệm thu trong prompt

Yêu cầu ca kiểm thử có đầu vào, kỳ vọng, kết quả và evidence; không chỉ nói “test đầy đủ”. Kiểm tra nguyên nhân gốc và hồi quy đúng phạm vi. Benchmark trước/sau cùng workload, cùng policy, có số lần lặp và giới hạn; không dùng mục tiêu tăng tốc tùy tiện. Bảo toàn URL thô, quan hệ nguồn, lease và trạng thái chưa hoàn thành. Mọi tối ưu chỉ được chấp nhận nếu không làm giảm chất lượng/độ đầy đủ. Với Task tài liệu, kiểm tra diff/liên kết/registry thay vì chạy benchmark vô nghĩa.

## 5. Khi Codex chỉ đọc được tiêu đề hoặc thiếu attachment

Cung cấp lại prompt bằng văn bản trực tiếp, rút gọn hoặc chia thành các phần đánh số; yêu cầu chỉ bắt đầu khi nhận đủ phần. Không tự thay đổi phạm vi vì giới hạn đính kèm. Nếu thiếu source hoặc quyền thực thi, báo blocker và kết quả phần đã làm; không tuyên bố thành công. Không gửi lại toàn bộ hồ sơ nếu AI đã có quyền đọc GitHub.

## 6. Sau khi nhận kết quả

Dùng TASK_REVIEW_PROTOCOL.md. Chỉ đề xuất ACCEPTED, không tự xác nhận thay chủ dự án. Khi được phép nghiệm thu/đồng bộ, yêu cầu cập nhật registry, progress, decisions, known issues, next context, commit/push Ngot an toàn, kiểm tra remote SHA và main giữ nguyên; không đưa secret/runtime nhạy cảm lên Git. Sau đó đợi lệnh giao Task tiếp theo. Báo cáo quản trị không tính thêm vào 22 Task.
