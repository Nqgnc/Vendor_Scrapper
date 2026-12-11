# Task 02E – Bảo toàn dữ liệu, checkpoint và merge

**Kết luận: đủ điều kiện nghiệm thu Task 02E trong phạm vi kiểm thử ngoại tuyến trên Linux.** Cả hai lỗi P0 D06.6 và D06.7 đã được kiểm thử lại. Khi file tổng hỏng, merge báo lỗi và giữ nguyên từng byte của file tổng cùng nguồn Worker, kể cả khi Worker trả mảng rỗng. SQLite chỉ hoạt động trong bộ thử riêng. Hệ thống vận hành tiếp tục dùng JSON.

## Mốc khôi phục và đối chứng

Triển khai trên working tree sau 02D, nhánh `work`, HEAD `a20b9383820d9e80c7fc351002e86ab46cdc2a5c`. Trước khi sửa, đã sao lưu cả Git và file chưa theo dõi vào `/workspace/Vendor_Scrapper_backup_02e/post_02d.tar.gz`, giải nén sang thư mục `restored/` cùng cấp, đối chiếu 103 file và trạng thái Git. SHA-256 của archive là `167b91d4c39ebc2c413c214fa91aca3a53a7711df61ffce04df9fa9f52e56096`. Manifest nằm trong `before.sha256` và `archive.sha256` cùng cấp.

Sau thay đổi, 100/103 file ban đầu trùng SHA-256. Ba file sửa là hai module vận hành và hướng dẫn nêu dưới đây. Năm launcher sau 02D, toàn bộ báo cáo và bằng chứng cũ, tám đối tượng UNKNOWN, file tổng và sáu file runtime còn nguyên. Mảng 9.310 query khớp từng byte với baseline 02A theo đúng thứ tự, SHA-256 `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699`. [Đối chứng](evidence_02e/integrity.json)

## Thay đổi và cơ chế phục hồi

| File | Thay đổi và hành vi khi lỗi |
|---|---|
| `restaurant/storage_io.py` (mới) | Kiểm tra mảng record đủ đúng 12 trường, kiểu dữ liệu và URL có giá trị. Ghi file tạm cùng thư mục, flush, fsync, đọc đối chiếu byte rồi replace và fsync thư mục trên Linux. Khóa liên tiến trình chờ hữu hạn, hệ điều hành nhả quyền khi tiến trình chết. Giữ nguyên file phụ .lock để các tiến trình khóa cùng inode. |
| `restaurant/merge.py` (mới) | Khóa đích và nguồn, kiểm tra toàn bộ lô trước khi xuất. Lưu bản tổng trước đó vào .previous, xuất tổng thành công rồi mới lưu trữ nguồn Worker. Giữ archive cũ khác nội dung theo digest. Dùng lại khóa địa điểm hiện hành để phát lại lô sau gián đoạn. |
| `restaurant/orchestrator.py` | Khóa phiên, ràng buộc manifest với hash query có thứ tự, output và cấu hình Worker/nghiệp vụ. Kiểm tra mã thoát và dấu hoàn tất trước khi merge. Báo lỗi khi checkpoint cũ thiếu bằng chứng tương thích hoặc thay đổi cấu hình. |
| `restaurant/maps_scraper.py` | Khóa trạng thái Worker, kiểm tra cursor và file liên quan khi resume. Lưu link hoặc dữ liệu trước khi tăng cursor. Trường hợp hết retry do lỗi kỹ thuật trả lỗi để giữ việc còn dở. Có thể phát lại phần nằm giữa hai lần ghi. |
| `restaurant/run_store.py` (mới) | API SQLite thử nghiệm quản lý phiên, nguồn lịch sử và tiến độ đã ghi thành công. Backup qua SQLite Backup API, kiểm tra integrity và foreign key, công bố sang tên mới để giữ bản sao trước. |
| `docs/van_hanh.md`, `tests/test_storage_integrity.py`, `upgrade_tasks/evidence_02e/` | Hướng dẫn vận hành, bộ tiêm lỗi và bằng chứng có thể chạy lại. |

**Schema SQLite v1.** `session` lưu cấu hình ràng buộc. `source` giữ đường dẫn, vai trò, SHA-256 và byte nguồn. `source_item` ánh xạ nguồn và vị trí tới từng phần tử, giữ được hai dòng trùng nội dung ở hai vị trí. `receipt` ràng buộc phiên, Worker và vị trí liên tiếp với payload trong cùng transaction. Gửi lại cùng vị trí và nội dung cho cùng kết quả, nội dung xung đột bị từ chối. Kết nối dùng WAL, foreign keys, synchronous FULL và thời hạn chờ khóa 5 giây. Giao dịch ghi dùng BEGIN IMMEDIATE. Cờ lịch sử được lưu làm bằng chứng, số receipt sinh từ lịch sử bằng 0.

## Migration và khôi phục thử

Đọc từ snapshot đã giải nén. Nhập cùng bảy nguồn hai lượt vào database riêng, kiểm tra byte nguồn, hash và từng vị trí. File tổng có 14.711 dòng. Hai danh sách link có 9.997 và 10.075 phần tử, hợp tập có 16.878 khóa theo hàm hiện tại. Hai file Worker đã merge có 324 và 0 dòng. Hai checkpoint truy xuất được theo nguồn. Các bản ghi cùng khóa ở dữ liệu lịch sử vẫn giữ vị trí gốc. [Chi tiết từng nguồn](evidence_02e/migration.json)

Đã tạo và mở lại database khôi phục, kiểm tra toàn vẹn và xuất file tổng từ dữ liệu nhập thử. Bản xuất khớp từng byte với bản gốc, gồm thứ tự, danh tính và giá trị các trường. SHA-256 là `3197d3e913e569781ea9f5a692691d04dfc07438801c395d021de9caeb63883a`. Các file trial.sqlite, backup.sqlite, restored.sqlite và export.json nằm trong `/workspace/Vendor_Scrapper_backup_02e/migration/`. [Phép đối soát](evidence_02e/migration.py)

## Kết quả nghiệm thu

| Ca | Trạng thái | Quan sát |
|---|---|---|
| E01 · Tổng hỏng | PASS | D06.6 và D06.7 đều bị chặn. Giữ nguyên tổng hỏng và nguồn có dữ liệu hoặc rỗng. |
| E02 · Worker sai | PASS | Từ chối nguồn sai định dạng/hợp đồng. Nguồn lỗi trong lô nhiều Worker chặn xuất cả lô. |
| E03 · Merge đồng thời | PASS | Bốn tiến trình cạnh tranh cho sáu khóa cuối cùng gồm một khóa gốc, một khóa chung và bốn khóa riêng. |
| E04 · Atomic write | PASS | SIGKILL trước/sau replace cho bản tổng cũ hoặc mới đọc được. Nguồn còn đủ để tiếp tục. |
| E05 · Crash tại commit | PASS | SIGKILL hai phía COMMIT cho 0 hoặc 1 receipt cùng payload. |
| E06 · Transaction | PASS | Kiểm tra cấu hình SQLite, rollback, khóa ngoại, payload sai và khoảng trống tiến độ. |
| E07 · Ghi đồng thời | PASS | 1/2/4 tiến trình, mỗi tiến trình ghi 15 mục, lần lượt thu đủ 15/30/60. |
| E08 · Backup/restore | PASS | Backup khi kết nối đang mở, restore đúng trạng thái lúc backup, từ chối ghi đè đích. |
| E09 · Migration | PASS | Nhập lại bảy nguồn lịch sử giữ nguyên nội dung, thứ tự, nguồn và số lượng. |
| E10 · Ràng buộc phiên | PASS | Cấu hình không khớp bị chặn. Trong fixture CLI, đổi output hoặc số Worker bị chặn trước lượt truy cập mới. |
| E11 · Dung lượng/khóa | PASS | Tiêm ENOSPC tại fsync, gây SQLITE_FULL bằng giới hạn trang, kiểm tra tranh khóa và file khóa sót. |
| E12 · Phát lại | PASS | Merge và ghi receipt lặp lại giữ số dòng. Nội dung khác tại cùng vị trí bị từ chối. |
| E13 · Hồi quy | PASS trong fixture | CLI 1/2/4 Worker đều thu đủ bốn địa điểm giả. Resume phiên hoàn tất thêm 0 lượt truy cập, khôi phục bốn dòng chờ merge, kiểm tra SIGINT, launcher/import động và Excel 5 hàng × 12 cột. |

[Log E01–E12](evidence_02e/storage.log) · [Bộ kiểm thử](../tests/test_storage_integrity.py) · [Log hồi quy](evidence_02e/regression.log) · [Chi tiết E13](evidence_02e/e13.json)

**Checkpoint JSON khi tiến trình bị giết.** Fixture Chromium có 11 link, một link bị lọc. Lần dừng đầu có 11 link đã lưu và cursor query vẫn −1. Lần dừng thứ hai có 9 dòng đã lưu và cursor link vẫn −1. Sau resume, tiến trình thoát 0 với 10 dòng riêng biệt, cursor link bằng 10. Đây là phép thử ngay ở khoảng giữa ghi dữ liệu và ghi checkpoint. [Log crash](evidence_02e/checkpoint.log) · [Fixture](evidence_02e/checkpoint_crash.py)

## Giới hạn và nội dung chuyển tiếp

- **KNOWN ISSUE** — JSON gồm nhiều file được công bố lần lượt. Sau crash có thể cần phát lại thao tác. Checkpoint lịch sử thiếu manifest cần đối soát trước khi tiếp tục. Muốn chạy cấu hình khác, dùng thư mục trạng thái riêng. Task 02F tiếp nhận phân công lại query và lease.
- **KNOWN ISSUE** — Khóa định danh hiện hành có thể gộp các link có cùng khóa khi merge. Hợp tập 16.878 khóa mô tả dữ liệu đầu vào theo thuật toán hiện hành. Quan hệ Query–Link–Địa điểm và ý nghĩa của completed cũ cần đối soát ở 02H/02I.
- **UNKNOWN** — Chưa kiểm chứng mất điện cấp máy, mất toàn bộ ổ đĩa, khóa trên filesystem mạng, Windows, tải dài hạn bốn Worker hoặc độ đầy đủ của Google Maps. Bản sao hiện tại cùng máy ảo. Bằng chứng E04/E05 xác minh crash tiến trình trên Linux.
- Quyết định nghiệm thu vận hành SQLite cần một bước riêng sau đối soát và phê duyệt chuyển đổi. Task 02E kết thúc ở nền tảng đã thử nghiệm.
