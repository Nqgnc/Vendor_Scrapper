# Task 01B.1 — Chuẩn nghiệp vụ thu thập nhà hàng từ Google Maps

**Kết luận ngày 10/12/2026, commit `a20b938`.** Bộ điều phối sinh đủ **9.310 query chuẩn**, nhưng hiện tại không thể xác nhận từng query đã tải hết kết quả, từng link đã được giải quyết hay từng trường trống thực sự vắng trên Maps. Đơn vị cần nghiệm thu là **từng query và toàn bộ link xuất hiện trong kết quả của nó**. Một worker báo hoàn tất chưa cung cấp đủ bằng chứng đó.

## 1. Mục tiêu và luồng cần đạt

Thu thập tối đa nhà hàng và cơ sở ăn uống trong kết quả Maps có thể truy cập, dùng nguyên danh sách do `map_scraper_restaurant.build_full_query_list()` trả về. Giữ nguyên nội dung, từ khóa và địa bàn của mọi query. Địa danh trong query xác định nội dung tìm kiếm; riêng việc tên hay URL có từ khóa mơ hồ chưa đủ căn cứ để bỏ địa điểm.

Với **mỗi query**, nhập nguyên văn vào ô tìm kiếm → chờ danh sách hiện ra → cuộn đến khi có căn cứ đã tải hết phần truy cập được → lưu mọi link xuất hiện và quan hệ với query → mở đúng trang chi tiết → đọc sáu trường Maps → lưu JSON → đối soát từng link, lưu tiến độ rồi tiếp tục. Một địa điểm xuất hiện ở hai query có thể dùng chung một bản ghi chi tiết, nhưng vẫn phải đối soát được ở cả hai query. Chi nhánh khác nhau cần bản ghi riêng. Link timeout phải còn trong danh sách thử lại; query còn lỗi hoặc chưa xác nhận hết danh sách phải giữ trạng thái chưa hoàn tất.

## 2. So sánh với luồng thực tế

| Khâu | Hành vi hiện tại và hệ quả |
|---|---|
| Sinh và phân công query | Đã gọi hàm gốc ngoại tuyến: 9.310 chuỗi, 9.310 giá trị khác nhau, từ “nhà hàng Khánh Hòa” đến “bistro xã Phước Trung Bác Ái Ninh Thuận”. Hai worker mặc định nhận 4.655 query mỗi bên. Worker thứ hai đảo thứ tự phần của mình. Phân công đủ không chứng minh đã thực hiện đủ: cờ cũ, ngưỡng link hoặc lỗi tải có thể khiến query không được xử lý thành công. [Sinh query](../map_scraper_restaurant.py#L1356) · [Chia phần](../run.py#L182) · [Đảo thứ tự](../run.py#L229) |
| Tìm kiếm | Code thay khoảng trắng bằng dấu cộng rồi mở URL Google Maps Search trực tiếp. Chờ DOM, sau đó chờ tối đa 8 giây cho danh sách; hết thời gian chờ danh sách vẫn đi tiếp. Không có bước nhập ô tìm kiếm hay xác minh Maps đã hiển thị danh sách cho đúng query. [Tạo URL và chờ](../map_scraper_restaurant.py#L765) |
| Cuộn và điều kiện dừng | Quét các thẻ liên kết có `/maps/place/`, cuộn khung kết quả xuống đáy hoặc nhấn End, cuộn cửa sổ và nghỉ 1,2 giây. Dừng sau **4 lượt liên tiếp số link mới được chấp nhận không tăng**, khi đạt ngưỡng hoặc bị ngắt. Không kiểm tra tín hiệu cuối danh sách. Bốn lượt toàn link trùng, bị lọc, hoặc tải chậm có thể làm dừng trước một nhóm kết quả mới. [Vòng cuộn](../map_scraper_restaurant.py#L795) |
| Giới hạn kết quả | Không có quota độc lập cho từng query. Bước tìm link dùng danh sách **cộng dồn theo worker**, so với `max_results - len(results)`; trong bước này chưa thu bản ghi chi tiết mới. Đạt ngưỡng có thể cắt danh sách trong query hiện tại và đánh dấu xong bước tìm link dù còn query phía sau. CLI điều phối mặc định 100.000 mỗi worker, trợ giúp ghi 10.000; CLI nhà hàng trực tiếp mặc định 5.000. [Kiểm tra ngưỡng](../map_scraper_restaurant.py#L757) · [Cắt danh sách](../map_scraper_restaurant.py#L830) · [CLI điều phối](../run.py#L584) |
| Ghi nhận link, lọc và mở chi tiết | Worker gom link của **nhiều query trước**, rồi mới duyệt chi tiết toàn bộ danh sách của worker. Trước khi mở, code bỏ khóa đã thấy và loại theo chuỗi trong tên giải mã từ URL. Vì thế “Marugame Udon” có thể bị loại bởi “game” dù hàm lọc chi tiết có ngoại lệ. Sau khi mở, `is_restaurant` tiếp tục xét tên/category. Thiếu điện thoại hoặc website không chặn lưu; thiếu category vẫn có thể bị loại nếu tên không khớp. [Lọc sớm](../map_scraper_restaurant.py#L801) · [Bắt đầu bước chi tiết](../map_scraper_restaurant.py#L874) · [Lọc ngành](../map_scraper_restaurant.py#L1000) |
| Lỗi và đối soát | Query tải lỗi sau 3 lần vẫn được ghi chỉ mục rồi bỏ qua. Link chi tiết hết retry có thể vào `processed_keys`. Cờ chỉ giữ query/link gần nhất, tổng cộng dồn và tập khóa theo worker. Không có bảng liệt kê cho từng query các link xuất hiện, trùng, đã lưu, bị loại có lý do hoặc còn lỗi. Khi vòng lặp kết thúc không bị ngắt, worker có thể ghi `completed`. Cha vẫn gộp sau khi worker thoát lỗi. [Lỗi query](../map_scraper_restaurant.py#L781) · [Lỗi link](../map_scraper_restaurant.py#L923) · [Cờ hoàn tất](../map_scraper_restaurant.py#L1133) · [Giám sát và gộp](../run.py#L268) |
| Danh tính và chi nhánh | Merge dùng khóa rút từ URL và bỏ dòng đến sau nếu trùng khóa. Task 01B đã tái hiện cùng địa điểm có Place ID và FID thành hai dòng; ngược lại, hai URL chỉ khác tham số `cid` có thể thành một khóa. Chưa có đối soát danh tính sau điều hướng để xác nhận mọi trường lấy từ đúng chi nhánh. [Khóa Maps](../map_scraper_restaurant.py#L57) · [Merge](../run.py#L334) · [Ca D1–D7](TASK_01B_DATA_QUALITY.md) |
 
## 3. Hợp đồng JSON và sáu trường Maps

Mỗi địa điểm có đúng 12 khóa theo mẫu dưới đây. `stt` là số nguyên; 11 trường còn lại là chuỗi. Ví dụ do người dùng cung cấp minh họa việc giữ nguyên URL Facebook ở ô website của Maps.

```json
{
  "stt": 1,
  "title": "Mê ốc Hải Phòng",
  "cuisineType": "Seafood restaurant",
  "email": "",
  "phone": "+84923298882",
  "address": "lô 15 P. Thế Lữ, Hồng Bàng, Hải Phòng 180000, Vietnam",
  "url": "https://www.google.com/maps/place/...",
  "totalScore": "",
  "website": "https://www.facebook.com/profile.php?id=61590330314598",
  "facebook": "",
  "instagram": "",
  "source": ""
}
```

| Trường | Đánh giá so với hợp đồng |
|---|---|
| `stt` | Worker tự đánh số; merge đánh lại liên tục từ 1. [run.py](../run.py#L353) |
| `title` | Ưu tiên H1, sau đó dùng tiêu đề trang hoặc tên giải mã từ URL. Giá trị dự phòng từ URL không xác nhận được tên hiển thị trên trang chi tiết. [Đọc tên](../map_scraper_restaurant.py#L945) |
| `cuisineType` | Đọc qua nhiều selector. Ca E3 của Task 01B có loại hình hiển thị nhưng lưu rỗng; ca E5 lại lưu nút “Directions” thành loại hình. [Đọc category](../map_scraper_restaurant.py#L415) |
| `phone` | Chỉ đọc nút điện thoại đầu, tách theo một số dấu phân cách và kiểm tra độ dài. Có thể bỏ số ở nút thứ hai, số chỉ hiện qua liên kết điện thoại, hoặc hai số ngăn bằng “ - ”. [Đọc điện thoại](../map_scraper_restaurant.py#L976) |
| `address` | Chỉ đọc nút đầu có `data-item-id` bắt đầu bằng `address`. Thiếu selector thì ghi `"N/A"`, sai quy ước chuỗi rỗng. Trang thiếu địa chỉ và trang có địa chỉ ngoài selector có thể cho cùng đầu ra. [Đọc địa chỉ](../map_scraper_restaurant.py#L972) |
| `url` | Nếu phát hiện Place ID, code tự dựng URL tìm kiếm có tên và ID; trường hợp khác giữ link từ danh sách. Không luôn lưu URL của trang chi tiết đã xác nhận. [Tạo URL](../map_scraper_restaurant.py#L1030) |
| `website` | Bước scrape lấy nguyên `href` của thẻ website đầu tiên khớp selector trên Maps. Nếu đó là Facebook, Instagram hay đường dẫn khác, nó vẫn nằm trong `website`; không cần mở đích. Nếu thiếu selector thì ghi rỗng, chưa phân biệt Maps thiếu với đọc lỗi. [Đọc website](../map_scraper_restaurant.py#L990) |
| `email`, `totalScore`, `facebook`, `instagram`, `source` | Bản ghi mới có đủ năm khóa. Bốn trường ngoài `totalScore` được khởi tạo rỗng đúng yêu cầu. Code vẫn đọc số sao và điền `totalScore` khi tìm thấy, trái quy định mới. Luồng nghiệp vụ này chỉ dùng scrape Maps. [Khởi tạo bản ghi](../map_scraper_restaurant.py#L1053) |
 
## 4. Nội dung cần nâng cấp và tiêu chí nghiệm thu

1. **Theo dõi đủ query.** Dùng nguyên danh sách chuẩn làm đầu vào và gắn tiến độ với đúng bộ query. Mỗi query phải có trạng thái riêng. Chạm giới hạn, ngắt giữa chừng hoặc danh sách tải lỗi phải để lại phần việc có thể tiếp tục.
2. **Xác nhận hết danh sách.** Ghi nhận từng link xuất hiện trước khi xét ngành, kể cả link đã thấy ở query khác. Phân biệt “đã tới cuối”, “tạm thời chưa có link mới” và “không xác minh được”. Chỉ trạng thái đầu đủ căn cứ kết thúc bước cuộn.
3. **Khôi phục và đối soát.** Lưu quan hệ query–link và kết quả xử lý riêng với dữ liệu địa điểm, để giữ nguyên JSON nghiệp vụ. Mỗi link phải quy được về một bản ghi đã lưu, một địa điểm trùng đã xác minh, một quyết định loại có bằng chứng từ chi tiết hoặc một lỗi còn chờ. Chỉ hoàn tất query khi đã xác nhận cuối danh sách, ghi dữ liệu thành công và không còn mục chưa giải quyết.
4. **Đọc đúng địa điểm và hợp đồng trường.** Kiểm tra danh tính sau khi mở chi tiết, cải thiện selector và ghi riêng lý do thiếu. Giữ địa điểm thiếu trường tùy chọn; để trống giá trị Maps không cung cấp. Kiểm tra đủ 12 khóa, đúng kiểu, giữ nguyên website Maps, và luôn để trống năm trường quy định.
5. **Gộp theo địa điểm, bảo toàn chi nhánh.** Đối chiếu các dạng định danh, giữ liên hệ với mọi query đã trả về địa điểm. Đưa cặp chưa phân xử vào diện cần kiểm tra để tránh gộp nhầm chi nhánh hay mất giá trị Maps đã đọc.
 
**Căn cứ và giới hạn.** Số query và cách chia đã được kiểm tra ngoại tuyến. Hành vi timeout, checkpoint, merge và lỗi selector kế thừa từ các phép thử đã báo cáo. Chưa có bằng chứng trên Maps trực tiếp để định lượng số link bị bỏ sót trong một query thực tế. Task 01B.1 chỉ bàn giao chuẩn nghiệp vụ và kết quả đối chiếu mã nguồn. [Task 01](TASK_01_CODE_UNDERSTANDING.md) · [Task 01A](TASK_01A_DATA_INTEGRITY.md) · [Task 01B](TASK_01B_DATA_QUALITY.md)
