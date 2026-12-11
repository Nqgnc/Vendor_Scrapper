# Task 01A — Kiểm định khả năng bảo toàn dữ liệu và tiến độ

**Kết quả: 29 ca kiểm thử, 10 PASS, 19 FAIL.** Hai ca P0 tái hiện cùng một lỗi: khi file tổng lỗi cú pháp, merge của `--scrape` thay toàn bộ file bằng dữ liệu worker, kể cả mảng rỗng. Rủi ro thứ hai nằm ở checkpoint: cả hai scraper có nhánh ghi tiến độ trước dữ liệu. Trong phép thử, worker khởi động lại, bỏ qua 9 địa điểm hợp lệ rồi báo hoàn tất.

**Phạm vi.** Kiểm tra ngày 09/12/2026 tại `/workspace/Vendor_Scrapper`, commit `a20b9383820d9e80c7fc351002e86ab46cdc2a5c`, dựa trên [báo cáo Task 01](TASK_01_CODE_UNDERSTANDING.md). Đây là kết quả của riêng Task 01A.

## Cách kiểm tra và đọc kết quả

- Mỗi ca dùng thư mục tạm riêng, file tổng, file worker, cờ và danh sách URL giả. Chromium thực đọc HTML cục bộ qua `Page.set_content`. Bộ thử thay `Page.goto` để ghi lại từng lượt mở và phát `playwright.sync_api.TimeoutError` tại đúng URL. Số lần thử, ngưỡng checkpoint **10 link**, bộ lọc, đọc/ghi file và merge dùng mã dự án. Không có yêu cầu thu thập tới Google Maps.
- T01–T19 chạy riêng trên **cả lưu trú và nhà hàng**. Các ca điều phối dùng `run.main()` với đối số CLI, danh mục truy vấn nhỏ và các tiến trình con thật. T20–T24 kiểm tra đường merge dùng chung hoặc hai luồng bổ sung liên hệ và loại hình. Dùng `SIGKILL`, `SIGSTOP` và `SIGCONT` trên PID do bộ thử tạo. Rút ngắn thời gian ngủ để kiểm tra số vòng lặp; số giây chờ theo cấu hình được ghi riêng.
- **PASS** khi giữ đủ khóa đã có, kết quả mới xuất hiện đúng một lần và tiến độ phản ánh phần việc còn lại. Với đầu vào hỏng, dừng có báo lỗi và giữ nguyên chứng cứ cũng là PASS. **FAIL** khi vi phạm ít nhất một tiêu chí. P0 = có thể thay mất toàn bộ file tổng, P1 = mất/bỏ sót kết quả hoặc báo thành công che khuất phần việc thiếu, P2 = bị kẹt cần can thiệp nhưng dữ liệu thử còn phục hồi được, P3 = lỗi quan sát nhỏ. Mức ưu tiên đánh giá hậu quả, không ước lượng xác suất.
- `A`, `B`, `K01…` là khóa `query_place_id`. `BASE` là bản ghi có sẵn. Chỉ mục bắt đầu từ 0. “Hoàn tất” ở worker là `current_step=completed`. Ở bộ điều phối, bằng chứng độc lập là mã thoát và thông báo merge. File `.done` có thể bị bộ điều phối xóa sau merge.

## 1. Timeout, dừng ghi và khởi động lại

| Ca thử | Kết quả mong đợi | Trước → sau lỗi → sau chạy lại | Kết luận |
|---|---|---|---|
| T01 · Một link timeout hết retry | B còn chờ thử lại hoặc được báo lỗi riêng. | Có A,B,C. B timeout cả 3 lần. Output có A,C, nhưng `processed_keys` có cả B, cờ hoàn tất, `.done.total=2`. Bỏ lỗi rồi chạy lại phát sinh 0 lượt mở, vẫn thiếu B. | **FAIL · P1** |
| T02 · 10 link liên tiếp timeout | Giữ phần thành công và cho phép thử lại 10 link lỗi. | 12 link. K02–K11 gây 30 timeout. Cờ chứa 12 khóa, chỉ có K01,K12 trên đĩa. Cờ hoàn tất, chạy lại 0 lượt mở, vẫn chỉ 2/12 dòng. | **FAIL · P1** |
| T03 · Lần thử cuối thành công | Lưu đúng một dòng và hoàn tất. | A timeout hai lần, lần thứ ba thành công. Output có đúng A, chạy lại 0 lượt mở và vẫn một dòng. | **PASS** |
| T04 · Timeout truy vấn tìm link | Truy vấn lỗi còn trong hàng chờ. | Qa phải sinh A, Qb sinh B. Qa lỗi cả 3 lần. Worker chỉ thu được B, ghi đã xong query chỉ mục 1, rồi hoàn tất. Khi Qa hoạt động lại, không có lượt tìm nào, vẫn thiếu A. | **FAIL · P1** |
| T05 · Worker chết giữa hai checkpoint | Đọc lại phần chưa lưu, tránh nhân đôi phần đã lưu. | 12 link. `SIGKILL` khi bắt đầu K12. Đĩa có 10 dòng, cờ ở chỉ mục 9, chưa có `.done`. Khởi động lại chỉ mở K11,K12, kết thúc đủ 12 khóa duy nhất. | **PASS** |
| T06 · Dữ liệu được ghi trước cờ | Dùng khóa trong file kết quả để bù cho cờ đi sau. | Dừng ngay sau khi thay file chứa 10 dòng, trước lần ghi cờ tương ứng. Chỉ mục cờ còn −1. Chạy lại đối chiếu 10 khóa đã có, chỉ mở K11,K12, đủ 12/12. | **PASS** |
| T07 · Chết giữa lúc ghi file tạm | File chính cũ còn đọc được, có thể chạy lại. | 21 link. Ở lần lưu 20 dòng, dừng sau khi mới ghi tiền tố `[{"stt":` vào `.tmp`. File chính còn 10 dòng, cờ ở 9. Chạy lại mở K11–K21, đủ 21 khóa duy nhất. | **PASS** |
| T08 · Cờ được ghi trước dữ liệu | Cờ không được vượt phần dữ liệu đã lưu bền vững. | 11 link, chỉ K10 phải loại theo ngành. Sau 9 dòng hợp lệ, K10 kích hoạt checkpoint. Dừng ngay sau ghi cờ. Cờ ở 9, khai đã lưu 9, output thực là `[]`. Lần sau chỉ mở K11 và hoàn tất với **1/10** dòng hợp lệ. | **FAIL · P1** |
| T09 · Dừng giữa cờ query và file link | Chỉ được bỏ qua Qa khi đã lưu A,B của Qa. | Qa sinh A,B, chưa đủ ngưỡng 10 để ghi link. Dừng ngay sau ghi cờ query 0. Đĩa chưa có danh sách link. Khởi động lại chỉ tìm Qb và lưu C, hoàn tất với **1/3** khóa. | **FAIL · P1** |

**Nguyên nhân.** Khi hết retry, worker tăng chỉ mục và thêm khóa vào tập đã xử lý. Điều kiện hoàn tất chỉ xét việc vòng lặp kết thúc và cờ ngắt. Với query lỗi, worker cũng ghi query đã đi qua. Ở bước chi tiết, nhánh thành công ghi dữ liệu rồi ghi cờ; nhánh loại hoặc timeout có thứ tự ngược lại. Tại bước tìm link, cờ cập nhật sau từng query, còn danh sách link có lịch ghi riêng. [Retry chi tiết lưu trú](../map_scraper_hanoi_spa.py#L761) · [Retry nhà hàng](../map_scraper_restaurant.py#L923) · [Retry query](../map_scraper_hanoi_spa.py#L619) · [Cờ query trước file link](../map_scraper_hanoi_spa.py#L693) · [Cờ trước dữ liệu khi loại](../map_scraper_restaurant.py#L1011) · [Dữ liệu trước cờ khi giữ](../map_scraper_hanoi_spa.py#L922) · [Đánh dấu hoàn tất](../map_scraper_restaurant.py#L1137)

## 2. Checkpoint hỏng và thay đổi cấu hình

| Ca thử | Kết quả mong đợi | Trước → sau khởi động lại | Kết luận |
|---|---|---|---|
| T10a · Cờ 0 byte | Khôi phục từ file còn tốt, giữ A. | Output đã có A, file link có A,B,C. Worker tìm lại query, chỉ mở chi tiết B,C, kết thúc đủ A,B,C. Lần kế tiếp 0 lượt mở. | **PASS** |
| T10b · Cờ JSON cụt | Như T10a. | Dùng nội dung `{"step_1":`. Khôi phục đủ 3 khóa, mở lại đúng hai trang chi tiết, cờ hoàn tất hợp lệ. | **PASS** |
| T10c · Thiếu file cờ | Như T10a. | Bỏ hẳn file cờ. Kết quả và lượt mở giống T10a, không trùng A. | **PASS** |
| T10d · Cờ đúng JSON nhưng sai kiểu | Phát hiện sai cấu trúc và phục hồi được khi file link và output còn tốt. | Cờ là `[]`. Hai lần khởi động đều exit 1 tại `setdefault`, 0 lượt mở. A và 3 link còn nguyên, không có `.done`; tiến độ bị kẹt. | **FAIL · P2** |
| T11 · Cờ còn tốt, file link hỏng | Tạo lại danh sách hoặc báo dừng để phục hồi. | Cờ bước 2 hợp lệ, có 2 link A,B trước khi dừng ở A. Thay file link bằng `{`. Worker đọc thành danh sách rỗng, không tìm lại, không mở chi tiết, ghi hoàn tất và `.done.total=0`. | **FAIL · P1** |
| T12 · Từ 2 worker xuống 1 | Bảo toàn phần việc của worker bị loại khỏi cấu hình. | W1 xong Qa→A, W2 exit 7 trước khi thu Qb→B. Từ **cùng bản sao trạng thái**, chạy lại 2 worker cho A,B. Đổi sang 1 worker cho A, 0 lượt mở vì W1 dùng cờ hoàn tất cũ. | **FAIL · P1** |
| T13 · Đổi địa bàn | Nhận diện bộ địa bàn mới hoặc yêu cầu chọn trạng thái phù hợp. | “Hotel North” đã thu A. Đổi thành “Hotel South” có B. Giữ cờ cũ cho file tổng chỉ có A, 0 lượt mở và cờ hoàn tất. Chạy cùng cấu hình mới từ thư mục sạch thu B. | **FAIL · P1** |
| T14 · Đổi query, giữ địa bàn | Thực hiện truy vấn mới. | Đổi “Hotel North” thành “Villa North”. Giữ cờ cũ cho A, không mở query mới. Chạy sạch thu B. | **FAIL · P1** |
| T15 · Chỉ đổi file tổng | Tệp đích mới nhận A hoặc chương trình cảnh báo trạng thái không tương thích. | File tổng cũ có A. Chuyển `--output` sang file mới, cùng query và cùng worker. File mới nhận `[]`, 0 lượt mở, cờ hoàn tất. Bản `.merged` gần nhất cũng thành `[]`. Chạy sạch cùng đích thu A. | **FAIL · P1** |

**Nguyên nhân.** `load_worker_flag` có mặc định khi đọc JSON lỗi hoặc thiếu nhưng chấp nhận mọi kiểu JSON đọc được. `load_saved_links` trả danh sách rỗng khi lỗi. Hai nguồn trạng thái không được đối chiếu. Bộ điều phối chia lại danh sách theo số worker nhưng vẫn đặt tên file riêng theo ngành và số thứ tự. Scraper dùng `last_query_index`, `last_link_index` và cờ bước 1, không xác minh danh sách truy vấn, địa bàn hoặc file đích. [Đọc cờ](../map_scraper_hanoi_spa.py#L410) · [Giả định cờ là dict](../map_scraper_hanoi_spa.py#L511) · [Đọc link](../map_scraper_restaurant.py#L515) · [Khôi phục query](../map_scraper_restaurant.py#L662) · [Khôi phục link](../map_scraper_restaurant.py#L879) · [Chia phần](../run.py#L186) · [Đặt tên worker](../run.py#L234)

## 3. Điều phối, merge và xử lý trùng

| Ca thử | Kết quả mong đợi | Bằng chứng, trạng thái và khả năng tiếp tục | Kết luận |
|---|---|---|---|
| T16 · Một worker treo, một worker xong | Phát hiện worker mất tiến độ và báo trạng thái cần can thiệp. | Dùng `SIGSTOP` với W1 ở A. W2 đã lưu B và có `.done`. Sau 20–21 vòng giám sát, cha còn chờ, tổng chỉ có BASE. Không có báo hoàn tất giả. Bộ thử gửi `SIGCONT`: tổng thành BASE,A,B và chạy lại không trùng. | **FAIL · P2** |
| T17 · Worker thực sự không có kết quả | Hoàn tất hợp lệ, giữ nguyên tổng. | Query trả 0 link hợp lệ. Worker lưu `[]`, cờ hoàn tất, merge và chạy lại đều giữ đúng BASE. | **PASS** |
| T18 · Worker exit 7 sau checkpoint | Giữ kết quả một phần, báo job chưa hoàn tất và cho chạy tiếp. | Tổng ban đầu có BASE. Worker lưu 10/11 khóa rồi exit 7 ở K11. Cờ worker vẫn ở bước 2. Cha trả **0**, báo merge thành công, tổng có BASE+10. Chạy lại cùng cấu hình chỉ mở K11, thu đủ BASE+11. | **FAIL · P1** |
| T19 · Hai worker cùng một URL | Tổng chỉ có một khóa ngay cả sau chạy lại. | W1 và W2 đều mở A, mỗi file worker có đúng A. Merge cho một A, chạy lại không mở URL và tổng vẫn một A. Có lặp công tải trang. | **PASS** |
| T20a · Tổng lỗi, worker có kết quả | Dừng merge, giữ nguyên mọi byte và nguồn worker. | Tổng chứa OLD1,OLD2, chỉ thiếu dấu `]` cuối. Worker có NEW. Cha trả 0 và thay file 221 byte bằng JSON chỉ có NEW. Chạy lại vẫn chỉ có NEW; cả hai khóa cũ mất khỏi tổng. | **FAIL · P0** |
| T20b · Tổng lỗi, worker rỗng | Như T20a. | Cùng file 221 byte. Worker hợp lệ có 0 dòng. Cha trả 0, báo thành công và thay tổng bằng **`[]` (2 byte)**. Chạy lại không phục hồi nội dung cũ. | **FAIL · P0** |
| T20c · Đối chứng merge harvest và backfill | Nếu tổng lỗi, giữ nguồn để có thể thử lại. | Cả hai hàm merge nhận đúng file 221 byte của T20a. Cả hai ném `JSONDecodeError`, giữ nguyên byte, giữ file worker, nhả khóa. Sau khi phục hồi dấu `]` trên bản thử, cả hai gộp đúng trường của OLD2 và giữ đủ OLD1,OLD2. | **PASS** |
| T21 · JSON worker hỏng khi merge | Báo nguồn lỗi, giữ query và bản lưu tốt. | Worker NEW thiếu `]`, đã có bản `.merged` chứa PREV. Tổng giữ BASE nhưng worker hỏng bị chuyển sang `.merged` đè bản PREV. Query và `.done` bị xóa. Cả lần đầu và lần thử lại đều báo thành công, NEW vẫn thiếu. | **FAIL · P1** |
| T22 · Hai tiến trình cùng merge vào một tổng | Cả A và B tồn tại sau hai lần merge. | Hai tiến trình thật cùng thấy chưa có khóa và cùng đọc BASE. Cho A ghi trước, tổng thành BASE,A; B ghi sau, còn BASE,B. Cả hai trả 0, báo thành công. Hai archive còn A và B. Gộp lại thủ công từ archive A mới đủ 3 khóa. | **FAIL · P1** |
| T23 · Cha chết ngay trước khi thay file tổng | Giữ bản tổng cũ và có đường chạy lại khi chủ khóa chết. | Sau `SIGKILL`, tổng vẫn BASE, file tạm có BASE,A, worker còn A, khóa còn PID đã chết. Lần thử lại chờ 60 vòng × 5 giây theo cấu hình rồi bỏ merge. Sau khi xác minh PID và gỡ khóa **trong bản thử**, merge cho BASE,A. | **FAIL · P2** |
| T24 · Chạy lại harvest/backfill còn kết quả chưa gộp | Giữ phần bổ sung đã lưu cho tới khi gộp được. | Tổng có A thiếu trường. Worker cũ có email hoặc loại hình. Khởi động lại rồi cho worker mới exit 7. Cả hai bộ điều phối ghi đè file worker từ bản tổng trước khi khởi chạy. Giá trị bổ sung biến mất ở cả tổng và `.merged`; phải thu lại hoặc lấy từ bản sao. | **FAIL · P1** |

**Các vị trí quyết định kết quả merge**

- **T16–T19.** `run_scrape` chỉ kiểm tra `poll()`. Còn tiến trình sống thì chờ; khi mọi tiến trình đã thoát, luồng đi tới merge với mọi mã thoát. `_do_merge_scraper_results` khử trùng bằng tập khóa trong quá trình thêm dòng. [Giám sát worker](../run.py#L268) · [Gọi merge](../run.py#L294) · [Khử trùng](../run.py#L334)
- **T20–T21.** Merge scrape khởi tạo mảng rỗng, bắt lỗi đọc tổng rồi vẫn thay file. Nguồn worker không đọc được bị bỏ qua lúc duyệt, nhưng được dọn như nguồn tốt. Hai hàm merge bổ sung đọc tổng thành công mới đi tiếp. [Đọc tổng scrape](../run.py#L306) · [Đọc worker](../run.py#L325) · [Thay tổng và dọn file](../run.py#L357) · [Đọc tổng harvest](../run.py#L495) · [Đọc tổng backfill](../run_backfill_cuisine.py#L169)
- **T22–T23.** Kiểm tra tồn tại và mở `.lock` bằng chế độ `w` là hai thao tác tách rời. Khóa chứa PID nhưng nhánh chờ không kiểm tra chủ khóa còn sống. `finally` nhả khóa khi có ngoại lệ Python thông thường; `SIGKILL` bỏ qua đoạn này. [Xin khóa](../run.py#L31) · [Nhả khóa](../run.py#L56) · [Phạm vi giữ khóa](../run.py#L297)
- **T24.** Cả hai bộ điều phối mở tên file worker cố định bằng `w` khi chia lại dữ liệu. Sau đó chúng vẫn gộp khi tiến trình con thoát lỗi. [Chia lại harvest](../run.py#L431) · [Merge harvest](../run.py#L483) · [Chia lại backfill](../run_backfill_cuisine.py#L110) · [Merge backfill](../run_backfill_cuisine.py#L158)

## 4. Bằng chứng có thể đối chiếu

| Điểm quan sát | Giá trị ghi nhận |
|---|---|
| T08, ngay trước và sau khi chạy lại | `last_link_index=9, total_saved_records=9, len(output)=0` → chỉ mở `K11` → `completed, done.total=1`. Cả hai ngành cùng kết quả. |
| T18, hai dòng trong log của cùng lượt chạy | `Worker 1: Xong (Exit:7)` → `GỘP DỮ LIỆU KHÁCH SẠN THÀNH CÔNG VÀO 'master.json'!`. Mã thoát tiến trình cha là 0. |
| T20b, chữ ký của đầu vào | SHA-256 `077af6dbb3767d313c8e33bf4b3aaa9df856548b83b66b7426d1909a0c046cf0`. Log ghi `Expecting ',' delimiter: line 1 column 222 (char 221). Sẽ ghi mới hoàn toàn.` |
| T22, thứ tự đã ép để tái hiện lỗi tranh chấp | Hai lượt đọc cùng thấy `[BASE]`. Sau ghi thứ nhất là `[BASE,A]`, sau ghi thứ hai là `[BASE,B]`. Nhịp đồng bộ do bộ thử điều khiển; xác suất gặp lỗi ngoài thực tế chưa được đo. |

<details>
<summary>Tái hiện T20b bằng file giả và hàm merge của dự án</summary>

Chạy tại thư mục gốc dự án. Đoạn sau chỉ ghi vào thư mục tạm tự hủy; không khởi chạy scraper.

```bash
/workspace/.vendor-scrapper/venv/bin/python -B - <<'PY'
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from run import merge_scraper_results
from map_scraper_hanoi_spa import extract_unique_key

with TemporaryDirectory() as tmp:
    d = Path(tmp)
    master, worker, query = (d / name for name in ("master.json", "worker.json", "query.json"))
    records = [
        {"url": "https://fixture.invalid/maps/place/Fixture/?query_place_id=" + key,
         "title": "Fixture " + key, "stt": 1}
        for key in ("OLD1", "OLD2")
    ]
    master.write_bytes(json.dumps(records)[:-1].encode())
    worker.write_text("[]")
    query.write_text('["Q"]')
    print(len(master.read_bytes()), hashlib.sha256(master.read_bytes()).hexdigest())
    merge_scraper_results([(str(worker), str(query))], str(master), extract_unique_key)
    print(len(master.read_bytes()), master.read_text())
PY
```

</details>

## 5. Phương án khắc phục đề xuất

| Ưu tiên | Phương án và tiêu chí kiểm tra sau khi sửa |
|---|---|
| **P0 · Bảo vệ file tổng** | Đọc và kiểm tra cấu trúc tổng cùng các nguồn trước khi ghi. Khi lỗi, trả mã thất bại, giữ nguyên tổng, worker, query và bản lưu. Chỉ dọn các nguồn đã gộp thành công. T20a/b phải giữ nguyên SHA-256 đầu vào, T21 phải giữ được PREV. |
| **P1 · Ghi tiến độ cùng dữ liệu** | Bảo đảm link và bản ghi đã lưu bền vững trước khi tiến chỉ mục. Có thể dùng một giao dịch SQLite cho dữ liệu và trạng thái, hoặc nhật ký có thể phát lại theo khóa. Khi khởi động, đối chiếu phiên bản, chỉ mục và số lượng giữa các file. T08 phải thu đủ 10 khóa hợp lệ, T09 đủ A,B,C. |
| **P1 · Tách kết quả thành công, loại hợp lệ và lỗi tải** | Lưu danh sách query/link thất bại cùng số lần thử và lý do. Khi còn lỗi chưa xử lý, công bố kết quả một phần và cho thử lại riêng. T01/T02/T04 phải phục hồi đủ khi bỏ lỗi mạng. |
| **P1 · Ràng buộc checkpoint với lần chạy** | Lưu ngành, địa bàn, danh sách query theo thứ tự, cách chia worker và định danh file đích. Khi không khớp, yêu cầu chọn phiên hoặc phân lại phần việc theo khóa. Giữ kết quả worker chưa merge theo phiên. T12–T15 và T24 phải bảo toàn phần việc cũ và nhận diện phần mới. |
| **P1/P2 · Đảm bảo chỉ một tiến trình ghi và báo lỗi lên cha** | Trên Linux có thể dùng khóa do hệ điều hành giữ trên một file ổn định. Đọc lại tổng trong khóa trước khi ghi. Theo dõi tiến độ worker, có giới hạn chờ, đợi tiến trình kết thúc hẳn rồi mới merge; trả trạng thái riêng cho kết quả một phần. T22 phải giữ BASE,A,B; T23 phải khôi phục mà không cần gỡ khóa thủ công; T16/T18 phải báo đúng tình trạng. |

**Giới hạn kiểm định.** Các ca thử xác minh hành vi đối với lỗi tiến trình, lỗi JSON và thứ tự ghi được nêu. Chưa đo độ bền khi mất điện, lỗi phần cứng hoặc thời gian timeout trên mạng thực. Đã đối chiếu SHA-256 của 71 file có trước phép thử, gồm source, dữ liệu, checkpoint và báo cáo Task 01. Phạm vi bàn giao dừng ở báo cáo Task 01A.
