# Task 02G – Tìm kiếm và cuộn Google Maps

**Đủ điều kiện nghiệm thu giai đoạn tìm link trong chế độ SQLite thử nghiệm ngoại tuyến.** Khi phát lại hợp tập URL từng quan sát ở 01D, adapter lưu đúng **23/23 URL**, gồm “Hòn Cò Resort - Cà Ná”. Trang đồng thời hiện dấu cuối danh sách và Limited View nên query dừng ở **RESTRICTED**. Khi mở lại database, hàng đợi vẫn chặn cấp việc. Độ đầy đủ trên Google Maps thực tế còn **UNKNOWN**. [Đối soát URL](evidence_02g/integrity.json) · [Ảnh fixture hạn chế](evidence_02g/limited.png)

## Nguyên nhân và kết quả đối chứng

Luồng cũ đếm các link còn lại sau khi áp dụng khóa định danh, danh sách khóa đã xử lý và bộ lọc tên. Sau bốn vòng số lượng đứng yên, Worker thoát vòng cuộn và có thể tăng cursor query. Ba nguyên nhân làm số đếm đứng yên là feed tải muộn, URL mới có cùng khóa và tên khớp từ khóa bị loại. Task 01C đã thấy Worker kết thúc với 1/2 link trong fixture tải chậm. Task 01D xác minh một URL bị loại do từ “resort”. [Vòng lặp cũ](../restaurant/maps_scraper.py#L423) · [Kết quả 01C](TASK_01C_VM_ENVIRONMENT.md) · [Kết quả 01D](TASK_01D_GOOGLE_MAPS_VALIDATION.md)

| Đối chứng | Kết quả |
|---|---|
| 23 URL nguyên văn từ log DOM 01D | File Worker cũ có 22/23 (95,65%). Khi phát lại cùng tập URL trong HTML ngoại tuyến, SQLite mới có 23/23, thiếu 0, thừa 0. Đây là phép phát lại hợp tập, không tái dựng thời điểm xuất hiện của từng thẻ trong phiên thật. |
| Fixture cuộn muộn và ảo hóa | Trong hơn bốn mẫu liên tiếp chỉ có một URL. Sau khi cuộn, feed thay danh sách, một thẻ đổi href rồi bị xóa. Đáp án bốn URL, gồm URL resort và hai biến thể cid, khớp từng chuỗi với SQLite. |
| Trang rỗng và trang đang tải | Thông báo rỗng rõ ràng sau loading cho DISCOVERED với 0 URL. Loading kéo dài tới deadline cho INCOMPLETE với 0 URL. |

[DOM tải muộn và từng lô](evidence_02g/late.json) · [Tập URL nguyên văn và dấu hiệu hạn chế](evidence_02g/limited.json)

## Adapter và trạng thái

- **Tìm kiếm.** Adapter dùng chuỗi nguyên văn từ lease, mã hóa một lần vào tham số query và kiểm tra yêu cầu điều hướng thực tế của main frame. Adapter so khớp ô tìm kiếm nếu có. Khi URL trang đổi, cần ô tìm kiếm khớp query mới chấp nhận bằng chứng. Trang mới được tạo cho từng lease. [maps_access.py](../restaurant/maps_access.py)
- **Thu thập.** Script cài trước mã trang theo dõi thẻ mới, thẻ bị tháo và giá trị href trước/sau khi thay đổi. Mỗi mẫu đọc lại DOM, thu cả các URL thoáng xuất hiện trong cùng document, đo vị trí cuộn, chiều cao, loading và phiên bản thay đổi feed. Cuộn từng bước khoảng 85% chiều cao khung nhìn. Lưu nguyên href theo query, bỏ qua lần lặp đúng cùng chuỗi. [maps_dom.js](../restaurant/maps_dom.js)
- **Kết thúc.** Feed cần dấu cuối hiển thị, đã đến đáy và có link. Trang một địa điểm cần URL địa điểm, tiêu đề và thành phần chi tiết. Trang rỗng cần thông báo rỗng và không có link quan sát mâu thuẫn. Tín hiệu phải ổn định, hết loading và hết fetch/XHR đang chờ. Mặc định chờ ổn định 1,5 giây, lấy mẫu mỗi 350 ms, với trần 90 giây, 180 vòng hoặc 10.000 URL. Khi chỉ chạm trần, adapter giữ cả lô cuối rồi ghi INCOMPLETE.
- **Giới hạn truy cập.** Limited View, CAPTCHA, trang thử thách và HTTP 401/403/429/451 được ưu tiên trước dấu cuối. Transaction lưu lô hợp lệ và chuyển query sang RESTRICTED. Khi phiên có query RESTRICTED, các lần claim tiếp theo bị chặn. Worker đang giữ query khác có thể lưu lô đang xử lý và dừng ở INCOMPLETE. Lỗi Browser, mạng, query sai hoặc feed biến mất cũng giữ trạng thái chưa hoàn thành.
- **SQLite.** Database tìm kiếm mới dùng schema v3 với cấu hình riêng. DISCOVERED nhả lease sau khi ghi bằng chứng. Các database v1/v2 tiếp tục dùng giao diện 02E/02F. Từng lô kiểm tra token, chủ lease và hạn dùng ngay trong transaction. Adapter gia hạn trước điều hướng và định kỳ ngoài tác vụ mạng. Các link quan sát chưa có kết quả chi tiết. Chế độ tìm kiếm không tạo bản ghi nhà hàng hay chuyển sang COMPLETED. [query_queue.py](../restaurant/query_queue.py) · [run_store.py](../restaurant/run_store.py)

## Nghiệm thu ngoại tuyến

| Ca | Trạng thái | Quan sát |
|---|---|---|
| G01 | PASS | Giữ nguyên dấu tiếng Việt, khoảng trắng đầu/cuối và các ký tự + / & ? #. Ô tìm kiếm sai cho INCOMPLETE. |
| G02 | PASS | Feed nhiều địa điểm có dấu cuối, thu đủ 4/4 URL. |
| G03 | PASS | Trang chi tiết duy nhất lưu đúng URL hiện hành, dừng ở DISCOVERED. |
| G04 | PASS | Phân biệt loading, kết quả rỗng tường minh và deadline. |
| G05 | PASS | Thu được đợt link muộn sau hơn bốn vòng không tăng. |
| G06 | PASS | URL vẫn được giữ khi thay danh sách, đổi href và tháo thẻ giữa hai mẫu. |
| G07 | PASS | So tập URL thô, giữ link resort và các biến thể cid trước lọc. |
| G08 | PASS | Lưu bằng chứng query, tín hiệu cuối, trạng thái feed, loading và số URL. |
| G09 | PASS | Feed biến mất cho INCOMPLETE. Các ca giới hạn kỹ thuật và giới hạn truy cập không tạo end_proof. |
| G10 | PASS | Limited View cùng dấu cuối, CAPTCHA và HTTP 429 đều cho RESTRICTED. Kiểm tra cả Worker khác và mở lại phiên. |
| G11 | PASS | Timeout điều hướng, lỗi fetch, đóng trang và giới hạn hai link đều cho INCOMPLETE. Trần hai link vẫn lưu đủ bốn URL cùng lô. |
| G12 | PASS | Lease mới được gia hạn qua hạn ban đầu. Thu hồi token trước lúc ghi chặn lô cũ. Tiêm lỗi SQLite đúng lúc ghi end_proof giữ nguyên các link đã commit, trạng thái vẫn RUNNING để thu hồi lease. |
| G13 | PASS | SIGKILL Worker sau commit đầu. Trên DB thử, dịch mốc hết hạn để cấp lại ngay. Worker mới thấy ba URL khác, kết quả cuối giữ đủ cả bốn. |
| G14 | PASS | 1/2/4 tiến trình Chromium dùng chung queue trong từng phép thử ngắn. Đối soát đúng từng cặp query–URL, lần lượt 1/2/4 cặp DISCOVERED. |
| G15 | PASS | Chạy lại E01–E12, crash checkpoint JSON, hồi quy CLI/Chromium, module, migration và bộ F01–F13. Fixture hàng đợi 02F vẫn đối soát đủ 9.310 ID. |

[Bộ thử 20 ca Chromium](../tests/test_maps_access.py) · [HTML động](../tests/fixtures/maps_search.html) · [Log nghiệm thu](evidence_02g/final.log) · [Hồi quy lưu trữ](evidence_02g/storage.log) · [Hồi quy hàng đợi](evidence_02g/queue.log) · [Hồi quy CLI](evidence_02g/e13.log)

## Bảo toàn và tái hiện

Snapshot trước sửa nằm tại `/workspace/Vendor_Scrapper_backup_02g/post_02f.tar.gz`, SHA-256 `06be81893b52043a13638ddd42dbdf84f9a58e91e25237c2e778a9294e46f896`. Đã giải nén và xác minh 247 file. Trong 142 file dự án ban đầu ngoài metadata Git, hai file thay đổi là query_queue.py và run_store.py. File tổng 14.711 dòng, sáu file runtime, các đối tượng UNKNOWN và báo cáo cũ đều khớp snapshot. Bộ 9.310 query khớp từng byte với baseline 02A, SHA-256 `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699`. [Checksum trước/sau](evidence_02g/integrity.json) · [Đối soát migration](evidence_02g/migration.json)

Dùng Python và Chromium của dự án, từ thư mục gốc chạy `PYTHONPATH=. timeout 180 python tests/test_maps_access.py`. CLI thử riêng nhận database, file HTML và chỉ số query. Ví dụ `python -m restaurant.maps_access /tmp/maps-02g.sqlite upgrade_tasks/evidence_02g/cli.html --index 9309`. Thiết lập `PLAYWRIGHT_BROWSERS_PATH=/workspace/.vendor-scrapper/browsers`. Khi kiểm CLI, phát hiện HTML tiếng Việt thiếu charset làm dấu cuối không khớp. Sau khi chỉ định UTF-8, lần chạy mới và lần mở lại cùng trả trạng thái DISCOVERED. [Kết quả CLI](evidence_02g/cli-utf8.log)

## Giới hạn và chuyển tiếp

**UNKNOWN trên nguồn thật.** Việc nhận diện phụ thuộc vào dạng URL Maps, cấu trúc DOM và ngôn ngữ thông báo đã hỗ trợ. Cửa sổ ổn định hữu hạn không chứng minh nguồn sẽ không thay đổi sau đó. Adapter quan sát main document trên www.google.com. Iframe, shadow DOM đóng, chuyển document giữa hai mẫu và các dạng URL chưa nhận biết có thể làm thiếu quan sát. Link chỉ nằm trong bộ nhớ trình duyệt ở thời điểm crash cần được trang trả lại khi resume. Thử tải 1/2/4 Worker ở đây là thử ngắn hạn.

**Đầu vào cho 02H** là ID query, từng URL thô, bằng chứng cuối và trạng thái chưa giải quyết của từng link. Việc xác minh hai URL cùng địa điểm, xử lý từng link và điều kiện hoàn thành toàn bộ query thuộc các bước sau. Đường chạy thu thập hiện hành vẫn dùng JSON.
