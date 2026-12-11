import sys
import time
import json
import re
import os
import signal
import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urljoin
from config import paths
from .storage_io import bind, digest, encoded, lock, records, write_json
from .detail import phones, text as detail_text
from .filters import EXCLUDED_FNB_KEYWORDS, is_restaurant, classify_detail
from .identity import clean_text, extract_place_id, extract_title_from_url, maps_page, operational_key as extract_unique_key
from .queries import build_full_query_list

# Cấu hình hiển thị đúng tiếng Việt UTF-8 trên Terminal Windows
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        pass

from playwright.sync_api import sync_playwright

# ==================== CẤU HÌNH TRÌNH DUYỆT ĐĂNG NHẬP ====================
USE_MY_CHROME_PROFILE = False  # Đổi thành True để dùng Chrome thật đã đăng nhập của bạn (Lưu ý: Phải đóng Chrome trước khi chạy)
USER_PROFILE = os.environ.get('USERPROFILE', os.path.expanduser('~'))
CHROME_PROFILE_PATH = os.path.join(USER_PROFILE, r"AppData\Local\Google\Chrome\User Data")

# Profile Chromium riêng đã kích hoạt qua login_account.py
MASTER_AUTH_PROFILE_PATH = paths.PROFILE
AUTH_PROFILE_PATH = None  # Sẽ tự động nhận diện từ --profile-dir, sys.argv hoặc chrome_profile_master/.activated

CHECKPOINT_EVERY = 10  # Lưu checkpoint sau mỗi N địa điểm đã quét chi tiết, tránh mất dữ liệu nếu crash giữa chừng

LINKS_FOLDER = paths.LINKS
CRAWL_FOLDER = paths.WORKERS
LINKS_SAVE_EVERY = 10  # Lưu links ra file mỗi N links mới tìm được, phòng crash mất dữ liệu
FLAGS_FOLDER = paths.FLAGS
FLAG_SAVE_EVERY_LINKS = 10  # Lưu cờ và checkpoint mỗi N links đã xử lý ở Bước 2

# ==================== XỬ LÝ CTRL+C AN TOÀN ====================
_interrupted = False
_interrupt_count = 0

def _ctrl_c_handler(signum, frame):
    global _interrupted, _interrupt_count
    _interrupt_count += 1
    _interrupted = True
    if _interrupt_count >= 2:
        print(f"\n[!] Ctrl+C lần 2 - Thoát ngay!")
        sys.exit(1)
    print(f"\n[!] Ctrl+C! Đang hoàn thành thao tác hiện tại và lưu dữ liệu... (nhấn lần nữa để thoát ngay)")


def extract_category(page):
    """
    Lấy category/loại hình hiển thị ngay dưới tên địa điểm trên Google Maps.
    Ưu tiên tìm trong container header (ngay dưới H1) để tránh nhặt nhầm nút Add hours / Add a photo ở chân trang.
    """
    try:
        page.wait_for_selector('div.LBgpqf, div.skqShb, div.TIHn2, button[jsaction*="category"]', timeout=3000)
    except Exception:
        pass

    # Bộ lọc rác giao diện (cả tiếng Anh lẫn tiếng Việt): nút đóng góp, nút thêm thông tin
    trash_patterns = re.compile(
        r'^(add\b|thêm\b|suggest\b|đề xuất\b|claim\b|chỉnh sửa\b|see photos|xem ảnh)',
        re.IGNORECASE
    )
    trash_keywords = {
        "directions", "chỉ đường", "save", "lưu", "share", "chia sẻ",
        "add a photo", "thêm ảnh", "add photo", "see photos", "xem ảnh",
        "add hours", "thêm giờ mở cửa", "add opening hours", "thêm giờ",
        "add website", "thêm trang web", "add a website",
        "add phone number", "thêm số điện thoại", "add place's phone number",
        "suggest an edit", "đề xuất chỉnh sửa", "claim this business"
    }

    # Ưu tiên các selector nằm TRONG khối Header (dưới H1)
    selectors = [
        'div.LBgpqf .mgr77e',
        'div.skqShb .mgr77e',
        'div.TIHn2 .mgr77e',
        'div.LBgpqf button[jsaction*="category"]',
        'div.skqShb button[jsaction*="category"]',
        'div.TIHn2 button[jsaction*="category"]',
        'button[jsaction*="category"]',
        'button[jsaction*="pane.rating.category"]',
        '.mgr77e',
        '[itemprop=servesCuisine]',
    ]
    for sel in selectors:
        try:
            elements = page.locator(sel).all()
            for el in elements:
                text = clean_text(el.inner_text())
                # Loại bỏ ký tự phân cách như dấu chấm tròn ở đầu (ví dụ: "· Nhà hàng" -> "Nhà hàng")
                text = re.sub(r'^[·\s•.-]+', '', text).strip()
                if not text:
                    continue
                # Bỏ qua nếu chỉ là số hoặc sao rating (vd "4.4", "★★★★")
                if re.match(r'^[\d.,\s★]+$', text):
                    continue
                text_lower = text.lower().strip()
                if text_lower in trash_keywords or trash_patterns.search(text_lower):
                    continue
                if len(text) > 50:
                    continue
                return text
        except Exception:
            continue
    return ""


def atomic_save(all_results, output_file):
    write_json(output_file, all_results)


def setup_maps_resource_blocking(context):
    """Chặn tải hình ảnh, font, media và tracking scripts để tăng tốc tải trang Google Maps."""
    def block_resources(route):
        try:
            resource_type = route.request.resource_type
            url = route.request.url.lower()
            if resource_type in ["image", "font", "media"]:
                route.abort()
            elif any(track in url for track in ["google-analytics", "doubleclick", "googleadservices", "facebook.net"]):
                route.abort()
            else:
                route.continue_()
        except Exception:
            pass
    context.route("**/*", block_resources)


def get_links_file_path(output_file):
    """Lấy đường dẫn file lưu links dựa trên tên file output."""
    os.makedirs(LINKS_FOLDER, exist_ok=True)
    match = re.search(r'(\d+)', os.path.basename(output_file))
    worker_id = match.group(1) if match else "1"
    return os.path.join(LINKS_FOLDER, f"links_restaurant_worker{worker_id}.json")


def save_links_atomic(place_urls, links_file):
    write_json(links_file, place_urls)


def load_saved_links(links_file, session_keys=None):
    """Tải toàn bộ links đã lưu trước đó để tiếp tục. Nạp session_keys để chống trùng lặp."""
    if not os.path.exists(links_file):
        return []
    saved_urls = json.loads(Path(links_file).read_bytes())
    if not isinstance(saved_urls, list) or not all(isinstance(u, str) and u for u in saved_urls):
        raise ValueError(f"Invalid link list: {links_file}")
    if session_keys is not None:
        session_keys.update(extract_unique_key(url) for url in saved_urls)
    return saved_urls


def get_flag_file_path(output_file):
    """Lấy đường dẫn file cờ dựa trên tên file output (ví dụ: Flag_Worker/flag_restaurant_worker1.json)."""
    os.makedirs(FLAGS_FOLDER, exist_ok=True)
    match = re.search(r'(\d+)', os.path.basename(output_file))
    worker_id = match.group(1) if match else "1"
    return os.path.join(FLAGS_FOLDER, f"flag_restaurant_worker{worker_id}.json")


def load_worker_flag(flag_file, default_worker_id="1"):
    """Đọc cờ của worker nếu tồn tại, nếu không khởi tạo cấu trúc mặc định."""
    if os.path.exists(flag_file):
        flag = json.loads(Path(flag_file).read_bytes())
        if (not isinstance(flag, dict) or str(flag.get("worker_id")) != str(default_worker_id)
                or not isinstance(flag.get("step_1"), dict) or not isinstance(flag.get("step_2"), dict)
                or not isinstance(flag.get("processed_keys"), list)):
            raise ValueError(f"Invalid worker checkpoint: {flag_file}")
        return flag
    return {
        "worker_id": default_worker_id,
        "current_step": "step_1_collect_links",
        "step_1": {
            "last_query_index": -1,
            "last_query_text": "",
            "total_queries": 0,
            "total_links_collected": 0,
            "completed": False
        },
        "step_2": {
            "last_link_index": -1,
            "last_link_url": "",
            "total_links": 0,
            "total_saved_records": 0,
            "completed": False
        },
        "processed_keys": [],
        "updated_at": ""
    }


def save_worker_flag(flag_data, flag_file):
    """Lưu cờ an toàn (atomic write: ghi tạm rồi rename) để tránh hỏng file nếu ngắt đột ngột."""
    os.makedirs(os.path.dirname(flag_file), exist_ok=True)
    flag_data["updated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    write_json(flag_file, flag_data)


def scrape_google_maps_multi(queries, max_results=5000, output_file=str(paths.MASTER), extra_dedupe_files=None):
    paths.check_layout()
    output_file = str(Path(paths.output_path(output_file)).resolve())
    extra = [str(Path(paths.output_path(f)).resolve()) for f in extra_dedupe_files or () if f]
    flag = Path(get_flag_file_path(output_file))
    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    with lock(str(flag)+".lock"), lock(output_file+".lock"):
        config = {"version": 1, "queries": digest(encoded(queries)), "output": output_file,
                  "dedupe": extra, "max_results": max_results, "business": "restaurant-v1",
                  "profile": str(AUTH_PROFILE_PATH or ""), "no_auth": "--no-auth" in sys.argv,
                  "show": "--show-browser" in sys.argv}
        links = Path(get_links_file_path(output_file))
        bind(str(flag)+".session", config, flag.exists() or links.exists() or Path(output_file+".merged").exists())
        if not flag.exists() and links.exists():
            raise ValueError("Missing checkpoint for stored links")
        handler = signal.getsignal(signal.SIGINT)
        try:
            return _scrape(queries, max_results, output_file, extra)
        finally:
            signal.signal(signal.SIGINT, handler)


def _scrape(queries, max_results, output_file, extra_dedupe_files):
    results = []
    place_urls = []

    existing_records = records(Path(output_file).read_bytes()) if Path(output_file).exists() else []
    existing_keys = {extract_unique_key(r["url"]) for r in existing_records}
    for source in extra_dedupe_files:
        if Path(source).exists():
            existing_keys.update(extract_unique_key(r["url"]) for r in records(Path(source).read_bytes()))

    # ==================== THIẾT LẬP THƯ MỤC, KHÔI PHỤC LINKS & CỜ ====================
    output_dir = os.path.dirname(output_file)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
        print(f"[*] Đã tạo/xác nhận thư mục output: {output_dir}/")

    # Xác định worker_id và file cờ Flag_Worker
    match = re.search(r'(\d+)', os.path.basename(output_file))
    worker_id = match.group(1) if match else "1"
    flag_file = get_flag_file_path(output_file)
    flag_data = load_worker_flag(flag_file, default_worker_id=worker_id)
    step_1_info = flag_data.setdefault("step_1", {})
    step_2_info = flag_data.setdefault("step_2", {})
    processed_keys_set = set(flag_data.get("processed_keys", []))

    # Nạp các key đã có từ file kết quả vào processed_keys_set
    for r in existing_records:
        if "url" in r:
            k = extract_unique_key(r["url"])
            if k:
                processed_keys_set.add(k)

    links_file = get_links_file_path(output_file)
    saved_links = load_saved_links(links_file)
    last_query = step_1_info.get("last_query_index", -1)
    last_link = step_2_info.get("last_link_index", -1)
    if not (-1 <= last_query < len(queries) and -1 <= last_link < len(saved_links)):
        raise ValueError("Invalid checkpoint cursor")
    if last_query >= 0 and step_1_info.get("last_query_text", queries[last_query]) != queries[last_query]:
        raise ValueError("Query cursor does not match assigned query")
    if last_link >= 0 and step_2_info.get("last_link_url", saved_links[last_link]) != saved_links[last_link]:
        raise ValueError("Detail cursor does not match saved links")
    if step_1_info.get("total_links_collected", 0) > len(saved_links) or step_2_info.get("last_link_index", -1) >= len(saved_links):
        raise ValueError("Checkpoint exceeds durable link list")
    expected = step_2_info.get("total_saved_records", 0)
    if expected > len(existing_records):
        archive = Path(output_file + ".merged")
        if existing_records or not archive.exists():
            raise ValueError("Checkpoint exceeds durable output")
        archived = records(archive.read_bytes())
        if len(archived) < expected or any(extract_unique_key(r["url"]) not in existing_keys for r in archived):
            raise ValueError("Archived output does not reconcile with master")
        # Keep the worker's durable rows on resume, including after merge.
        existing_records = archived
    if not Path(flag_file).exists():
        save_worker_flag(flag_data, flag_file)
    Path(output_file + ".done").unlink(missing_ok=True)
    if saved_links:
        place_urls.extend(saved_links)
        print(f"[*] Đã khôi phục {len(saved_links)} links từ phiên trước trong '{links_file}'.")

    last_links_saved_count = len(place_urls)

    # Kiểm tra trạng thái Bước 1 từ cờ
    step_1_completed = step_1_info.get("completed", False)
    start_q_index = step_1_info.get("last_query_index", -1) + 1
    if start_q_index < 0:
        start_q_index = 0

    if start_q_index >= len(queries):
        step_1_completed = True
        step_1_info["completed"] = True
        flag_data["current_step"] = "step_2_crawl_details"
        flag_data["processed_keys"] = list(processed_keys_set)
        save_worker_flag(flag_data, flag_file)

    print(f"\n{'='*60}")
    print(f"  BẮT ĐẦU QUY TRÌNH SCRAPER (Worker {worker_id})")
    print(f"  Tổng số queries Bước 1: {len(queries)}")
    print(f"  Tổng links hiện có: {len(place_urls)} | Đã lưu: {len(existing_records)} nhà hàng")
    print(f"  Tự động lưu cờ và checkpoint mỗi {FLAG_SAVE_EVERY_LINKS} links ở Bước 2")
    print(f"  Chế độ tối ưu: chặn tải ảnh/font/media")
    print(f"{'='*60}")

    if step_1_completed:
        print(f"  [Flag_Worker] Cờ Worker {worker_id}: Bước 1 đã hoàn tất ({len(place_urls)} links) → Bỏ qua thu thập, crawl chi tiết ngay!")
    else:
        if start_q_index > 0:
            last_q_name = step_1_info.get('last_query_text', '')
            print(f"  [Flag_Worker] Cờ Worker {worker_id}: Phục hồi Bước 1 từ query #{start_q_index + 1}/{len(queries)}: '{queries[start_q_index]}'")
            print(f"  (Đã hoàn thành {start_q_index} query trước đó, query gần nhất: '{last_q_name}')")

    # Đăng ký handler Ctrl+C để lưu dữ liệu an toàn trước khi thoát
    global _interrupted, _interrupt_count
    _interrupted = False
    _interrupt_count = 0
    signal.signal(signal.SIGINT, _ctrl_c_handler)

    show_browser = "--show-browser" in sys.argv
    no_auth = "--no-auth" in sys.argv
    headless_mode = not show_browser

    # Xác định profile đăng nhập Google (ưu tiên AUTH_PROFILE_PATH truyền từ run.py, sau đó đến master profile nếu đã kích hoạt)
    active_auth_profile = None
    if not no_auth and not USE_MY_CHROME_PROFILE:
        if AUTH_PROFILE_PATH and os.path.exists(AUTH_PROFILE_PATH):
            active_auth_profile = AUTH_PROFILE_PATH
        elif os.path.exists(os.path.join(MASTER_AUTH_PROFILE_PATH, ".activated")):
            active_auth_profile = MASTER_AUTH_PROFILE_PATH

    using_persistent_context = USE_MY_CHROME_PROFILE or (active_auth_profile is not None)

    with sync_playwright() as p:
        if USE_MY_CHROME_PROFILE:
            print(f"[*] Đang mở Google Chrome thật tại: {CHROME_PROFILE_PATH} (Headless={headless_mode})...")
            context = p.chromium.launch_persistent_context(
                CHROME_PROFILE_PATH,
                channel="chrome",
                headless=headless_mode,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
                ignore_default_args=["--enable-automation"],
            )
            page = context.pages[0] if context.pages else context.new_page()
        elif active_auth_profile:
            print(f"[*] Đang dùng Chromium Profile đã đăng nhập Google: {active_auth_profile} (Headless={headless_mode})...")
            context = p.chromium.launch_persistent_context(
                user_data_dir=active_auth_profile,
                headless=headless_mode,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
                ignore_default_args=["--enable-automation"],
            )
            page = context.pages[0] if context.pages else context.new_page()
        else:
            print(f"[*] Đang sử dụng trình duyệt trắng chạy ngầm (Headless={headless_mode})...")
            browser = p.chromium.launch(headless=headless_mode)
            context = browser.new_context()
            page = context.new_page()

        # Tối ưu: chỉ chặn tải hình ảnh, font, media khi chạy ngầm (headless).
        # Khi bật --show-browser, giữ nguyên tài nguyên để hiển thị đầy đủ hình ảnh, avatar và giao diện kiểm tra.
        if not show_browser:
            setup_maps_resource_blocking(context)
            print(f"[*] Đã bật chế độ tối ưu tốc độ (chặn ảnh/font/media)")
        else:
            print(f"[*] Chế độ --show-browser: hiển thị đầy đủ hình ảnh, font và giao diện để kiểm tra.")

        # ==================== BƯỚC 1: THU THẬP LINKS THEO QUERY ====================
        if not step_1_completed:
            observed_urls = set(place_urls)
            for q_index in range(start_q_index, len(queries)):
                if _interrupted:
                    break
                query = queries[q_index]

                target_new_results_count = max_results - len(results)
                if target_new_results_count <= 0 or len(place_urls) >= target_new_results_count:
                    step_1_info["completed"] = True
                    flag_data["current_step"] = "step_2_crawl_details"
                    flag_data["processed_keys"] = list(processed_keys_set)
                    save_worker_flag(flag_data, flag_file)
                    break

                print(f"\n  [{q_index + 1}/{len(queries)}] Đang quét: {query}")
                search_url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}"
                goto_success = False
                for retry in range(3):
                    if _interrupted:
                        break
                    try:
                        page.goto(search_url, wait_until="domcontentloaded", timeout=20000)
                        goto_success = True
                        break
                    except Exception as goto_q_err:
                        if retry < 2:
                            print(f"  [!] ⚠️ Timeout/lỗi tải query '{query}' (20s), đang thử lại ({retry + 2}/3)...")
                            time.sleep(2)
                        else:
                            print(f"  [!] ⚠️ Timeout tải trang tìm kiếm query '{query}' sau 3 lần thử (20s): {goto_q_err}")
                if not goto_success:
                    raise TimeoutError(f"Query chưa tải thành công: {query}")
                time.sleep(2)

                try:
                    page.wait_for_selector('div[role="feed"]', timeout=8000)
                except Exception:
                    pass

                no_change_count = 0
                last_count = len(place_urls)

                while len(place_urls) < target_new_results_count:
                    if _interrupted:
                        break
                    links = page.locator('a[href*="/maps/"], a[href*="cid="], a[href*="ftid="], a[href*="place_id="]').all()
                    for link in links:
                        try:
                            href = link.get_attribute('href')
                            parsed = maps_page(urljoin(page.url, href)) if href else None
                            if parsed is None or not (parsed.path.startswith("/maps/place/") or
                                    any(k in ("cid", "ftid", "place_id", "query_place_id")
                                        for k, _ in parse_qsl(parsed.query))):
                                continue
                            if href not in observed_urls:
                                place_urls.append(href)
                                observed_urls.add(href)
                        except Exception:
                            continue

                    current_count = len(place_urls)
                    print(f"  Số liên kết mới: {current_count}/{target_new_results_count}")

                    # Lưu links định kỳ mỗi LINKS_SAVE_EVERY links mới để phòng crash
                    if current_count - last_links_saved_count >= LINKS_SAVE_EVERY:
                        save_links_atomic(place_urls, links_file)
                        last_links_saved_count = current_count
                        print(f"  [Lưu] Đã lưu {current_count} links vào '{links_file}'")

                    if current_count >= target_new_results_count:
                        place_urls = place_urls[:target_new_results_count]
                        break

                    if current_count == last_count:
                        no_change_count += 1
                        if no_change_count >= 4:
                            print("Khu vực này có vẻ đã hết kết quả.")
                            break
                    else:
                        no_change_count = 0
                        last_count = current_count

                    feed_locator = page.locator('div[role="feed"]').first
                    if feed_locator.count() > 0:
                        try:
                            page.evaluate('(el) => el.scrollTop = el.scrollHeight', feed_locator.element_handle())
                        except Exception:
                            page.keyboard.press('End')
                    else:
                        page.keyboard.press('End')

                    page.evaluate("window.scrollBy(0, 3000)")
                    time.sleep(1.2)

                if len(place_urls) != last_links_saved_count:
                    save_links_atomic(place_urls, links_file)
                    last_links_saved_count = len(place_urls)
                if _interrupted:
                    break
                # Cập nhật cờ sau khi hoàn thành query này
                step_1_info["last_query_index"] = q_index
                step_1_info["last_query_text"] = query
                step_1_info["total_queries"] = len(queries)
                step_1_info["total_links_collected"] = len(place_urls)
                save_worker_flag(flag_data, flag_file)

            # Lưu links lần cuối trước khi crawl chi tiết
            if place_urls:
                save_links_atomic(place_urls, links_file)
                print(f"  [Lưu] Đã lưu toàn bộ {len(place_urls)} links vào '{links_file}'")

            if not _interrupted and (start_q_index >= len(queries) - 1 or len(place_urls) >= target_new_results_count or q_index >= len(queries) - 1):
                step_1_info["completed"] = True
                flag_data["current_step"] = "step_2_crawl_details"
                flag_data["processed_keys"] = list(processed_keys_set)
                save_worker_flag(flag_data, flag_file)
                print(f"\n  [Flag_Worker] ✅ Worker {worker_id}: Đã hoàn tất Bước 1 ({len(place_urls)} links). Chuyển sang Bước 2!")

        # ==================== BƯỚC 2: CRAWL CHI TIẾT TỪNG ĐỊA ĐIỂM ====================
        flag_data["current_step"] = "step_2_crawl_details"
        flag_data["processed_keys"] = list(processed_keys_set)
        save_worker_flag(flag_data, flag_file)

        start_link_index = max(0, step_2_info.get("last_link_index", -1) + 1)

        print(f"\n{'='*60}")
        print(f"  BƯỚC 2 - CRAWL CHI TIẾT TỪNG ĐỊA ĐIỂM (Worker {worker_id})")
        print(f"  Tổng links: {len(place_urls)} | Bắt đầu từ link: #{start_link_index + 1}")
        print(f"  Đã ghi nhận: {len(processed_keys_set)} keys đã xử lý | Đã lưu: {len(existing_records)} nhà hàng")
        print(f"  Tự động lưu cờ và checkpoint mỗi {FLAG_SAVE_EVERY_LINKS} links")
        print(f"  Chế độ tối ưu: chỉ tải DOM, bỏ qua ảnh/font/media")
        print(f"{'='*60}")

        if start_link_index > 0:
            print(f"  [Flag_Worker] 🚩 Cờ Worker {worker_id}: Phục hồi Bước 2 từ link #{start_link_index + 1}/{len(place_urls)} (Bỏ qua {start_link_index} links trước đó)")

        links_processed_since_flag = 0

        for i in range(start_link_index, len(place_urls)):
            if _interrupted:
                print(f"\n  [!] Dừng crawl do Ctrl+C. Đã thu thập {len(results)} kết quả.")
                break

            url = place_urls[i]
            key = extract_unique_key(url)
            if key and (key in existing_keys or key in processed_keys_set):
                step_2_info["last_link_index"] = i
                step_2_info["last_link_url"] = url
                continue

            try:
                print(f"  [{i+1}/{len(place_urls)}] Đang crawl: {url[:80]}...")
                goto_success = False
                for retry in range(3):
                    if _interrupted:
                        break
                    try:
                        page.goto(urljoin("https://www.google.com/maps/", url), wait_until="domcontentloaded", timeout=20000)
                        goto_success = True
                        break
                    except Exception as goto_err:
                        if retry < 2:
                            print(f"  [{i+1}/{len(place_urls)}] ⚠️ Timeout tải trang (20s), đang thử lại ({retry + 2}/3)...")
                            time.sleep(1.5)
                        else:
                            print(f"  [{i+1}/{len(place_urls)}] ⚠️ Lỗi/Timeout tải trang sau 3 lần thử (20s), bỏ qua...")

                if not goto_success:
                    raise TimeoutError(f"Chưa tải được chi tiết: {url}")

                try:
                    page.wait_for_selector('h1, .DUwDvf', timeout=4000)
                except Exception:
                    pass
                time.sleep(0.3)

                # Dùng tiêu đề hiển thị ở trang chi tiết làm căn cứ phân loại.
                title = ""
                for sel in ['h1.DUwDvf', 'h1', 'div.DUwDvf', '.DUwDvf']:
                    try:
                        if page.locator(sel).count() > 0:
                            t = clean_text(page.locator(sel).first.inner_text())
                            if t and t.upper() != "N/A":
                                title = t
                                break
                    except Exception:
                        pass

                if not title:
                    raise ValueError("Missing detail heading")

                address_elements = page.locator('button[data-item-id^="address"], address, [itemprop=streetAddress]').all()
                address = detail_text(clean_text(address_elements[0].inner_text())) if address_elements else ""

                phone_elements = page.locator('button[data-item-id^="phone"], a[href^="tel:"], [itemprop=telephone]').all()
                displayed = []
                for element in phone_elements:
                    value = element.inner_text()
                    if not re.search(r"\d", value):
                        value = (element.get_attribute("href") or "").removeprefix("tel:")
                    displayed.append(value)
                phone = " - ".join(phones(displayed))

                website_elements = page.locator(
                    'a[data-item-id="authority"], a[aria-label*="Website"], a[aria-label*="Trang web"], '
                    'a[aria-label*="website"], a[aria-label*="trang web"]'
                ).all()
                website = website_elements[0].get_attribute('href') if website_elements else ""

                # Category/loại hình
                category = extract_category(page)

                # Lọc: chỉ lấy các địa điểm nhà hàng hợp lệ
                decision, reason = classify_detail(title, category)
                if decision == 'REVIEW_REQUIRED':
                    step_2_info.setdefault('review_required', {})[url] = dict(title=title, category=category, reason=reason)
                    step_2_info['last_link_index'] = i
                    step_2_info['last_link_url'] = url
                    continue
                if decision == 'REJECTED':
                    print(f"  [{i+1}/{len(place_urls)}] Bỏ qua (không phải nhà hàng hợp lệ): {title} ({category})")
                    if key:
                        processed_keys_set.add(key)
                    links_processed_since_flag += 1
                    step_2_info["last_link_index"] = i
                    step_2_info["last_link_url"] = url
                    if links_processed_since_flag >= FLAG_SAVE_EVERY_LINKS:
                        flag_data["processed_keys"] = list(processed_keys_set)
                        step_2_info["total_links"] = len(place_urls)
                        step_2_info["total_saved_records"] = len(existing_records) + len(results)
                        atomic_save(existing_records + results, output_file)
                        save_worker_flag(flag_data, flag_file)
                        links_processed_since_flag = 0
                        print(f"\n  [Flag_Worker] 🚩 Đã lưu cờ Worker {worker_id}: Vị trí link {i+1}/{len(place_urls)} | Đã lưu {len(existing_records) + len(results)} địa điểm hợp lệ\n")
                    continue

                place_id = extract_place_id(url)
                # Only rewrite an unambiguous Place ID. Other URLs keep their identity parameters.
                if place_id and key == place_id:
                    query_title = title.replace('%', '%25').replace('&', '%26').replace('#', '%23').replace(' ', '%20')
                    item_url = f"https://www.google.com/maps/search/?api=1&query={query_title}&query_place_id={place_id}"
                else:
                    item_url = url

                final_key = extract_unique_key(item_url)
                if final_key and (final_key in existing_keys or final_key in processed_keys_set):
                    print(f"  [{i+1}/{len(place_urls)}] Bỏ qua (trùng URL): {item_url[:80]}...")
                    if key:
                        processed_keys_set.add(key)
                    if final_key:
                        processed_keys_set.add(final_key)
                    links_processed_since_flag += 1
                    step_2_info["last_link_index"] = i
                    step_2_info["last_link_url"] = url
                    if links_processed_since_flag >= FLAG_SAVE_EVERY_LINKS:
                        flag_data["processed_keys"] = list(processed_keys_set)
                        step_2_info["total_links"] = len(place_urls)
                        step_2_info["total_saved_records"] = len(existing_records) + len(results)
                        atomic_save(existing_records + results, output_file)
                        save_worker_flag(flag_data, flag_file)
                        links_processed_since_flag = 0
                        print(f"\n  [Flag_Worker] 🚩 Đã lưu cờ Worker {worker_id}: Vị trí link {i+1}/{len(place_urls)} | Đã lưu {len(existing_records) + len(results)} địa điểm hợp lệ\n")
                    continue

                item = {
                    "stt": len(existing_records) + len(results) + 1,
                    "title": title,
                    "cuisineType": category,   # loại hình, lấy trực tiếp từ Google Maps
                    "email": "",
                    "phone": phone,
                    "address": address,
                    "url": item_url,
                    "totalScore": "",
                    "website": website,
                    "facebook": "",
                    "instagram": "",
                    "source": "",
                }

                results.append(item)
                if key:
                    processed_keys_set.add(key)
                if final_key:
                    existing_keys.add(final_key)
                    processed_keys_set.add(final_key)

                cat_str = f" [{category}]" if category else " [N/A]"
                phone_str = f" - {phone}" if phone else ""
                print(f"  [{i+1}/{len(place_urls)}] #{len(results)}: {title}{cat_str}{phone_str}")

                links_processed_since_flag += 1
                step_2_info["last_link_index"] = i
                step_2_info["last_link_url"] = url

                # Lưu cờ và checkpoint mỗi FLAG_SAVE_EVERY_LINKS
                if links_processed_since_flag >= FLAG_SAVE_EVERY_LINKS:
                    atomic_save(existing_records + results, output_file)
                    flag_data["processed_keys"] = list(processed_keys_set)
                    step_2_info["total_links"] = len(place_urls)
                    step_2_info["total_saved_records"] = len(existing_records) + len(results)
                    save_worker_flag(flag_data, flag_file)
                    links_processed_since_flag = 0
                    print(f"\n  [Flag_Worker] 🚩 Đã lưu cờ Worker {worker_id}: Vị trí link {i+1}/{len(place_urls)} | Đã lưu {len(existing_records) + len(results)} địa điểm hợp lệ\n")

            except Exception as exc:
                raise RuntimeError(f"Chi tiết #{i+1} chưa hoàn thành") from exc

        if using_persistent_context:
            context.close()
        else:
            browser.close()

    all_results = existing_records + results

    for idx, item in enumerate(all_results):
        item["stt"] = idx + 1
        if "title" in item:
            item["title"] = clean_text(item["title"])
        if "address" in item:
            item["address"] = clean_text(item["address"])
        if "phone" in item and item["phone"]:
            if ' - ' in item["phone"]:
                parts = item["phone"].split(' - ')
                cleaned_parts = [re.sub(r'[^0-9+]', '', p) for p in parts if p.strip()]
                item["phone"] = ' - '.join(cleaned_parts)
            else:
                item["phone"] = re.sub(r'[^0-9+]', '', item["phone"])

    # Luôn lưu links nếu bị ngắt giữa chừng (Ctrl+C)
    if _interrupted and place_urls:
        save_links_atomic(place_urls, links_file)
        print(f"  [Lưu] Đã lưu {len(place_urls)} links vào '{links_file}'")

    atomic_save(all_results, output_file)

    # Lưu cờ trạng thái kết thúc phiên
    flag_data["processed_keys"] = list(processed_keys_set)
    step_2_info["total_links"] = len(place_urls)
    step_2_info["total_saved_records"] = len(all_results)
    if step_2_info.get("review_required"):
        step_2_info["completed"] = False
        flag_data["current_step"] = "review_required"
        save_worker_flag(flag_data, flag_file)
        raise RuntimeError("REVIEW_REQUIRED: xem URL và bằng chứng trong checkpoint Worker")
    if not _interrupted:
        step_2_info["completed"] = True
        flag_data["current_step"] = "completed"
    save_worker_flag(flag_data, flag_file)

    if _interrupted:
        print(f"\n{'='*60}")
        print(f"  [!] ĐÃ LƯU DỮ LIỆU & CỜ SAU KHI NGẮT (Ctrl+C)")
        print(f"  Cờ lưu tại: '{flag_file}'")
        print(f"  Kết quả đã crawl: {len(results)} địa điểm")
        print(f"  Tổng trong '{output_file}': {len(all_results)} địa điểm")
        print(f"  Links còn lại: {len(place_urls)} (lưu tại '{links_file}')")
        print(f"  ➜ Chạy lại để tiếp tục từ vị trí cờ đã lưu!")
        print(f"{'='*60}")
    else:
        print(f"\n{'='*60}")
        print(f"  HOÀN THÀNH CRAWL!")
        print(f"  Kết quả mới: {len(results)} địa điểm")
        print(f"  Tổng trong '{output_file}': {len(all_results)} địa điểm")
        print(f"  [Flag_Worker] Cờ hoàn thành đã được ghi vào '{flag_file}'")
        print(f"  [Lưu ý] File links tạm ở {links_file} vẫn được giữ lại theo yêu cầu.")
        print(f"{'='*60}")

    # Đánh dấu hoàn thành (chỉ khi không bị ngắt)
    if not _interrupted:
        write_json(output_file + ".done", {"new_results": len(results), "total": len(all_results)})

    return all_results


def main():
    global AUTH_PROFILE_PATH
    pos_args = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    for arg in sys.argv[1:]:
        if arg.startswith("--profile-dir="):
            AUTH_PROFILE_PATH = paths.ROOT / arg.split("=", 1)[1].strip('"').strip("'")

    if pos_args:
        output_filename = pos_args[0]
        queries_file = paths.ROOT / pos_args[1] if len(pos_args) > 1 else None
        extra_dedupe_files = pos_args[2].split(",") if len(pos_args) > 2 else []
        max_results_arg = int(pos_args[3]) if len(pos_args) > 3 and pos_args[3].isdigit() else 5000
        if len(pos_args) > 4 and not AUTH_PROFILE_PATH:
            AUTH_PROFILE_PATH = paths.ROOT / pos_args[4]

        if queries_file and os.path.exists(queries_file):
            with open(queries_file, "r", encoding="utf-8") as f:
                search_queries = json.load(f)
            print(f"[*] Đã nạp {len(search_queries)} query từ '{queries_file}'.")
        else:
            print(f"[!] Không tìm thấy file query '{queries_file}', dùng toàn bộ query mặc định.")
            search_queries = build_full_query_list()
    else:
        output_filename = str(paths.MASTER)
        extra_dedupe_files = []
        max_results_arg = 5000
        search_queries = build_full_query_list()

    scrape_google_maps_multi(
        search_queries,
        max_results=max_results_arg,
        output_file=output_filename,
        extra_dedupe_files=extra_dedupe_files
    )
