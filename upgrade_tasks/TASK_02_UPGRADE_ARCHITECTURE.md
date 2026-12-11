# Task 02 – Thiết kế nâng cấp Google Maps Restaurant Scraper

**Đề xuất để duyệt · 10/12/2026 · commit nền `a20b9383820d9e80c7fc351002e86ab46cdc2a5c`.** Giữ bộ sinh query, CLI Python và Playwright hiện có. Thay checkpoint theo số thứ tự worker bằng một cơ sở dữ liệu SQLite dùng chung trên đĩa cục bộ. SQLite giữ tiến độ và bằng chứng; JSON 12 trường là bản xuất dành cho người dùng. Thiết kế hướng tới bốn worker; chưa có kết quả nghiệm thu vận hành dài hạn.

**Điều kiện hoàn tất một query:** đã xác minh điểm cuối của danh sách trong phiên truy cập hợp lệ, đã ghi bền vững mọi URL quan sát được và đã giải quyết từng URL. Kết quả xử lý hợp lệ gồm địa điểm đã lưu, URL trùng đã nối được với địa điểm xác minh, hoặc quyết định loại có bằng chứng từ chi tiết. Query còn lỗi, còn URL mơ hồ, đang bị giới hạn hoặc thiếu bằng chứng kết thúc phải tiếp tục xuất hiện trong báo cáo tồn đọng.

## 1. Kiến trúc hiện tại và căn cứ ưu tiên

`run.py --scrape --restaurant` gọi hàm sinh query, chia danh sách cố định, đảo thứ tự một số phần rồi tạo subprocess. Mỗi worker mở browser, tìm link cho nhiều query, lọc và khử trùng sớm, sau đó mở chi tiết. Link, cờ, JSON worker và .done được ghi riêng. Tiến trình cha chờ các worker thoát rồi merge vào file tổng. [Task 01](TASK_01_CODE_UNDERSTANDING.md) · [Điều phối](../run.py#L158) · [Worker](../map_scraper_restaurant.py#L581)

| Ưu tiên | Căn cứ đã xác minh | Hệ quả thiết kế |
|---|---|---|
| P0 | Tổng JSON hỏng có thể bị thay bằng dữ liệu worker hoặc mảng rỗng. Hai tiến trình merge có thể ghi đè kết quả của nhau. | Bảo vệ bản tổng và tuần tự hóa xuất dữ liệu trước khi thử cơ chế mới. [01A, T20–T23](TASK_01A_DATA_INTEGRITY.md) |
| P1 | Hết retry vẫn tăng chỉ mục; cờ có thể đi trước dữ liệu. Đổi số worker, query hoặc output có thể dùng nhầm cờ. | Tách trạng thái công việc khỏi ID worker, commit dữ liệu cùng quyết định xử lý. [01A, T01–T15](TASK_01A_DATA_INTEGRITY.md) |
| P1 | Có đủ 9.310 query, chưa có sổ đối soát từng query. Fixture tải link muộn chỉ thu 1/2 rồi báo hoàn tất. | Lưu quan hệ query–URL trước lọc; kiểm tra điểm cuối và quyền truy cập. [01B.1](TASK_01B1_BUSINESS_LOGIC.md) · [01C](TASK_01C_VM_ENVIRONMENT.md) |
| P1 | Trong phiên hạn chế, DOM có 23 URL, worker giữ 22. URL có “resort” bị loại trước khi đọc chi tiết. Dấu cuối và cảnh báo limited view cùng xuất hiện. | Đặt kiểm tra hạn chế trước quyết định hoàn tất. Tách ghi nhận URL khỏi quyết định giữ nhà hàng. [01D](TASK_01D_GOOGLE_MAPS_VALIDATION.md) |
| P1–P2 | Selector có thể đọc rỗng, lấy nhầm nút hoặc bỏ số điện thoại. Hai CID có thể cùng rơi về khóa dự phòng; merge có thể bỏ thông tin bổ sung. totalScore có thể được điền. | Kiểm tra danh tính, hợp đồng trường và bằng chứng trước khi gộp. [01B](TASK_01B_DATA_QUALITY.md) · [01B.1](TASK_01B1_BUSINESS_LOGIC.md) |

## 2. Luồng đề xuất và mô hình trạng thái

```mermaid
flowchart TD
    A["CLI nhà hàng + danh sách query nguyên văn"] --> B["Đối chiếu cấu hình phiên và tạo hàng đợi SQLite"]
    B --> C["Điều phối tối đa 4 worker, cấp việc có thời hạn"]
    C --> D["Kiểm tra quyền truy cập, quan sát feed và thay đổi DOM"]
    D --> E["Ghi URL gốc và quan hệ với query ở từng đợt cập nhật"]
    E --> F{"Đã xác minh cuối danh sách?"}
    F -->|Chưa| D
    F -->|Có| G["Đọc chi tiết Maps, xác minh danh tính và ngành"]
    G --> H["Commit bản ghi hoặc lý do loại, đối soát từng URL"]
    H --> I["Xuất JSON nhất quán, xác minh rồi công bố"]
    D -->|Hạn chế| P["Tạm dừng toàn phiên, giữ tiến độ"]
    G -->|Hạn chế| P
    D -->|Lỗi kỹ thuật| R["Lưu lỗi, hẹn thử lại hoặc chờ xử lý"]
    G -->|Lỗi kỹ thuật| R
    R -->|Đủ điều kiện retry| C
```

**Dữ liệu nội bộ đề xuất.** Một `run` chứa phiên bản schema, hash danh sách query UTF-8 có thứ tự, phiên bản quy tắc, chế độ truy cập và định danh đích xuất. Bảng `query` giữ thứ tự, văn bản gốc, tình trạng tìm kiếm và bằng chứng kết thúc. Bảng `link` giữ URL gốc; bảng nối `query_link` có khóa duy nhất (query_id, link_id), mốc quan sát và lần thử. Hai URL khác nhau có cùng danh tính vẫn truy ngược được. Bảng `place` lưu địa điểm; bảng `alias` ánh xạ định danh đã xác minh. Mỗi link có kết quả xử lý, lý do, bằng chứng và place_id nếu thích hợp. Lịch sử thử, lease và thế hệ xuất lưu nội bộ, tách khỏi 12 trường bàn giao.

**Quy tắc giao dịch.** Worker nhận việc bằng giao dịch ngắn có kiểm tra trạng thái, thời hạn và mã phiên cấp việc (lease token). Chỉ chủ token hiện hành được ghi kết quả hoặc kết thúc việc. Không giữ giao dịch trong khi chờ mạng. Với SQLite WAL trên đĩa cục bộ, bật khóa ngoại, chế độ đồng bộ FULL, thời gian chờ khóa hữu hạn. Ghi trùng quan sát là thao tác an toàn khi chạy lại. Sau crash giữa hai quan sát, quét lại query chưa xác minh từ đầu và hợp nhất với tập đã ghi. Nếu Maps đã thay đổi trước khi chạy lại, đánh dấu giới hạn đối chứng; không hứa khôi phục một URL chưa từng ghi bền.

## 3. Thiết kế và tiêu chí theo thành phần

Các tên file mới dưới đây là đề xuất. Số trong cột phụ thuộc chỉ thành phần cần phối hợp.

| # · Thành phần | Logic hiện tại và vấn đề | Thiết kế, file cần tác động | Phụ thuộc, rủi ro | Nghiệm thu |
|---|---|---|---|---|
| 1 · Query và phân công | Chia tĩnh, tiến độ gắn với worker. Đổi từ 2 xuống 1 đã bỏ phần việc. | Giữ nguyên build_full_query_list(); run.py tạo manifest và nạp query một lần vào run_store.py. Cấp query hoặc việc chi tiết từ hàng đợi chung. | 4. Đổi thứ tự, đích hoặc quy tắc dễ dùng nhầm trạng thái; so manifest khi resume. Số worker là tham số vận hành. | 9.310 chuỗi và thứ tự khớp đầu ra hàm gốc; đổi 1→4→2 giữ nguyên tập việc; cấu hình không tương thích dừng trước khi ghi. |
| 2 · Tìm kiếm và kết thúc | Bốn lần số link được nhận không tăng là đủ dừng; thiếu feed vẫn đi tiếp. | Tách vòng tìm trong map_scraper_restaurant.py. Quan sát link xuất hiện khi DOM cập nhật và quét lại DOM mỗi vòng để chịu được danh sách ảo hóa. Đợi thay đổi feed hoặc dấu cuối đã nhận diện; kiểm tra lần cuối sau khi danh sách ổn định. Xác minh thông báo rỗng riêng. | 3, 5, 11. DOM, ngôn ngữ và thời gian tải thay đổi. Hết ngân sách chờ/cuộn hoặc chạm max-results → incomplete. | Fixture link xuất hiện sau 8 giây giữ 2/2; không có feed, thiếu dấu cuối hoặc chạm ngưỡng đều chưa hoàn tất; danh sách rỗng chỉ hợp lệ khi có bằng chứng. |
| 3 · Query–link–địa điểm | Danh sách cộng dồn mất nguồn query; khóa đã thấy bị bỏ trước khi lưu. | run_store.py ghi URL và cạnh query_link trước lọc, kể cả khi URL đã có place. Đọc chi tiết có thể dùng lại kết quả đã xác minh trong phiên tương thích. | 4, 6. URL khác tham số có thể cùng địa điểm; tách đếm thẻ, URL phân biệt và địa điểm. | Tái phát tập quan sát 01D có 23/23 URL; một URL gặp ở hai query tạo hai cạnh; mỗi cạnh tra được kết quả hoặc việc còn chờ. |
| 4 · Checkpoint và resume | Cờ, link và output thay file độc lập. Exit hoặc .done không chứng minh dữ liệu đủ. | run_store.py commit phát hiện link cùng cạnh, commit quyết định chi tiết cùng bản ghi/alias. Tính trạng thái query từ bằng chứng và việc tồn. Dùng SQLite backup API trên snapshot nhất quán. | Đĩa đầy, DB hỏng, di chuyển riêng file DB khi còn WAL. Lỗi ghi phải rollback và dừng cấp việc; kiểm tra integrity, khóa ngoại và bản sao trước phục hồi. | Kill trước/sau commit; mở lại giữ mọi kết quả đã commit, phần dở được cấp lại; DB hỏng/đầy không sinh completed; phục hồi sang thư mục mới đối soát đúng khóa. |
| 5 · Timeout và retry | Sau 3 lỗi có thể đánh dấu link đã xử lý hoặc bỏ query. | map_scraper_restaurant.py phân loại timeout điều hướng, feed, selector và browser mất kết nối. run_store.py lưu số lần, lỗi cuối, thời điểm retry. Backoff hữu hạn, chờ tăng dần; hết ngân sách → cần xử lý, giữ việc và nguyên nhân. | 4, 9, 11. Retry đồng loạt làm tăng tải; chỉ retry lỗi kỹ thuật khi phiên cho phép. | Chuỗi 10 timeout không tạo 10 khóa hoàn tất; sau phục hồi đủ khóa, không lặp dòng; lỗi truy cập có 0 retry tự động. |
| 6 · Ngành và trùng lặp | Từ trong URL loại sớm; khóa dự phòng có thể gộp nhầm CID hoặc tách cùng nơi theo FID/Place ID. | Giữ helper phân tích ID và từ điển làm tín hiệu. Trong map_scraper_restaurant.py quyết định ngành sau khi đọc chi tiết; mơ hồ → chờ duyệt. run_store.py lưu alias có bằng chứng cùng trang; không gộp chỉ vì trùng tên, điện thoại hoặc đường dẫn chung. | 3, 7. Dễ mất chi nhánh hoặc giữ nhầm cơ sở cung ứng. Không dùng tên tỉnh/tên món làm điều kiện loại duy nhất. | Chạy lại ca F&B và D2/D3/D6 của 01B; CID khác giữ riêng, alias có chứng cứ gộp đúng, xung đột chờ duyệt. URL resort có cạnh và lý do xử lý. |
| 7 · Trích xuất JSON | Source có 12 khóa nhưng có thể ghi N/A, lấy category sai hoặc điền sao. | Tái dùng extractor trong map_scraper_restaurant.py; kiểm tra trang chi tiết đúng địa điểm trước khi đọc. Đối chiếu nhãn Maps và các selector dự phòng, thu đủ nút điện thoại. Tách lý do thiếu thật, tải lỗi và selector lỗi trong DB. | 5, 6, 11. Fallback từ URL có thể tạo bản ghi nhầm nơi. Các trường chưa đọc được phải có đường thử lại. | Mỗi dòng đúng hợp đồng bên dưới; đối chiếu fixture có nhãn và mẫu thật được phép; trang sai danh tính không tạo bản ghi thành công. |
| 8 · Merge và xuất | run.py có thể nuốt lỗi parse, ghi đè tổng, dọn nguồn; khóa tồn tại rồi tạo có tranh chấp. | Sửa nhánh merge nhà hàng trong run.py trước; bổ sung restaurant_export.py xuất từ snapshot đã commit. Một publisher giữ khóa hệ điều hành theo đường dẫn đích đến hết thao tác; kiểm tra đầu vào và hash bản đích, ghi tạm cùng filesystem, flush/fsync, đọc lại, replace rồi fsync thư mục. Giữ bản tốt trước đó. | 4, 6, 7. Crash sau replace trước khi ghi sổ xuất; lưu generation/hash, đối chiếu lại khi restart. Khi giá trị xung đột giữ nguồn và chờ xác minh. | Tổng/nguồn hỏng, hai publisher, hết đĩa và kill trước/sau replace: còn phiên bản cũ hoặc mới hợp lệ; không mất khóa, không xóa nguồn chưa xác nhận, chạy lại cho cùng nội dung. |
| 9 · Điều phối 4 worker | Cha poll tiến trình, có thể chờ vô hạn hoặc merge thành công dù con exit lỗi. | run.py quản lý tối đa 4 subprocess, mỗi worker một browser/context riêng. Heartbeat gắn với tiến triển từng pha và deadline; thu hồi lease, đóng cây browser thuộc worker và khởi động lại có giới hạn khi lỗi kỹ thuật. Dừng nhận việc rồi flush khi SIGINT. | 1, 4, 5, 10, 11. Heartbeat còn sống khi page treo; worker cũ có thể trả muộn. Kiểm tra deadline và token ngay khi commit. | Giết browser, dừng worker, treo trang, hồi sinh worker cũ: còn tối đa 4 worker hoạt động, việc được cấp lại, ghi muộn bị từ chối, exit lỗi được phản ánh. |
| 10 · Giám sát | Log chủ yếu theo console; 01C thấy zombie Chromium sau thử ngắn. | run.py ghi log có thời gian, run/query/worker, số link thấy–lưu–tồn; lấy CPU throttle, memory.current/max/events, PID, zombie, dung lượng đĩa, độ trễ và restart. Giảm cấp việc khi thiếu tài nguyên, ghi nguyên nhân. | 9, 12. RSS cộng dồn có thể đếm đôi. Dùng số liệu cgroup cho tổng, cây PID cho từng worker; kiểm tra tiến trình thu hồi con trên VM. | Dựng lại được chuỗi lỗi từ log; thử áp lực đĩa/RAM có kiểm soát cho thấy worker dừng cấp việc trước khi mất tiến độ; đo cả sau khi đóng. |
| 11 · Giới hạn truy cập | 01D chỉ phát hiện limited view thủ công; HTTP 200 và dấu cuối vẫn có thể xuất hiện. | Thêm maps_access.py kiểm tra thông báo hiển thị, điều hướng consent/challenge, CAPTCHA, 429 và phản hồi từ chối liên quan. Kiểm tra trước thao tác, khi DOM/phản hồi đổi và trước commit hoàn tất. Phát lệnh pause toàn run, hủy thao tác mạng đang chờ, giữ việc dở; chỉ người vận hành resume khi truy cập hợp lệ. | 2, 4, 9. Nhầm lỗi ảnh bị chặn cục bộ với từ chối của nguồn. Việc cũ đang chạy phải thấy cờ pause trước khi điều hướng tiếp. | Phát lại DOM 01D có cả hai thông báo: limited view thắng dấu cuối; 4 worker dừng, 0 điều hướng mới sau pause, 0 lần đổi profile/đổi tuyến để thử tiếp. |
| 12 · Runtime | Venv trỏ Python bằng symlink tuyệt đối, cần đường cache browser đúng. Linux mới được đo ngắn hạn. | Bổ sung manifest phiên bản và hướng dẫn/preflight Linux. Kiểm tra Python, SQLite, Playwright, revision Chromium, chứng chỉ, quyền ghi/khóa/replace, disk, cgroup và browser khởi tạo/đóng trên HTML cục bộ. | Là tiền đề kiểm thử. Khác filesystem có thể đổi ngữ nghĩa khóa hoặc độ bền. | Tạo lại môi trường thử độc lập theo manifest; chạy được fixture và đọc backup. Thiếu cache/quyền ghi phải dừng trước khi nhận query. |

**Hợp đồng xuất.** Thứ tự khóa hiện hành: `stt, title, cuisineType, email, phone, address, url, totalScore, website, facebook, instagram, source`. stt là số nguyên liên tục từ 1 theo thứ tự xuất ổn định; 11 trường còn lại là chuỗi. Sáu trường Maps là tên, loại hình, điện thoại, địa chỉ, URL Google Maps của địa điểm đã xác minh và href website đúng như Maps cung cấp. Không mở website đích. Giá trị tùy chọn thực sự vắng dùng chuỗi rỗng; luôn để rỗng email, totalScore, facebook, instagram và source. Chứng cứ, ID nội bộ, lỗi đọc và trạng thái duyệt chỉ lưu trong SQLite. [Chuẩn 01B.1](TASK_01B1_BUSINESS_LOGIC.md)

## 4. Phạm vi module và chuyển đổi dữ liệu

- **Giữ nguyên** hàm sinh 9.310 query, CLI ngành khác, script khách sạn, harvest, backfill, clean, Excel và dữ liệu gốc. Tận dụng Playwright headless, chặn ảnh/font/media, helper lấy trường và mẫu ghi file tạm hiện có ở những nhánh đã kiểm chứng.
- **Sửa có giới hạn** nhánh nhà hàng của run.py và map_scraper_restaurant.py. Giữ tương thích lời gọi cũ ở biên CLI, kiểm thử các caller đang dùng helper chung; chuyển luồng nhà hàng mới theo cấu hình tường minh trong giai đoạn thử.
- **Bổ sung** run_store.py (schema, giao dịch, lease, backup), maps_access.py (phân loại truy cập), restaurant_export.py (hợp đồng và xuất), manifest runtime và fixture hồi quy cô lập.
- **Chuyển đổi lần đầu:** dừng writer cũ, sao lưu và kiểm hash tổng, JSON worker, .merged, link, cờ và cấu hình. Nhập bản sao vào run mới, giữ nguyên bản đã có và dấu vết nguồn; cách ly hàng hỏng/xung đột, báo thay đổi cần chuẩn hóa trước khi xuất sang đích mới. Cờ completed cũ và file link cộng dồn thiếu chứng cứ theo query, vì vậy phải xếp lại các query chưa chứng minh được. Chỉ chuyển đích chính sau khi so số khóa, trường, khác biệt và xác nhận bản sao khôi phục được. Rollback bằng bản tổng và cấu hình đã chụp; giữ DB mới để đối chiếu.

## 5. Thứ tự triển khai và cổng nghiệm thu

| Task con | Phụ thuộc | Bàn giao và điều kiện qua cổng |
|---|---|---|
| 02A · Chặn mất dữ liệu P0 | Đầu tiên | Bảo vệ merge hiện hành trên bản sao. T20a/b, T21–T23 của 01A không còn ghi đè tổng hỏng, mất khóa hoặc dọn nguồn chưa gộp. |
| 02B · Runtime, sổ tiến độ và chuyển đổi | A | Thành phần 1, 3, 4, 12. Nạp đúng 9.310 query, chạy lại không nhân đôi; thử crash, lease cũ, manifest khác, backup/restore và nhập dữ liệu cũ sang đích mới thành công. |
| 02C · Feed và tạm dừng truy cập | B | Thành phần 2, 11 và retry query của 5. Fixture thu link muộn, feed rỗng, danh sách ảo hóa, limited view cùng dấu cuối, CAPTCHA, 429 đều đạt điều kiện ở bảng trên. |
| 02D · Chi tiết, quyết định ngành và danh tính | B, C | Thành phần 5–7. Sáu trường khớp mẫu có nhãn, luôn rỗng năm trường; mọi URL có quyết định hoặc việc chờ có nguyên nhân. Không gộp nhầm chi nhánh. |
| 02E · Xuất JSON từ DB | A, B, D | Thành phần 8. Xuất lặp cùng snapshot có cùng hash; nhập dữ liệu lịch sử và xuất thử có bảng đối chiếu khóa/trường. Mất tiến trình giữa công bố và ghi generation phục hồi được. |
| 02F · Điều phối và giám sát | B–E | Thành phần 9–10. Chạy 1→2→4 worker trên tải giả, tiêm lỗi có kiểm soát, thu hồi việc treo, chặn token hết hạn và tạm dừng toàn phiên khi nguồn hạn chế. |
| 02G · Nghiệm thu tích hợp | A–F | Thực hiện cổng nghiệm thu bên dưới; lưu cấu hình, log, snapshot DB, bảng đối soát và hash JSON. Chỉ thử Maps thật trong phạm vi được duyệt. |

## 6. Nghiệm thu cuối và các câu hỏi còn mở

1. **Mục tiêu thử tải đề xuất:** 4 worker đồng thời trên fixture ngoại tuyến ít nhất 24 giờ, gồm feed chậm, link lặp, mỗi query nhiều đợt DOM và các lỗi đã nêu. Chạy trọn manifest 9.310 query bằng fixture có đáp án; so với chạy 1 worker phải khớp tập cạnh query–URL, địa điểm, lý do loại và nội dung xuất. Đạt khi 0 query thất lạc, 0 cạnh thiếu, 0 ghi trùng theo danh tính đã xác minh, 0 OOM kill, 0 browser sống ngoài vòng quản lý khi kết thúc. Ghi phân bố CPU/RAM, đĩa, độ trễ, thời gian phục hồi và xu hướng zombie ở cùng mức tải trước/sau lỗi. Ngưỡng cảnh báo và ngân sách retry cần hiệu chỉnh từ số đo 02F; tăng PID hoặc RAM kéo dài chưa giải thích phải chặn nghiệm thu.
2. **Đối soát vận hành:** tổng số query theo các trạng thái loại trừ nhau luôn bằng 9.310. Query chỉ hoàn tất khi đủ điều kiện ở đầu báo cáo. Một run chỉ công bố *hoàn tất toàn bộ* khi 9.310/9.310 query đạt, không còn việc chờ/khóa mơ hồ và bản xuất xác minh thành công. Bản xuất tạm nếu cần phải gắn trạng thái một phần trong manifest đi kèm. Khi nguồn hạn chế, kết quả đúng là run tạm dừng có thể tiếp tục; tuyệt đối không dùng trạng thái này để nghiệm thu độ phủ.
3. **Thử thật sau nâng cấp:** bắt đầu bằng một query, một worker, quan sát DOM và sáu trường trong cùng phiên được phép; chỉ mở rộng dần tới 4 khi không có hạn chế và đã duyệt phạm vi. Đối soát cả link chỉ tồn tại ngắn trong DOM. Đánh giá từng query trên tập Google Maps hiển thị được trong phiên. Chưa có cơ sở xác nhận mọi kết quả tiềm năng trên Maps hay độ chính xác thực địa của sáu trường: 01D đã dừng trước trang chi tiết.
4. **Giới hạn cần đo:** 01C ghi nhận quota CPU tương đương 4 lõi, RAM cgroup 16 GiB, mức tăng đỉnh 681,8 MiB với 4 worker trên fixture khoảng 8 giây. Cần đo tăng trưởng DB/WAL, chi phí sao lưu, dung lượng bản xuất, tốc độ thu hồi browser và độ bền sau mất VM trên nơi lưu trữ đích. Bộ dấu cuối/lỗi theo ngôn ngữ, trường hợp Maps chỉ hiện một địa điểm, alias giữa CID/FID/Place ID và chất lượng selector cần mẫu đối chứng riêng. Trường hợp chưa có quy tắc đã xác minh phải giữ trạng thái chờ. [Bằng chứng VM](TASK_01C_VM_ENVIRONMENT.md) · [Giới hạn phiên thực](TASK_01D_GOOGLE_MAPS_VALIDATION.md)

**Phạm vi bàn giao:** thiết kế và tiêu chí nghiệm thu cho Task 02. Quyết định triển khai 02A thuộc lần phê duyệt tiếp theo.
