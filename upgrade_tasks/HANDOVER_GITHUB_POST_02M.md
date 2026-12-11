# Đồng bộ POST_02M lên Ngot

Nguồn là working tree work tại a20b9383820d9e80c7fc351002e86ab46cdc2a5c. Khi fetch, Ngot cùng commit nền. main tại 30f083ec3daa7328f959b1933bc78d10038d8602 đi trước đúng hai commit. 4e81c5a thay source kèm dữ liệu Hải Phòng, checkpoint, bytecode và Browser Profile. 30f083e sửa hai log Chromium. Checkpoint kế thừa trực tiếp Ngot và giữ riêng hai commit của main.

Snapshot riêng tại `/workspace/Vendor_Scrapper_POST_02M.o9ttwC/post_02m.tar.gz`, SHA-256 59b2255b6236aebf60098acc2b9632eddd9d6e4d9f3608ed8cd47c64f3cc949f. Đã giải nén và kiểm tra 563 file, gồm Git, tracked, untracked và ignored. Danh mục checksum là files.sha256, kết quả là restore.log cùng thư mục. Các snapshot Task cũ vẫn ở /workspace/Vendor_Scrapper_backup_02*/.

## File giữ riêng

Các file sau còn nguyên trên VM và trong snapshot. Nhóm dữ liệu, checkpoint, link, bản sao cũ và dấu vết phiên Maps được lưu riêng. Nhãn/điểm đánh giá 02J có URL lấy từ dữ liệu lịch sử. Bytecode gồm cả hiện vật UNKNOWN. Tệp từng có trong commit nền có thể vẫn đọc được qua lịch sử Git cũ.

- `Backup_Hanoi_Restaurant_Workers/flag_restaurant_worker1.json`
- `Backup_Hanoi_Restaurant_Workers/flag_restaurant_worker2.json`
- `Backup_Hanoi_Restaurant_Workers/links_restaurant_worker1.json`
- `Backup_Hanoi_Restaurant_Workers/links_restaurant_worker2.json`
- `__pycache__/fetch_bn_decree.cpython-312.pyc`
- `__pycache__/new_query_def.cpython-312.pyc`
- `__pycache__/scratch_check.cpython-312.pyc`
- `__pycache__/test_build_queries.cpython-312.pyc`
- `__pycache__/test_thanhhoa.cpython-312.pyc`
- `crawl_data2.json.merged`
- `data.json.bak_before_merge`
- `data/data_restaurants.json`
- `data1.json`
- `restaurant/__pycache__/__init__.cpython-312.pyc`
- `restaurant/__pycache__/filters.cpython-312.pyc`
- `runtime/Flag_Worker/flag_restaurant_worker1.json`
- `runtime/Flag_Worker/flag_restaurant_worker2.json`
- `runtime/crawl_data/data-scraper-restaurant-1.json.merged`
- `runtime/crawl_data/data-scraper-restaurant-2.json.merged`
- `runtime/links_workers/links_restaurant_worker1.json`
- `runtime/links_workers/links_restaurant_worker2.json`
- `upgrade_tasks/evidence_01d/events.jsonl`
- `upgrade_tasks/evidence_01d/links_workers/links_restaurant_worker1.json`
- `upgrade_tasks/evidence_01d/worker.log`
- `upgrade_tasks/evidence_02j/labels.json`
- `upgrade_tasks/evidence_02j/scores.json`

## Tiếp nhận

Đọc AGENTS.md và HANDOVER/CURRENT_PROGRESS.md, sau đó dùng HANDOVER/ENVIRONMENT_SETUP.md. Mốc tiếp theo là 02N, chờ giao nhiệm vụ. Lấy SHA checkpoint từ commit có tiêu đề chính xác `checkpoint: Vendor_Scrapper upgrade through Task 02M`. Trạng thái tại thời điểm lập checkpoint là chờ push và đối chứng remote.
