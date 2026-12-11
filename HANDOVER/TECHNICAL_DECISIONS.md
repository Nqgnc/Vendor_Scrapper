# Quyết định kỹ thuật đang có hiệu lực

- Dùng nguyên manifest của restaurant/queries.py. SHA-256 của JSON UTF-8 compact là 05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699.
- Tìm link trước, đọc chi tiết sau trong từng phân hoạch cố định. Mỗi quan sát giữ quan hệ với query nguồn. Chứng cứ kết thúc danh sách và trạng thái RESTRICTED quyết định tiến độ. Khi gặp giới hạn truy cập, dừng toàn phiên.
- Sáu trường Maps là title, cuisineType, phone, address, url và website. Lấy website hiển thị trên Maps. stt tự đánh số. email, totalScore, facebook, instagram, source là chuỗi rỗng. Thứ tự xuất theo restaurant/detail.py.
- SQLite giữ manifest, lease có token, retry, liên kết, quyết định định danh và dữ liệu đã commit. Coordinator quản lý publisher tập trung và đối soát trước DONE. Heartbeat ở bộ nhớ dùng chung; deadline monotonic giám sát luồng chính. Phục hồi Page, Browser hoặc Worker tùy phạm vi lỗi.
- Cổng JSON hiện hành vẫn dùng cấu trúc data/ và runtime/ riêng. [Vận hành JSON](../docs/van_hanh.md) · [Luồng SQLite](../upgrade_tasks/TASK_02M_WORKER_BROWSER_RECOVERY.md)

Căn cứ theo thành phần gồm [phân công query](../upgrade_tasks/TASK_02F_QUERY_ASSIGNMENT_STATE.md), [quan hệ nguồn](../upgrade_tasks/TASK_02H_QUERY_LINK_PLACE_RELATIONSHIP.md), [timeout và retry](../upgrade_tasks/TASK_02I_TIMEOUT_RETRY_RECOVERY.md), [lọc và định danh](../upgrade_tasks/TASK_02J_FILTER_DEDUPLICATION.md) và [hợp đồng xuất](../upgrade_tasks/TASK_02K_DATA_EXTRACTION_JSON.md). Khi thay đổi quyết định, ghi Task, lý do, phạm vi tác động và liên kết bằng chứng nghiệm thu.
