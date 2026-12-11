# Task 01B — Chất lượng dữ liệu Google Maps và độ chính xác của bộ lọc

**Phạm vi ngày 09/12/2026.** Kiểm tra checkout `/workspace/Vendor_Scrapper`, commit `a20b938`. Hai file tổng có **3.921 dòng lưu trú và 14.711 dòng nhà hàng**. Phép đo chỉ dùng tên, loại hình, địa chỉ, điện thoại và URL Google Maps. Các phép thử có ghi dùng thư mục tạm. [Báo cáo Task 01](TASK_01_CODE_UNDERSTANDING.md) · [Báo cáo Task 01A](TASK_01A_DATA_INTEGRITY.md)

| Phát hiện chính | Bằng chứng |
|---|---|
| **Bộ lọc ngành vừa giữ nhầm vừa loại nhầm.** | Giữ nhà cung cấp chăn ga khách sạn và cả Vịnh Vân Phong. Loại khách sạn 3 sao có chữ “massage”. Ngoại lệ dành cho “Marugame Udon” hoạt động ở bước chi tiết nhưng bị chặn ngay khi thu link. |
| **Phần lớn trong 2.616 dòng lưu trú bị loại có địa chỉ ngoài vùng truy vấn. Một phần bị loại nhầm.** | Đối chiếu phần cuối địa chỉ với cả Bắc Ninh và Bắc Giang cho thấy 2.570 dòng có dấu hiệu ngoài vùng, 38 dòng ghi rõ tỉnh đích, 8 dòng chưa đủ căn cứ theo phép đối chiếu này. Trong chiều ngược lại, 13 dòng được giữ dù địa chỉ ghi rõ tỉnh khác. |
| **Khóa URL khác nhau vẫn có thể chỉ cùng địa điểm.** | Có 123 cặp lưu trú khác khóa mà cùng tên và địa chỉ sau chuẩn hóa, cùng phần sau dấu hai chấm của FID. Trong đó 121 cặp còn có cùng số điện thoại không rỗng. Đây là các cặp ưu tiên đối soát. |

## 1. Dữ liệu và phương pháp đối chứng

**Đơn vị đo.** H là vị trí dòng trong `data.json`, R trong `data_restaurants.json`, O trong `data_removed_locations.json`, tính từ 1. X là số dòng Excel thực trong workbook tham khảo nhà hàng Hà Nội ở `Folder_ThamKhao/`, tiêu đề ở dòng 1. Các khóa H/R trong báo cáo trùng STT ở hai file tổng. Tỷ lệ đầy đủ tính trên toàn bộ từng file; phân loại ngành và địa lý là hai phép đánh giá độc lập.

**Mẫu thực gồm 136 lượt đánh giá.** Cả hai file tổng đều đã qua chọn lọc: toàn bộ H và R đều qua được hàm lọc ngành hiện hành. Vì vậy cần nguồn khác để quan sát quyết định loại. Với mỗi ngành, lấy 16 dòng được giữ từ file tổng và 16 dòng bị hàm hiện tại loại: lấy từ 43/2.442 dòng O cho lưu trú và từ 277/9.953 dòng X cho F&B. O là bản lưu lịch sử, X là dữ liệu tham khảo; kết quả chạy hàm hôm nay không xác lập nguyên nhân lịch sử của từng dòng. Với địa lý, mỗi ngành lấy 12 dòng ở mỗi tầng giữ, loại do “tỉnh khác”, loại do “nước ngoài”. Riêng nhà hàng, đây là mô phỏng gọi `location_filter`; `clean_data.py` trong checkout chỉ chạy cho lưu trú. [Bộ lọc lưu trú](../map_scraper_hanoi_spa.py#L244) · [Bộ lọc F&B](../map_scraper_restaurant.py#L347) · [Điểm gọi bộ lọc địa lý](../clean_data.py#L278)

Trong từng tầng, lấy các dòng có SHA-256 nhỏ nhất của chuỗi UTF-8 `01B|I|<id>` (ngành) hoặc `01B|G|<id>` (địa lý), ví dụ `data.json:339` hay `xlsx:7423`. Khi gán nhãn thủ công, trộn thứ tự và ẩn quyết định của bộ lọc. Nhãn ngành dựa trên dấu hiệu phục vụ ăn uống trực tiếp hoặc lưu trú ngắn ngày cho khách. Không tính nhà cung ứng, nội thất, thú cưng hay thuê trọ dài hạn. Trường hợp mâu thuẫn hoặc thiếu căn cứ ghi “?”. Nhãn địa lý ưu tiên địa chỉ, chấp nhận cả hai tỉnh trong từng bộ query hiện hành: Bắc Ninh/Bắc Giang, Khánh Hòa/Ninh Thuận. Phạm vi này dùng để đánh giá **một nhiệm vụ dùng bộ query hiện hành**; lịch sử của từng lô dữ liệu chưa xác định. [Địa bàn lưu trú](../map_scraper_hanoi_spa.py#L1444) · [Địa bàn F&B](../map_scraper_restaurant.py#L1356)

### Kết quả trên mẫu có nhãn

Mỗi ô là số dòng và tỷ lệ trên **số mẫu đã xác định được nhãn** trong hàng. “Đúng” bằng giữ đúng cộng loại đúng. Mẫu phân tầng giúp thấy lỗi ở cả hai chiều. Tỷ lệ trên mẫu không phải ước lượng tỷ lệ lỗi của mọi địa điểm trên Maps.

| Phép đánh giá | Có nhãn / đã xem | Giữ đúng | Giữ nhầm | Loại đúng | Loại nhầm | Đúng |
|---|---:|---:|---:|---:|---:|---:|
| Ngành lưu trú | 25/32 | 12 (48%) | 0 (0%) | 7 (28%) | 6 (24%) | **76,0%** |
| Ngành F&B | 26/32 | 16 (61,5%) | 0 (0%) | 9 (34,6%) | 1 (3,8%) | **96,2%** |
| Địa lý lưu trú | 36/36 | 12 (33,3%) | 0 (0%) | 23 (63,9%) | 1 (2,8%) | **97,2%** |
| Địa lý F&B, mô phỏng | 36/36 | 12 (33,3%) | 0 (0%) | 18 (50,0%) | 6 (16,7%) | **83,3%** |

Trong mẫu ngành, O102 là khách sạn 3 sao có chữ “massage”, O310 là `Ben Thanh Dorm` có category `2-star hotel`; cả hai bị loại. X7423 là “Nhà Hàng Ý LINH HỒ”, có category rác `Add hours` nên bị loại dù tên chỉ rõ nhà hàng. O319 “Hotel Nam Anh” có category `Asian restaurant`, vì vậy chưa thể phân xử ngành chính. Không bắt gặp giữ nhầm trong các tầng 16/12 dòng được giữ; rà soát có chủ đích trên file tổng đã tìm thấy phản ví dụ ở mục 3 và 4. Các phản ví dụ đó không được cộng ngược vào mẫu.

<details>
<summary>Đối chiếu 136 lượt gán nhãn theo dòng gốc</summary>

Các ô liệt kê dòng theo ký hiệu H, R, O, X ở trên. Dấu gạch ngang là không có dòng.

| Mẫu | Giữ đúng | Giữ nhầm | Loại đúng | Loại nhầm | Chưa xác định |
|---|---|---|---|---|---|
| Ngành lưu trú | H1923, H1334, H2277, H2015, H1571, H2504, H1015, H158, H2148, H1125, H3792, H544 | – | O2091, O1009, O2067, O953, O1365, O1782, O1639 | O102, O310, O266, O2060, O1479, O2263 | O319, O1748, H181, H1495, O1751, H433, H3851 |
| Ngành F&B | R7, R2715, R6653, R5001, R13357, R4796, R13569, R3181, R13198, R6582, R334, R8157, R13235, R11221, R6328, R5002 | – | X5356, X5673, X9102, X3292, X5944, X3804, X9416, X6520, X5396 | X7423 | X3825, X5901, X715, X3870, X3687, X7601 |
| Địa lý lưu trú | H251, H240, H3003, H1064, H1508, H719, H878, H241, H699, H318, H235, H489 | – | H1716, H2072, H1586, H2028, H3076, H2274, H1765, H2529, H1087, H1295, H1648, H3775, H2647, H1966, H1390, H3029, H3551, H3792, H3604, H2416, H3043, H3366, H3274 | H339 | – |
| Địa lý F&B | R13188, R2530, R1608, R6512, R12153, R14457, R12133, R11531, R12833, R6354, R12149, R3966 | – | R2895, R6790, R3460, R2846, R14051, R9711, R1631, R6878, R4559, R6800, R13960, R9215, R11836, R10479, R8505, R6860, R14578, R11192 | R4111, R4565, R13430, R5163, R6866, R5930 | – |

</details>

## 2. Chất lượng năm trường Google Maps

Giá trị có nội dung được tính sau khi bỏ khoảng trắng và các dấu thiếu như `N/A`. Một giá trị hiện diện vẫn có thể sai về ngữ nghĩa hoặc thuộc bản ghi khác.

| Trường | Lưu trú đủ / 3.921 | F&B đủ / 14.711 | Kiểm tra định dạng, đúng trường và giới hạn |
|---|---:|---:|---|
| Tên địa điểm | 3.921 · **100%** | 14.711 · **100%** | Có 8 H và 16 R có tên giống địa chỉ theo quy tắc bắt đầu bằng “Đường”, “Số + số”, hoặc số nhà kèm “đường/phường”. H878 mang nguyên tên “đường hoàng hoa thám, phường võ cường, tỉnh bắc ninh”. R1515 có số **227** ở đầu tên nhưng **301** ở địa chỉ. Đây là dấu hiệu cần kiểm tra, chưa xác định bên nào ghi sai. |
| Category / cuisineType | 3.872 · **98,75%** | 14.350 · **97,55%** | Thiếu 49 H và 361 R. Có 25 H và 12 R còn ký tự phân cách cuối như `4-star hotel·`. H223 “H Hotel Bac Ninh” mang category `Barber shop`. Trong nguồn X có nút giao diện lọt vào trường loại hình ở X7423. |
| Địa chỉ | 3.907 · **99,64%** | 14.674 · **99,75%** | 14 H và 37 R là `N/A`. Ba R chỉ ghi “Vietnam”, gồm R6521, R8001, R8002. Chúng được tính là có nội dung nhưng không đủ để định vị đến tỉnh. Địa chỉ thiếu và địa chỉ khác tỉnh cần xử lý riêng. |
| Số điện thoại | 2.922 · **74,52%** | 11.075 · **75,28%** | Thiếu 999 H và 3.636 R. Tất cả số đã điền qua kiểm tra cấu trúc rộng (dấu + đầu tùy chọn, 9–15 chữ số mỗi số). Theo mẫu số Việt Nam phổ biến nêu dưới bảng, 114 H và 165 R cần phân loại thêm. H có số quốc tế ở địa chỉ nước ngoài. Chưa xác minh chủ thuê bao hay khả năng liên lạc. |
| Link Google Maps | 3.921 · **100%** | 14.711 · **100%** | Tất cả có host `www.google.com`, đường dẫn Maps và FID. Tên giải mã từ URL khác tên đã lưu sau chuẩn hóa ở 5 H và 9 R. Khác biệt có thể do cách viết, tên đổi hoặc cách cắt slug, chưa đủ để kết luận sai địa điểm. Khóa duy nhất theo code vẫn còn ứng viên trùng ở mục 5. |

Phép rà số Việt Nam dùng `0` + 9–10 chữ số, `+84` hoặc `84` + 9–10 chữ số, hay `1800/1900` + 4–6 chữ số. Đây là cờ kiểm tra định dạng. Trong số 165 R bị gắn cờ, 159 số bắt đầu bằng `+84` và có tổng cộng 11 ký tự tính cả dấu cộng. Việc tên trùng hệt category cũng chưa chứng minh ghi nhầm trường: H228 có `Hotel / Hotel`, R2621 có `Cafe / Cafe`.

### Kiểm thử trích xuất bằng Chromium

Chạy cả hai hàm `scrape_google_maps_multi` trên cùng bốn trang chi tiết HTML giả theo cấu trúc Maps, với URL có Place ID giả. Kết quả giống nhau ở hai ngành. Nội dung trang được biết trước nên có thể phân biệt thiếu trong trang thử với thiếu do selector. [Đọc tên, địa chỉ và điện thoại](../map_scraper_restaurant.py#L945) · [Lấy category](../map_scraper_hanoi_spa.py#L282) · [Tạo URL lưu trữ](../map_scraper_restaurant.py#L1031)

| Ca | Dữ liệu trang thử và kỳ vọng | Kết quả thực tế |
|---|---|---|
| E1 · DOM chuẩn | H1, category, nút địa chỉ, hai số xuống dòng trong nút đầu và URL có ID | **PASS** cho năm trường được thử. Tên, category, địa chỉ và ID đúng; hai số trong nút đầu được giữ. |
| E2 · Nút điện thoại thứ hai | Cùng trang E1 có số thứ ba ở nút riêng | **FAIL · P2.** Bỏ số thứ ba vì chỉ đọc phần tử đầu của danh sách nút. |
| E3 · DOM đổi | Trang hiển thị category, địa chỉ và số trong link `tel:`, dùng cấu trúc khác selector | **FAIL · P1.** Vẫn lưu dòng nhưng lần lượt ghi rỗng, `N/A`, rỗng dù cả ba giá trị xuất hiện trong HTML. |
| E4 · Trang thực sự thiếu trường | Không có H1, category, địa chỉ, số hoặc tiêu đề trang; URL có slug và ID | **PASS.** Lấy tên từ slug, giữ ID và để trống theo quy ước. Ba trường thiếu cho kết quả lưu giống hệt E3. |
| E5 · Nút lẫn vào category | Header có nút “Directions”, không có category | **FAIL · P2.** Selector dự phòng nhận `Directions` làm loại hình. |
| E6 · Hai số ngăn bằng “ - ” trên một dòng | Hai số 10 chữ số có thể tách được | **FAIL · P2.** Dấu gạch không nằm trong danh sách phân cách. Chuỗi sau khi bỏ ký tự thành 20 chữ số, cả hai số bị bỏ. |

## 3. Kiểm định bộ lọc ngành

Truy vấn chủ động ghép từ chỉ loại hình với địa bàn. Khi nhận kết quả, cả hai scraper còn **lọc hai lần**: loại sớm từ slug URL, sau đó xét tên và category ở trang chi tiết. Lưu trú có 33 mục nhận, 32 mục loại category và 241 mục loại theo chuỗi. F&B có 131 mục nhận theo category, 489 theo tên, 186 mục loại category, 220 mục loại theo chuỗi và 6 category mơ hồ với 38 từ cứu. Các con số đếm mục khai báo, không đo độ phủ thực tế. F&B ưu tiên nhánh category mơ hồ, sau đó xét danh sách loại, category nhận và cuối cùng tên. Lưu trú xét danh sách loại trước danh sách nhận. [Lưu trú](../map_scraper_hanoi_spa.py#L85) · [F&B](../map_scraper_restaurant.py#L212) · [Lọc URL sớm](../map_scraper_restaurant.py#L811)

**38 ca giả có nhãn biết trước**, tính quyết định sau **cả hai tầng**: F&B **16/24 PASS**, lưu trú **7/14 PASS**. Với các tên mơ hồ trong bộ giả, loại hình thực tế được định trước khi thử; với dữ liệu thực, vẫn dùng nhãn “?” nếu thiếu căn cứ.

| Ca | Kết quả và nguyên nhân |
|---|---|
| B01–12 · Món Việt, không dấu, quốc tế, viết tắt | **PASS.** Giữ đủ “Cơm tấm Út Lành”, “Phở 24”, “Bún chả Cô Tâm”, “Quán Ốc Bờ Kè”, “Lẩu bò Tí”, “Nướng ngói Sao”, “Com tam Suon”, “Pho Bo”, “Ramen Sakura”, “Sushi Rin”, “Pasta Paolo”, “KFC”, kể cả thiếu category. |
| B13–17, B23 · F&B bị loại nhầm | **FAIL · P1.** “NH An”, “Cơm Mai”, “Ốc Mai” thiếu category không được nhận. “An” có category `Restaurant` vẫn bị chặn do tên chỉ 2 ký tự. “Điện Biên Phủ Quán” và “Marugame Udon” qua được hàm chi tiết nhưng bị chặn sớm vì “điện” và “game”. [Ngoại lệ ở bước chi tiết](../map_scraper_restaurant.py#L390) |
| B18–19, B22, B24 · Ngoại lệ và loại đúng | **PASS.** Cùng `Butcher shop`, giữ “Kong Buffet” nhưng loại “Chợ bò Minh”. Loại garage và cửa hàng nguyên liệu có nhãn `Grocery store` trong hai mẫu âm. |
| B20–21 · F&B giữ nhầm | **FAIL · P1.** R8001 “Vịnh Vân Phong” (`Bay`) khớp “pho” trong “Phong”. R5247 “ÁO GHẾ NHÀ HÀNG TIỆC CƯỚI” (`Furniture store`) khớp “nhà hàng/tiệc cưới”. Cả hai xuất hiện trong file tổng và tái hiện được bằng hàm lọc. |
| B25–27, B33–35, B38 · Lưu trú đúng | **PASS.** Nhận “Khách sạn Hồng”, “Green Lodge”, “Khach san Minh” và tên “Hòa” có category Hotel. Loại khách sạn chó mèo, nhà trẻ, nhà trọ sinh viên theo phạm vi đánh giá. |
| B28–30, B36–37 · Lưu trú bị loại nhầm | **FAIL · P1** theo tiêu chí nhận khách ngắn ngày. “KS Minh” thiếu category và “An” có category Hotel bị bỏ. “Ben Thanh Dorm”, “Capsule Hotel Mây”, “Farmstay Lúa” bị từ khóa loại chặn. Hai loại hình capsule/farmstay cần xác nhận lại nếu doanh nghiệp chủ ý loại phân khúc này. |
| B31–32 · Lưu trú giữ nhầm | **FAIL · P1.** “Bếp khách sạn” (`Hotel supply store`) và “May Boutique” (`Clothing store`) được giữ do khớp từ ngành. Ví dụ thực H2049 bán chăn ga gối nệm khách sạn, category `Hotel supply store`. |

## 4. Địa lý và nguyên nhân 2.616 dòng bị loại

Cleaner đoán **một** tỉnh từ tối đa 200 dòng đầu. Nó ghép địa chỉ với tên, bỏ dấu và có cả dạng viết liền, rồi xét từ nước ngoài trước, tỉnh đích sau, tiếp đến tỉnh khác. Không có tín hiệu chặn thì mặc định giữ. Để giải thích kết quả Task 01, chỉ chạy lại các hàm quyết định trên năm trường đã tách, với đích tự nhận là **Bắc Ninh**. Đối chứng độc lập đọc riêng thành phần tỉnh ở cuối địa chỉ trước “Vietnam”, bỏ dấu/mã bưu chính và chấp nhận tiền/hậu tố tỉnh, thành phố. Địa chỉ có hậu tố quốc gia nước ngoài nhận diện được được xếp ngoài vùng. Địa chỉ mơ hồ để riêng. [Đoán tỉnh](../location_filter.py#L152) · [Thứ tự kiểm tra](../location_filter.py#L225)

| Quyết định trên H | Tổng | Địa chỉ ghi tỉnh đích | Tỉnh VN khác xác định được | Quốc gia ngoài VN xác định được | Chưa phân xử theo hậu tố |
|---|---:|---:|---:|---:|---:|
| Giữ | 1.305 | 1.257 | 13 | 0 | 35 |
| Loại vì tỉnh khác | 2.462 | 33 | 2.422 | 0 | 7 |
| Loại vì nước ngoài | 154 | 5 | 61 | 87 | 1 |
| **Tổng hai nhóm loại** | **2.616** | **38** | **2.483** | **87** | **8** |

- Trong **154** dòng bị gắn “nước ngoài”, **67** địa chỉ kết thúc bằng “Vietnam”. Có 61 dòng ghi tỉnh Việt Nam ngoài vùng, nên quyết định loại phù hợp phạm vi nhưng **lý do sai**. H339 “Le Indochina Hotel & Spa”, địa chỉ Kinh Bắc, Bắc Ninh bị loại vì `china` trong `Indochina`. H3029 “Bac Ha Threeland Homestay” ở Lào Cai cho thấy từ `lao` có thể chỉ một địa danh Việt Nam.
- Trong **2.462** dòng “tỉnh khác”, địa chỉ cho thấy 790 dòng ở TP.HCM và 433 ở Hà Nội. Có 33 địa chỉ ghi tỉnh đích Bắc Giang, gồm dạng không dấu H84 “Lục Ngạn District, Bac Giang, Vietnam”. Điều này giải thích chênh lệch với phép đếm 32 dòng có chữ “Bắc Giang” có dấu ở Task 01A. Ở chiều giữ nhầm, H682 “KS Bắc Ninh” có địa chỉ Củ Chi, TP.HCM.
- Nếu cũng gọi helper cho R với đích **Khánh Hòa**, nó giữ 9.612, loại “tỉnh khác” 5.001, loại “nước ngoài” 98. Hậu tố địa chỉ cho thấy **394** dòng khác tỉnh được giữ và **83** dòng có tỉnh đích bị loại (36 “tỉnh khác”, 47 “nước ngoài”). R264 “Cơm gà Nha Trang” ở TP.HCM được giữ. R4111 bán cháo ếch tại Nha Trang bị loại vì “Singapore” trong tên món. Đây là ước tính tác động nếu áp dụng helper cho F&B; không phải số dòng đã bị xóa khỏi file nhà hàng.

| Ca địa lý có nhãn biết trước | Kết quả |
|---|---|
| G01–04 · Địa chỉ cũ/mới trong nhiệm vụ hai tỉnh | **FAIL** cho “Lục Nam, Bắc Giang” và “Phan Rang, Ninh Thuận”; **PASS** khi cùng địa bàn được viết với tỉnh đích “Bắc Ninh” và “Khánh Hòa”. Từ điển dùng bốn nhóm tỉnh tách biệt. |
| G05–10 · Đồng âm, tên món, không dấu | **FAIL** cho “Sa Pa, Lào Cai” ngay cả khi đặt đích Lào Cai, “Le Indochina Hotel” ở Bắc Ninh và “Cơm gà Nha Trang” ở TP.HCM. **PASS** khi loại “Vientiane, Laos”, loại “Can Tho” ngoài đích Khánh Hòa, giữ “Tu Son, Bac Ninh”. |
| G11 · Đảo thứ tự 400 bản ghi, cùng nhiệm vụ hai tỉnh | **FAIL · P1.** Dùng 200 dòng cho mỗi tỉnh. Ở cả hai cặp tỉnh, đảo thứ tự làm đổi tỉnh tự nhận; chỉ nhóm đứng đầu được giữ. |

## 5. Định danh, trùng lặp và merge

Trên hai file tổng, số khóa theo `extract_unique_key` bằng số dòng, đúng với kết quả Task 01. Hàm lấy Place ID, sau đó thử FID dạng `!1s0x…:0x…` hoặc mã trong `!1s…`, cuối cùng bỏ phần query của URL. Nó không đối chiếu tên/địa chỉ/điện thoại và không quy đổi giữa các họ mã. Merge scrape gặp khóa đã có sẽ bỏ dòng đến sau. Cleaner độc lập chọn cả dòng có nhiều trường chuỗi được điền nhất. [Khóa Maps](../map_scraper_hanoi_spa.py#L51) · [Merge](../run.py#L334) · [Chọn bản trùng khi clean](../clean_data.py#L163)

| Bằng chứng từ dữ liệu thật | Nhận định |
|---|---|
| Chuẩn hóa tên, địa chỉ bằng cách bỏ dấu tiếng Việt, đổi chữ thường và thay dấu câu bằng khoảng trắng. Chỉ xét địa chỉ có nội dung. Có **137 cặp H và 4 cặp R** trùng cả hai giá trị. Có **122 cặp H và 1 cặp R** còn chung điện thoại không rỗng. | Đây là cặp ứng viên, không phải số dòng có thể xóa. Trong 137 cặp H có **123** cặp trùng phần sau của FID, cả 123 trùng tên và địa chỉ chuẩn hóa. H1/H1820 “Korea Hotel Bac Giang” cùng số và cùng đuôi `0x37828a27320d872b`, nhưng hai khóa đầy đủ khác nhau. |
| R7618/R10619 “Cocoly Ice Cream & Egg Coffee” / “Cocoly Ice Cream - Egg Coffee” cùng 127 Huỳnh Thúc Kháng và cùng số. R2374/R2417 “Family Restaurant” cùng số và số nhà 92/8 Hùng Vương; địa chỉ khác mã bưu chính 65000/650000. | Ứng viên trùng dù tên hoặc địa chỉ viết khác. Hậu tố FID riêng lẻ cũng không tìm được hết các cặp này. |
| R40/R4412/R6024 đều tên “Nhà Hàng Hương Quê” nhưng có địa chỉ ở Cầu Lùng, Bắc Ninh và Cam Lâm. H2829/H2831 cùng số và địa chỉ rút gọn Hữu Liên, nhưng một tên có “cs 2”. | Tên giống, số tổng đài chung hoặc địa chỉ thiếu số nhà không đủ để tự gộp các chi nhánh. |

| Ca có danh tính biết trước | Quan sát | Kết quả |
|---|---|---|
| D1 · Một nơi đổi tên, cách viết địa chỉ và URL, cùng Place ID | Hai dòng thành một khi tham số đổi giữa `query_place_id` và `place_id`. | **PASS** |
| D2 · Một nơi có URL Place ID và URL FID | Hai khóa khác họ, merge giữ cả hai. | **FAIL · P1** |
| D3 · Hai nơi khác nhau có URL `/maps/?cid=101` và `/maps/?cid=202` | Cả hai rơi vào khóa dự phòng `/maps/`, merge mất nơi thứ hai. Các URL trong hai file chính đang dùng FID, nên chưa quy được dòng mất lịch sử cho lỗi này. | **FAIL · P1** |
| D4–05 · Hai nơi cùng tên, hai chi nhánh cùng thương hiệu | Khác Place ID nên giữ đúng hai dòng ở cả hai ca. | **PASS** |
| D6 · Bản đến sau có thêm địa chỉ, loại hình và số, cùng khóa | Merge giữ bản đầu nghèo thông tin và bỏ hết ba giá trị mới. | **FAIL · P1** |
| D7 · Hai bản đồng điểm, mỗi bản đủ một trường khác nhau | Dùng `filled_count` và phép `max` đúng như cleaner, trên năm trường thử. Cả hai được 3 điểm; dòng đầu có địa chỉ thắng, số ở dòng sau không được giữ. | **FAIL · P2** |

## 6. Quy nguyên nhân và phương án nâng cấp

| Hiện tượng | Căn cứ để quy nguyên nhân |
|---|---|
| **Loại theo nghiệp vụ** | Có quyết định từ chối ở slug, hàm ngành hoặc địa lý. Một dòng bị loại vẫn có thể là quyết định đúng. Đối chiếu lý do và nhãn như B16, G05, H339. |
| **Không thu được vì lỗi kỹ thuật** | Có lỗi tải hoặc HTML chứa giá trị nhưng code bỏ qua như E3. Chỉ nhìn trường rỗng trong JSON không đủ phân biệt với Maps không cung cấp giá trị, như E4. |
| **Đã đọc nhưng chưa lưu / mất do checkpoint hoặc merge** | Task 01A T05 phân biệt kết quả chưa đến lượt ghi và còn khôi phục được; T08/T09 chứng minh cờ đi trước dữ liệu; T20–T22 chứng minh mất ở khâu gộp trong các điều kiện cụ thể. Không dùng các ca ấy để suy diễn thiếu ngành hoặc thiếu trường trong kho hiện tại. [Bằng chứng Task 01A](TASK_01A_DATA_INTEGRITY.md) |
| **Bỏ sót / trùng danh tính** | Có thể do khóa trùng giả (D3), khóa tách giả (D2) hoặc quy tắc ngành (B16). Cần URL, danh sách ứng viên và kết quả quyết định cùng phiên để gán nguyên nhân cho một địa điểm thực. |

**Đề xuất theo mức độ ảnh hưởng.** P1 dùng cho lỗi có thể làm mất/nhận sai cả nhóm địa điểm; P2 cho lỗi cục bộ về trường hoặc cần người duyệt; P3 cho chuẩn hóa hình thức. Task này chưa ghi nhận lỗi chất lượng P0 mới.

1. **P1 — Địa lý.** Truyền danh sách địa bàn đích từ job đến cleaner, ánh xạ đơn vị hành chính cũ/mới, ưu tiên thành phần tỉnh/quốc gia trong địa chỉ. Không dùng quốc gia trong tên món hoặc thương hiệu làm căn cứ duy nhất. Tách “ngoài vùng”, “nước ngoài” và “chưa xác định”. Dùng 38 H đang bị loại và 13 H đang được giữ trái với tỉnh ghi ở cuối địa chỉ làm bộ đối soát đầu tiên.
2. **P1 — Ngành.** Dùng cùng một quy tắc cho lọc URL và lọc chi tiết. Trì hoãn quyết định loại khi slug mơ hồ. So khớp theo từ/cụm từ, phân biệt đơn vị phục vụ khách với nhà cung cấp. Thống nhất với nghiệp vụ về dorm, capsule, farmstay và nhà nghỉ trước khi mở rộng từ khóa.
3. **P1 — Định danh và merge.** Đọc riêng Place ID, FID và tham số `cid`. Lưu quan hệ giữa các mã khi có bằng chứng. Dùng tên, địa chỉ và số làm tín hiệu tạo cặp cần duyệt; giữ riêng chi nhánh nếu còn mâu thuẫn. Khi cùng danh tính, bổ sung trường trống và ghi nhận xung đột.
4. **P1/P2 — Trích xuất.** Thêm ca DOM cho nhãn giao diện, địa chỉ ngoài selector chuẩn và nhiều nút điện thoại. Lưu trạng thái đọc từng trường để phân biệt không thấy phần tử, phần tử rỗng và giá trị bị loại do định dạng. **P3:** thống nhất ký tự phân cách cuối category và cách biểu diễn thiếu địa chỉ.

**Chưa thể xác minh.** Không có ảnh chụp HTML/DOM lúc thu thập cho từng bản ghi, danh mục chuẩn toàn bộ cơ sở, hay xác nhận độc lập về số điện thoại và chi nhánh. Báo cáo không suy ra độ bao phủ của toàn bộ Google Maps, nguyên nhân lịch sử của từng giá trị thiếu, hoặc số địa điểm duy nhất ngoài thực địa từ các tỷ lệ trên. Phạm vi bàn giao dừng ở Task 01B.
