# Chạy từ checkout độc lập

VM đã kiểm chứng dùng Linux, Python 3.12.14, SQLite 3.53.1, Playwright 1.65.3 và Chromium Headless Shell 159.0.8154.6. Dùng lại môi trường hiện có. Công cụ Excel cần pandas và openpyxl. [Phiên bản đã đo](../upgrade_tasks/evidence_02m/environment.json)

Từ gốc checkout, chạy phiên Chromium ngoại tuyến bằng lệnh sau.

```bash
export PLAYWRIGHT_BROWSERS_PATH=/workspace/.vendor-scrapper/browsers
export PYTHONDONTWRITEBYTECODE=1
py=/workspace/.vendor-scrapper/venv/bin/python
trial=$(mktemp -d)
"$py" run.py --sqlite --new --workers 4 --session "$trial/session" --output "$trial/output.json" --offline upgrade_tasks/evidence_02m/fixture.json
```

Khi Resume, giữ nguyên session, fixture, số Worker và tên output, đổi --new thành --resume. Đọc status.json trong session. Để chạy đủ 72 bài, cấp bản sao riêng đã kiểm tra checksum của data/data_restaurants.json, upgrade_tasks/evidence_02j/labels.json, upgrade_tasks/evidence_01d/events.jsonl và upgrade_tasks/evidence_01d/links_workers/links_restaurant_worker1.json đúng vị trí trong checkout thử. Đặt snapshot Vendor_Scrapper_backup_02j/restored cạnh thư mục checkout để tái hiện kiểm thử migration, rồi chạy `"$py" -m unittest discover -s tests -v`. Harness benchmark ghép cặp còn cần snapshot sau 02L. Với đường chạy JSON cũ, khôi phục đồng bộ data/ và các thư mục runtime/ theo docs/van_hanh.md trước khi dùng tiến độ cũ.

Dữ liệu lịch sử, runtime, checkpoint, link và một số đầu vào hồi quy được cấp riêng ngoài Git. Kiểm tra quyền truy cập snapshot và checksum trước khi dùng. [Danh mục file lưu riêng](../upgrade_tasks/HANDOVER_GITHUB_POST_02M.md) · [Hướng dẫn vận hành JSON](../docs/van_hanh.md)
