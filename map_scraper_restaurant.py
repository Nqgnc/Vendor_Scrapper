import sys
import time
import json
import re
import os
import shutil
import signal
import datetime
from urllib.parse import unquote

# Cấu hình hiển thị đúng tiếng Việt UTF-8 trên Terminal Windows
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        pass

from playwright.sync_api import sync_playwright

# ==================== CẤU HÌNH TRÌNH DUYỆT ĐĂNG NHẬP ====================
USE_MY_CHROME_PROFILE = False  # Đổi thành True để dùng Chrome thật đã đăng nhập của bạn (Lưu ý: Phải đóng Chrome trước khi chạy)
if sys.platform == "darwin":
    CHROME_PROFILE_PATH = os.path.expanduser("~/Library/Application Support/Google/Chrome")
elif sys.platform.startswith("win"):
    USER_PROFILE = os.environ.get('USERPROFILE', os.path.expanduser('~'))
    CHROME_PROFILE_PATH = os.path.join(USER_PROFILE, r"AppData\Local\Google\Chrome\User Data")
else:
    CHROME_PROFILE_PATH = os.path.expanduser("~/.config/google-chrome")

# Profile Chromium riêng đã kích hoạt qua login_account.py
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MASTER_AUTH_PROFILE_PATH = os.path.join(BASE_DIR, "chrome_profile_master")
AUTH_PROFILE_PATH = None  # Sẽ tự động nhận diện từ --profile-dir, sys.argv hoặc chrome_profile_master/.activated

CHECKPOINT_EVERY = 15  # Lưu checkpoint sau mỗi N địa điểm đã quét chi tiết, tránh mất dữ liệu nếu crash giữa chừng

LINKS_FOLDER = "links_workers"
CRAWL_FOLDER = "crawl_data"
LINKS_SAVE_EVERY = 15  # Lưu links ra file mỗi N links mới tìm được, phòng crash mất dữ liệu
FLAGS_FOLDER = "Flag_Worker"
FLAG_SAVE_EVERY_LINKS = 15  # Lưu cờ và checkpoint mỗi N links đã xử lý ở Bước 2
STOP_SIGNAL_FILE = os.path.join(CRAWL_FOLDER, ".stop_signal")  # File tín hiệu dừng mềm từ run.py

# ==================== CẤU HÌNH GIỚI HẠN & DỌN CACHE TRÌNH DUYỆT (PHƯƠNG THỨC 1 + 3) ====================
DISK_CACHE_LIMIT_BYTES = 10 * 1024 * 1024   # Giới hạn trần ổ đĩa Cache của Chromium tối đa 10 MB
MEDIA_CACHE_LIMIT_BYTES = 1 * 1024 * 1024   # Giới hạn trần Media Cache tối đa 1 MB
BROWSER_RESTART_EVERY_QUERIES = 300         # Đóng trình duyệt -> Dọn rác -> Mở lại sau mỗi N queries (Bước 1)
BROWSER_RESTART_EVERY_LINKS = 300           # Đóng trình duyệt -> Dọn rác -> Mở lại sau mỗi N links (Bước 2)
CACHE_DIRS_TO_CLEAN = [
    "Cache",
    "Code Cache",
    "GPUCache",
    "DawnWebGPUCache",
    "DawnGraphiteCache",
]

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


def is_stop_requested():
    """Kiểm tra tín hiệu dừng (nhấn Ctrl+C trực tiếp hoặc nhận file tín hiệu dừng mềm từ run.py)."""
    return _interrupted or os.path.exists(STOP_SIGNAL_FILE)


def extract_place_id(url):
    """Trích xuất place_id từ URL"""
    match = re.search(r'place_id=([^&]+)', url)
    return match.group(1) if match else None


def extract_unique_key(url):
    """
    Trích xuất khóa định danh duy nhất của địa điểm từ Google Maps URL để so sánh trùng lặp.
    Hỗ trợ cả Link chia sẻ (query_place_id=ChIJ...) và Link trực tiếp chứa mã FID/CID (!1s0x...:0x...).
    """
    if not url:
        return ""
    match_place_id = re.search(r'query_place_id=([^&]+)', url)
    if match_place_id:
        return match_place_id.group(1)
    match_place_id_2 = re.search(r'place_id=([^&]+)', url)
    if match_place_id_2:
        return match_place_id_2.group(1)
    match_fid = re.search(r'!1s(0x[0-9a-fA-F]+:0x[0-9a-fA-F]+)', url)
    if match_fid:
        return match_fid.group(1)
    match_cid = re.search(r'!1s([0x0-9a-fA-F]+)', url)
    if match_cid:
        return match_cid.group(1)
    normalized = url.split('?')[0].split('&')[0]
    normalized = re.sub(r'/@[0-9.-]+,[0-9.-]+,[0-9a-zA-Z.]+', '', normalized)
    return normalized


def clean_text(text):
    """Loại bỏ các ký tự xuống dòng, khoảng trắng thừa, ký tự ẩn và các icon đặc biệt (\ue000-\uf8ff)"""
    if not text:
        return ""
    cleaned = re.sub(r'[\u200e\u200f\u200b\ufeff\n\r\t\ue000-\uf8ff]', '', text)
    return cleaned.strip()


def extract_title_from_url(url):
    """
    Trích xuất tên địa điểm trực tiếp từ đường dẫn Google Maps URL làm dự phòng khẩn cấp
    khi trang load chậm hoặc DOM bị lỗi/không lấy được h1.
    Ví dụ: /maps/place/Nha+Hang+Ngon/... -> Nha Hang Ngon
    """
    if not url:
        return ""
    match = re.search(r'/maps/place/([^/@?]+)', url)
    if match:
        raw_name = unquote(match.group(1)).replace('+', ' ')
        return clean_text(raw_name)
    return ""


# ==================== BỘ LỌC F&B TOÀN DIỆN & LOẠI TRỪ B2B ====================
# 1. Danh sách Category bị loại trừ triệt để (Phi du lịch, F&B, Y tế, Giáo dục, Công quyền...)
EXCLUDE_TRAVEL_CATEGORIES = [
    # A. Y tế, giáo dục & Thú cưng
    "hospital", "clinic", "medical clinic", "pharmacy", "drugstore", "veterinarian", "animal hospital",
    "community health center", "community health centre", "health center", "health centre",
    "educational institution", "education center", "kindergarten", "preschool", "nursery school",
    "day care", "child care", "school", "primary school", "high school", "university", "college",
    "vocational school", "public school", "public library",
    "pet groomer", "pet sitter", "pet store", "pet supply store",
    # B. Cơ quan công quyền, tài chính, bất động sản, công nghiệp
    "village hall", "city hall", "police station", "police department", "government office",
    "public safety office", "courthouse", "city courthouse", "post office", "bank",
    "software company", "construction company", "property management company",
    "community center", "cultural house",
    # C. Mua sắm, bán lẻ, sửa chữa, làm đẹp
    "grocery store", "convenience store", "general store", "department store", "clothing store",
    "hardware store", "shopping mall", "cell phone store", "phone repair", "electronics store",
    "barber shop", "barber", "hair salon", "hairdresser", "beauty salon",
    "car wash", "auto repair shop", "car repair", "gas station", "garage",
    # D. Ẩm thực (F&B) & Lưu trú thuần túy
    "restaurant", "cafe", "coffee shop", "bakery", "bar", "pub", "night club",
    "hotel", "homestay", "resort hotel", "motel", "hostel", "guest house",
    # E. Tôn giáo, cư trú, rác giao diện Google Maps
    "religious institution", "catholic church", "church", "buddhist temple", "temple", "pagoda",
    "housing complex", "condominium complex", "apartment building",
    "add hours", "add a photo",
]

# 2. Danh sách từ khóa cấm trong Tên và Category (Phi du lịch, công quyền, y tế, giáo dục, F&B, sửa xe...)
EXCLUDED_TRAVEL_KEYWORDS = [
    # Cơ quan công quyền, hành chính & Đoàn thể
    "công an", "cong an", "cảnh sát", "canh sat",
    "ủy ban", "uy ban", "ubnd", "hội đồng nhân dân", "hdnd",
    "chi cục", "chi cuc", "tòa án", "toa an", "viện kiểm sát",
    "trụ sở", "tru so", "ban chỉ huy", "nhà văn hóa", "nha van hoa",
    "tổ dân phố", "to dan pho", "hợp tác xã", "hop tac xa", "htx",
    "trạm điện", "nghĩa trang", "nghia trang",
    # Y tế & Giáo dục
    "bệnh viện", "benh vien", "phòng khám", "phong kham",
    "trạm y tế", "tram y te", "trung tâm y tế", "trung tam y te", "nhà thuốc", "nha thuoc", "hiệu thuốc", "hieu thuoc",
    "trường học", "truong hoc", "nhà trường", "nha truong", "mầm non", "mam non", "tiểu học", "tieu hoc",
    "thcs", "thpt", "đại học", "dai hoc", "cao đẳng", "cao dang", "học viện", "hoc vien",
    # Tài chính, xe cộ, làm đẹp, sửa chữa, vật tư xây dựng
    "ngân hàng", "ngan hang", "bưu điện", "buu dien", "cầm đồ", "cam do",
    "garage", "sửa xe", "sua xe", "rửa xe", "rua xe",
    "cắt tóc", "cat toc", "barber", "hair salon", "tiệm tóc", "tiem toc",
    "tiệm may", "tiem may", "giặt là", "giat la", "giặt ủi", "giat ui",
    "vật liệu xây dựng", "vat lieu xay dung", "nhôm kính", "nhom kinh", "cơ khí", "co khi",
    "điện máy", "dien may", "điện lạnh", "dien lanh", "nội thất", "noi that",
    "bất động sản", "bat dong san",
    # Quán ăn, game, karaoke thuần túy
    "quán cơm", "quan com", "quán phở", "quan pho", "quán bún", "quan bun", "trà sữa", "tra sua",
    "karaoke", "quán game", "quan game", "quán net", "quan net", "bida", "billiards",
    "thú y", "thu y", "pet shop",
]
EXCLUDED_FNB_KEYWORDS = EXCLUDED_TRAVEL_KEYWORDS  # Alias để tương thích với phần lọc URL ở Bước 1

# 3. Danh mục Category Du lịch / Lữ hành / Tour / Vé & Visa hợp lệ (Whitelist)
CATEGORY_TRAVEL_KEYWORDS = [
    # Nhóm lõi (Core)
    "travel agency", "tour operator", "tour agency", "sightseeing tour agency",
    "travel services", "tourism", "tourist information center",
    "travel agent", "tour guide", "tour guide service", "visitor center",
    "đại lý du lịch", "công ty du lịch", "nhà điều hành du lịch",
    "nhà điều hành tour", "nhà điều hành tour du lịch", "điều hành tour",
    "dịch vụ du lịch", "du lịch", "trung tâm thông tin du lịch", "công ty lữ hành", "lữ hành",
    "hãng lữ hành", "công ty tổ chức tour", "trung tâm thông tin du khách", "dịch vụ hướng dẫn viên du lịch",
    # Tour chuyên biệt
    "boat tour agency", "cruise agency", "bus tour agency", "walking tour agency",
    "bicycle tour agency", "motorcycle tour agency", "helicopter tour agency",
    "balloon ride tour agency", "sightseeing boat agency", "whale watching tour agency",
    "ecotourism agency", "canoe & kayak tour agency", "raft trip outfitter",
    "scuba tour agency", "sport tour agency",
    "đại lý tour thuyền", "đại lý du thuyền", "công ty tour xe buýt", "tour đi bộ",
    "tour xe đạp", "tour xe máy", "tour trực thăng", "tour khinh khí cầu",
    "dịch vụ tàu tham quan", "du lịch sinh thái",
    # Vé, đặt chỗ & thủ tục
    "airline ticket agency", "travel booking service", "train ticket agency",
    "visa consulting service", "visa and passport office", "passport office",
    "đại lý vé máy bay", "đại lý bán vé máy bay", "phòng vé máy bay",
    "dịch vụ đặt tour", "dịch vụ đặt vé du lịch", "dịch vụ tư vấn visa", "dịch vụ visa", "dịch vụ hộ chiếu",
]

# 4. Danh mục mở rộng có điều kiện (chỉ giữ khi tên địa điểm chứa từ khóa phù hợp)
CONDITIONAL_TRAVEL_CATEGORIES = {
    "adventure sports center": (
        "tour", "travel", "trekking", "du lịch", "du lich", "lữ hành", "lu hanh"
    ),
    "ticketing service": (
        "vé máy bay", "ve may bay", "flight", "airline", "travel", "tour",
        "du lịch", "du lich", "booking", "visa"
    ),
}

# 5. Từ khóa trong Tên địa điểm hợp lệ (Whitelist Title - dự phòng khi Google Maps thiếu Category)
TITLE_TRAVEL_KEYWORDS = [
    "công ty du lịch", "cong ty du lich", "lữ hành", "lu hanh",
    "travel agency", "tour operator", "travel", "tours",
    "điều hành tour", "dịch vụ đặt tour", "đặt tour",
    "đại lý vé máy bay", "phòng vé máy bay", "vé máy bay",
    "tư vấn visa", "dịch vụ visa", "du thuyền", "cruise",
]


def is_restaurant(title, category):
    """
    Bộ lọc Công ty Du lịch, Lữ hành, Tour, Vé & Visa:
    1. Loại bỏ tên rác / quá ngắn
    2. Loại bỏ Category rác & Từ khóa cấm phi du lịch
    3. Kiểm tra Category có điều kiện ('adventure sports center', 'ticketing service')
    4. Chấp nhận nếu Category thuộc Whitelist Du lịch hợp lệ
    5. Dự phòng: Chấp nhận nếu Tên chứa từ khóa Du lịch/Lữ hành/Vé/Visa khi Category trống
    """
    if not title:
        return False

    title_clean = title.strip()
    title_lower = re.sub(r"[\u2018\u2019\u201a\u201b\u00b4\`]", "'", title_clean.lower())
    title_lower = re.sub(r'[\u201c\u201d\u201e\u201f]', '"', title_lower)

    cat_raw = (category or "").strip()
    cat_lower = re.sub(r"[\u2018\u2019\u201a\u201b\u00b4\`]", "'", cat_raw.lower())
    cat_lower = re.sub(r'[\u201c\u201d\u201e\u201f]', '"', cat_lower)

    # 1. Loại bỏ các tiêu đề rác hoặc quá ngắn
    if len(title_clean) <= 2 or title_lower in ["n/a", "add website", "google maps", "xem thêm"]:
        return False

    # 2. Kiểm tra Category bị cấm & từ khóa cấm
    if cat_lower == "store":
        return False

    for ex_cat in EXCLUDE_TRAVEL_CATEGORIES:
        if ex_cat in cat_lower:
            return False

    for ex_kw in EXCLUDED_TRAVEL_KEYWORDS:
        if ex_kw in title_lower or ex_kw in cat_lower:
            return False

    # 3. Kiểm tra Category mở rộng có điều kiện
    for cond_cat, required_title_kws in CONDITIONAL_TRAVEL_CATEGORIES.items():
        if cond_cat in cat_lower:
            return any(kw in title_lower for kw in required_title_kws)

    # 4. Mức ưu tiên 1: Kiểm tra Category Whitelist
    if cat_lower and any(kw in cat_lower for kw in CATEGORY_TRAVEL_KEYWORDS):
        return True

    # 5. Mức ưu tiên 2 (dự phòng khi thiếu Category): Kiểm tra Title Whitelist
    if title_lower and any(kw in title_lower for kw in TITLE_TRAVEL_KEYWORDS):
        return True

    return False


is_travel_company = is_restaurant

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
        'div.LBgpqf button',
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
    """Ghi file dạng atomic (ghi tạm rồi rename) để tránh hỏng file nếu bị ngắt giữa chừng."""
    tmp_file = output_file + ".tmp"
    with open(tmp_file, 'w', encoding='utf-8') as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    os.replace(tmp_file, output_file)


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


def clean_profile_cache(profile_dir):
    """
    Xóa các thư mục Cache rác bên trong <profile_dir>/Default để chống phình ổ đĩa.
    Tuyệt đối giữ nguyên Cookies, Network, Local Storage để bảo toàn tài khoản Google đã đăng nhập.
    """
    if not profile_dir:
        return 0
    default_dir = os.path.join(profile_dir, "Default")
    if not os.path.isdir(default_dir):
        return 0

    freed_bytes = 0
    for folder_name in CACHE_DIRS_TO_CLEAN:
        target = os.path.join(default_dir, folder_name)
        if os.path.isdir(target):
            try:
                for dp, _, fns in os.walk(target):
                    for fn in fns:
                        try:
                            freed_bytes += os.path.getsize(os.path.join(dp, fn))
                        except OSError:
                            pass
                shutil.rmtree(target, ignore_errors=True)
            except Exception:
                pass

    if freed_bytes > 0:
        print(f"  [Cache] 🧹 Đã dọn {freed_bytes / (1024 * 1024):.1f} MB rác trình duyệt (giữ nguyên đăng nhập).")
    return freed_bytes


def launch_browser_context(p, headless_mode, show_browser, active_auth_profile, quiet=False):
    """Khởi tạo trình duyệt Playwright kèm cờ giới hạn trần Cache (Phương thức 1) và chặn tài nguyên thừa."""
    browser = None
    cache_args = [
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        f"--disk-cache-size={DISK_CACHE_LIMIT_BYTES}",
        f"--media-cache-size={MEDIA_CACHE_LIMIT_BYTES}",
    ]

    if USE_MY_CHROME_PROFILE:
        if not quiet:
            print(f"[*] Đang mở Google Chrome thật tại: {CHROME_PROFILE_PATH} (Headless={headless_mode})...")
        context = p.chromium.launch_persistent_context(
            CHROME_PROFILE_PATH,
            channel="chrome",
            headless=headless_mode,
            args=cache_args,
            ignore_default_args=["--enable-automation"],
        )
        page = context.pages[0] if context.pages else context.new_page()
    elif active_auth_profile:
        if not quiet:
            print(f"[*] Đang dùng Chromium Profile đã đăng nhập Google: {active_auth_profile} (Headless={headless_mode})...")
        context = p.chromium.launch_persistent_context(
            user_data_dir=active_auth_profile,
            headless=headless_mode,
            args=cache_args,
            ignore_default_args=["--enable-automation"],
        )
        page = context.pages[0] if context.pages else context.new_page()
    else:
        if not quiet:
            print(f"[*] Đang sử dụng trình duyệt trắng chạy ngầm (Headless={headless_mode})...")
        browser = p.chromium.launch(headless=headless_mode)
        context = browser.new_context()
        page = context.new_page()

    if not show_browser:
        setup_maps_resource_blocking(context)
        if not quiet:
            print(f"[*] Đã bật chế độ tối ưu tốc độ (chặn ảnh/font/media, trần Cache {DISK_CACHE_LIMIT_BYTES // (1024 * 1024)}MB)")
    elif not quiet:
        print(f"[*] Chế độ --show-browser: hiển thị đầy đủ hình ảnh, font và giao diện để kiểm tra.")

    return browser, context, page


def close_browser_context(context, browser, using_persistent_context):
    """Đóng trình duyệt an toàn và chờ Windows nhả khóa file trước khi dọn Cache."""
    try:
        if using_persistent_context:
            if context:
                context.close()
        else:
            if browser:
                browser.close()
    except Exception:
        pass
    time.sleep(0.5)


def set_ram_cleanup_marker(output_file, active, phase_label=""):
    """Tạo/xóa file cờ .ram_clean để terminal chính (run.py) nhận biết worker đang xả RAM."""
    if not output_file:
        return
    marker_path = output_file + ".ram_clean"
    try:
        if active:
            os.makedirs(os.path.dirname(marker_path) or ".", exist_ok=True)
            with open(marker_path, "w", encoding="utf-8") as f:
                f.write(phase_label or "Đang xả RAM")
        elif os.path.exists(marker_path):
            os.remove(marker_path)
    except Exception:
        pass


def restart_browser_for_ram_cleanup(
    p,
    context,
    browser,
    using_persistent_context,
    active_auth_profile,
    headless_mode,
    show_browser,
    output_file,
    phase_label,
):
    """Đóng trình duyệt, dọn cache và mở lại trình duyệt mới, đồng thời báo trạng thái về run.py."""
    set_ram_cleanup_marker(output_file, True, phase_label)
    try:
        close_browser_context(context, browser, using_persistent_context)
        if active_auth_profile:
            clean_profile_cache(active_auth_profile)
        return launch_browser_context(p, headless_mode, show_browser, active_auth_profile, quiet=True)
    finally:
        set_ram_cleanup_marker(output_file, False)


def get_links_file_path(output_file):
    """Lấy đường dẫn file lưu links dựa trên tên file output."""
    os.makedirs(LINKS_FOLDER, exist_ok=True)
    match = re.search(r'(\d+)', os.path.basename(output_file))
    worker_id = match.group(1) if match else "1"
    return os.path.join(LINKS_FOLDER, f"links_restaurant_worker{worker_id}.json")


def save_links_atomic(place_urls, links_file):
    """Lưu danh sách links đã thu thập vào file (atomic write)."""
    tmp = links_file + ".tmp"
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(place_urls, f, ensure_ascii=False, indent=2)
    os.replace(tmp, links_file)


def load_saved_links(links_file, session_keys):
    """Tải toàn bộ links đã lưu trước đó để tiếp tục. Nạp session_keys để chống trùng lặp."""
    if not os.path.exists(links_file):
        return []
    try:
        with open(links_file, 'r', encoding='utf-8') as f:
            saved_urls = json.load(f)
        for url in saved_urls:
            key = extract_unique_key(url)
            if key:
                session_keys.add(key)
        print(f"[*] 🔄 Tải lại {len(saved_urls)} links từ phiên trước trong '{links_file}'.")
        return saved_urls
    except Exception as e:
        print(f"[!] Lỗi đọc file links cũ '{links_file}': {e}")
        return []


def get_flag_file_path(output_file):
    """Lấy đường dẫn file cờ dựa trên tên file output (ví dụ: Flag_Worker/flag_restaurant_worker1.json)."""
    os.makedirs(FLAGS_FOLDER, exist_ok=True)
    match = re.search(r'(\d+)', os.path.basename(output_file))
    worker_id = match.group(1) if match else "1"
    return os.path.join(FLAGS_FOLDER, f"flag_restaurant_worker{worker_id}.json")


def load_worker_flag(flag_file, default_worker_id="1"):
    """Đọc cờ của worker nếu tồn tại, nếu không khởi tạo cấu trúc mặc định."""
    if os.path.exists(flag_file):
        try:
            with open(flag_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"[!] Lỗi đọc file cờ '{flag_file}': {e}. Sẽ dùng cấu trúc cờ mặc định.")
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
    tmp = flag_file + ".tmp"
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(flag_data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, flag_file)


def auto_merge_into_main(records_to_merge, main_file, worker_id="", lock_timeout=180):
    """Gộp an toàn dữ liệu của worker vào file tổng (vd data_restaurants.json) dùng cơ chế .lock."""
    if not main_file or not records_to_merge:
        return 0
    lock_file = main_file + ".lock"
    waited = 0
    while os.path.exists(lock_file):
        if waited >= lock_timeout:
            print(f"  [Auto-Merge] [!] Hết thời gian chờ khóa '{lock_file}', tạm hoãn gộp vòng này (dữ liệu vẫn an toàn ở file worker).")
            return 0
        time.sleep(2)
        waited += 2

    try:
        with open(lock_file, "w", encoding="utf-8") as lf:
            lf.write(str(os.getpid()))
    except Exception as e:
        print(f"  [Auto-Merge] [!] Không tạo được khóa '{lock_file}': {e}")
        return 0

    try:
        main_records = []
        if os.path.exists(main_file):
            try:
                with open(main_file, "r", encoding="utf-8") as f:
                    main_records = json.load(f)
            except Exception as e:
                print(f"  [Auto-Merge] [!] Lỗi đọc '{main_file}': {e}")

        existing_keys = set()
        for r in main_records:
            k = extract_unique_key(r.get("url", ""))
            if k:
                existing_keys.add(k)

        added = 0
        for item in records_to_merge:
            k = extract_unique_key(item.get("url", ""))
            if k and k in existing_keys:
                continue
            merged_item = dict(item)
            for field in ("cuisineType", "email", "facebook", "instagram", "source"):
                merged_item.setdefault(field, "")
            main_records.append(merged_item)
            if k:
                existing_keys.add(k)
            added += 1

        if added > 0 or not os.path.exists(main_file):
            for idx, it in enumerate(main_records):
                it["stt"] = idx + 1
            tmp = main_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(main_records, f, ensure_ascii=False, indent=2)
            os.replace(tmp, main_file)

        print(f"  [Auto-Merge] ✅ Worker {worker_id}: Đã gộp +{added} nhà hàng mới vào '{main_file}' (Tổng hiện có: {len(main_records)}).")
        return added
    except Exception as e:
        print(f"  [Auto-Merge] [!] Lỗi khi gộp vào '{main_file}': {e}")
        return 0
    finally:
        try:
            if os.path.exists(lock_file):
                os.remove(lock_file)
        except Exception:
            pass


def scrape_google_maps_multi(queries, max_results=500000, output_file="data_restaurants.json", extra_dedupe_files=None, step_mode=None, start_step=1, merge_target_file=None):
    results = []
    place_urls = []
    session_keys = set()  # khóa định danh của các link đã thu thập TRONG LẦN CHẠY NÀY, chống trùng giữa các khu vực khác nhau

    # QUAN TRỌNG: xóa cờ .done CŨ (nếu còn sót từ lần chạy trước) ngay khi bắt đầu
    stale_marker = output_file + ".done"
    if os.path.exists(stale_marker):
        try:
            os.remove(stale_marker)
            print(f"[*] Đã xóa cờ hoàn thành CŨ '{stale_marker}' từ lần chạy trước.")
        except Exception as e:
            print(f"[!] Không xóa được cờ .done cũ: {e}")

    # 1. Đọc danh sách cũ từ CHÍNH file output này (nếu đã từng chạy trước đó)
    existing_records = []
    existing_keys = set()
    if os.path.exists(output_file):
        try:
            with open(output_file, 'r', encoding='utf-8') as f:
                existing_records = json.load(f)
                for r in existing_records:
                    if "url" in r:
                        key = extract_unique_key(r["url"])
                        if key:
                            existing_keys.add(key)
            print(f"[*] Tìm thấy file dữ liệu cũ '{output_file}' với {len(existing_records)} kết quả.")
            print("[*] Sẽ tự động loại trừ trùng lặp dựa trên GOOGLE MAPS URL (O(1) Check).")
        except Exception as e:
            print(f"[!] Lỗi khi đọc file cũ: {e}. Sẽ tiến hành tạo mới.")

    # 1b. Đọc THÊM các file khác để lấy khóa định danh chống trùng lặp
    for extra_file in (extra_dedupe_files or []):
        if extra_file == output_file:
            continue
        if os.path.exists(extra_file):
            try:
                with open(extra_file, 'r', encoding='utf-8') as f:
                    extra_data = json.load(f)
                added_keys = 0
                for r in extra_data:
                    if "url" in r:
                        key = extract_unique_key(r["url"])
                        if key and key not in existing_keys:
                            existing_keys.add(key)
                            added_keys += 1
                print(f"[*] Đã đọc thêm '{extra_file}' ({len(extra_data)} bản ghi, +{added_keys} khóa mới) để chống trùng lặp.")
            except Exception as e:
                print(f"[!] Lỗi khi đọc file chống trùng phụ '{extra_file}': {e}")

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
    saved_links = load_saved_links(links_file, session_keys)
    if saved_links:
        place_urls.extend(saved_links)
        print(f"[*] Đã khôi phục {len(saved_links)} links từ phiên trước trong '{links_file}'.")

    last_links_saved_count = len(place_urls)

    # Kiểm tra trạng thái Bước 1 từ cờ
    step_1_completed = step_1_info.get("completed", False)
    start_q_index = step_1_info.get("last_query_index", -1) + 1
    if start_q_index < 0:
        start_q_index = 0

    if step_mode != 2 and start_q_index >= len(queries) and len(queries) > 0:
        step_1_completed = True
        step_1_info["completed"] = True
        if step_mode is None:
            flag_data["current_step"] = "step_2_crawl_details"
        flag_data["processed_keys"] = list(processed_keys_set)
        save_worker_flag(flag_data, flag_file)
    elif step_mode != 2 and len(queries) > 0 and start_q_index < len(queries):
        # Nếu vẫn còn query chưa chạy (hoặc vừa cập nhật bộ query mới dài hơn), tự động mở khóa Bước 1
        if step_1_completed:
            print(f"[*] Phát hiện vẫn còn {len(queries) - start_q_index} queries chưa chạy ở Bước 1 -> Tự động mở khóa Bước 1!")
        step_1_completed = False
        step_1_info["completed"] = False

    mode_desc = (
        "CÀO LINKS (BƯỚC 1)" if step_mode == 1 else
        "CÀO CHI TIẾT TỪ LINKS (BƯỚC 2)" if step_mode == 2 else
        f"CƠ CHẾ 3 - LUÂN PHIÊN BƯỚC 1 <-> BƯỚC 2 (Bắt đầu từ Bước {start_step})" if step_mode == 3 else
        "CHẠY ĐẦY ĐỦ (BƯỚC 1 -> 2)"
    )
    print(f"\n{'='*60}")
    print(f"  BẮT ĐẦU QUY TRÌNH SCRAPER (Worker {worker_id}) | Chế độ: {mode_desc}")
    if step_mode != 2:
        print(f"  Tổng số queries Bước 1: {len(queries)}")
    print(f"  Tổng links hiện có: {len(place_urls)} | Đã lưu: {len(existing_records)} nhà hàng")
    if step_mode != 1:
        print(f"  Tự động lưu cờ và checkpoint mỗi {FLAG_SAVE_EVERY_LINKS} links ở Bước 2")
    print(f"  Chế độ tối ưu: chặn tải ảnh/font/media")
    print(f"{'='*60}")

    if step_mode == 2:
        print(f"  [Step 2] Chế độ Cào Thông Tin Chi Tiết: Bỏ qua Bước 1, xử lý {len(place_urls)} links hiện có trong '{links_file}'.")
    elif step_1_completed:
        if step_mode == 1:
            print(f"  [Flag_Worker] ✅ Worker {worker_id}: Bước 1 đã hoàn tất toàn bộ {len(queries)} queries ({len(place_urls)} links) trước đó!")
        else:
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
    old_signal_handler = signal.signal(signal.SIGINT, _ctrl_c_handler)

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

    set_ram_cleanup_marker(output_file, False)
    cycle_phase = start_step if step_mode == 3 else None
    cycle_round = 0

    with sync_playwright() as pw:
        browser, context, page = launch_browser_context(pw, headless_mode, show_browser, active_auth_profile)
        queries_since_restart = 0

        while not is_stop_requested():
            cycle_round += 1
            if step_mode == 3 and cycle_phase == 1 and step_1_completed:
                print(f"\n  [Cơ chế 3] Worker {worker_id}: Bước 1 đã hoàn tất toàn bộ queries -> chuyển sang kiểm tra Bước 2.")
                cycle_phase = 2

            # ==================== BƯỚC 1: THU THẬP LINKS THEO QUERY ====================
            if step_mode != 2 and not step_1_completed and (step_mode != 3 or cycle_phase == 1):
                flag_data["current_step"] = "step_1_collect_links"
                save_worker_flag(flag_data, flag_file)
                batch_end_q = min(len(queries), start_q_index + BROWSER_RESTART_EVERY_QUERIES) if step_mode == 3 else len(queries)
                last_ran_q = start_q_index - 1
                target_new_results_count = max_results - len(results)
                for q_index in range(start_q_index, batch_end_q):
                    if is_stop_requested():
                        break
                    query = queries[q_index]

                    target_new_results_count = max_results - len(results)
                    if target_new_results_count <= 0 or len(place_urls) >= target_new_results_count:
                        step_1_completed = True
                        step_1_info["completed"] = True
                        flag_data["current_step"] = "step_2_crawl_details"
                        flag_data["processed_keys"] = list(processed_keys_set)
                        save_worker_flag(flag_data, flag_file)
                        break

                    print(f"\n  [{q_index + 1}/{len(queries)}] Đang quét: {query}")
                    search_url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}"
                    goto_success = False
                    for retry in range(3):
                        if is_stop_requested():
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
                        step_1_info["last_query_index"] = q_index
                        step_1_info["last_query_text"] = query
                        step_1_info["total_queries"] = len(queries)
                        step_1_info["total_links_collected"] = len(place_urls)
                        save_worker_flag(flag_data, flag_file)
                        continue
                    time.sleep(2)

                    try:
                        page.wait_for_selector('div[role="feed"]', timeout=8000)
                    except Exception:
                        pass

                    no_change_count = 0
                    last_count = len(place_urls)

                    while len(place_urls) < target_new_results_count:
                        if is_stop_requested():
                            break
                        links = page.locator('a[href*="/maps/place/"]').all()
                        for link in links:
                            try:
                                href = link.get_attribute('href')
                                if not href:
                                    continue
                                key = extract_unique_key(href)
                                if key and (key in existing_keys or key in session_keys or key in processed_keys_set):
                                    continue
                                # Lọc sớm nếu tên trên URL đã chứa từ khóa bị cấm (B2B, cung ứng, vật tư, máy móc, lưu trú...)
                                url_title = extract_title_from_url(href).lower()
                                if url_title and any(ex in url_title for ex in EXCLUDED_FNB_KEYWORDS):
                                    continue
                                if href not in place_urls:
                                    place_urls.append(href)
                                    if key:
                                        session_keys.add(key)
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

                    # Cập nhật cờ sau khi hoàn thành query này
                    step_1_info["last_query_index"] = q_index
                    step_1_info["last_query_text"] = query
                    step_1_info["total_queries"] = len(queries)
                    step_1_info["total_links_collected"] = len(place_urls)
                    save_worker_flag(flag_data, flag_file)

                    # Phương thức 3 (Bước 1): Định kỳ đóng trình duyệt -> dọn rác -> mở lại để giải phóng RAM & Code Cache
                    last_ran_q = q_index
                    queries_since_restart += 1
                    if step_mode != 3 and not is_stop_requested() and queries_since_restart >= BROWSER_RESTART_EVERY_QUERIES and q_index < len(queries) - 1:
                        if place_urls:
                            save_links_atomic(place_urls, links_file)
                        print(f"\n  [Cycle] 🔄 Đã quét {queries_since_restart} queries -> Khởi động lại trình duyệt để dọn Cache & giải phóng RAM...")
                        browser, context, page = restart_browser_for_ram_cleanup(
                            pw, context, browser, using_persistent_context,
                            active_auth_profile, headless_mode, show_browser,
                            output_file, f"Bước 1 ({queries_since_restart} queries)",
                        )
                        queries_since_restart = 0

                if last_ran_q >= start_q_index:
                    start_q_index = last_ran_q + 1

                # Lưu links lần cuối trước khi crawl chi tiết
                if place_urls:
                    save_links_atomic(place_urls, links_file)
                    print(f"  [Lưu] Đã lưu toàn bộ {len(place_urls)} links vào '{links_file}'")

                if not is_stop_requested() and (start_q_index >= len(queries) or len(place_urls) >= target_new_results_count):
                    step_1_completed = True
                    step_1_info["completed"] = True
                    flag_data["current_step"] = "step_1_completed" if step_mode == 1 else "step_2_crawl_details"
                    flag_data["processed_keys"] = list(processed_keys_set)
                    save_worker_flag(flag_data, flag_file)
                    if step_mode == 1:
                        print(f"\n  [Flag_Worker] ✅ Worker {worker_id}: Đã hoàn tất Bước 1 ({len(place_urls)} links đã lưu vào '{links_file}').")
                    else:
                        print(f"\n  [Flag_Worker] ✅ Worker {worker_id}: Đã hoàn tất Bước 1 ({len(place_urls)} links). Chuyển sang Bước 2!")

                # Phương thức 3 (Chuyển giao Bước 1 -> Bước 2): Dọn sạch 100% cache Bước 1 trước khi sang Bước 2
                if step_mode == 3 and not is_stop_requested():
                    print(f"\n  [Cơ chế 3] 🔄 Worker {worker_id}: Đã xong lô {queries_since_restart} queries Bước 1 -> Xả RAM & chuyển sang Bước 2...")
                    browser, context, page = restart_browser_for_ram_cleanup(
                        pw, context, browser, using_persistent_context,
                        active_auth_profile, headless_mode, show_browser,
                        output_file, f"Cơ chế 3: Bước 1 ({queries_since_restart} queries) -> Bước 2",
                    )
                    queries_since_restart = 0
                    cycle_phase = 2
                elif step_mode != 1 and not is_stop_requested() and queries_since_restart > 0 and len(place_urls) > 0:
                    print(f"  [Cycle] 🔄 Chuyển giao Bước 1 -> Bước 2: Đang làm sạch trình duyệt & RAM...")
                    browser, context, page = restart_browser_for_ram_cleanup(
                        pw, context, browser, using_persistent_context,
                        active_auth_profile, headless_mode, show_browser,
                        output_file, "Chuyển giao Bước 1 -> Bước 2",
                    )
                    queries_since_restart = 0

            # ==================== BƯỚC 2: CRAWL CHI TIẾT TỪNG ĐỊA ĐIỂM ====================
            if step_mode != 1 and (step_mode != 3 or cycle_phase == 2) and not is_stop_requested():
                start_link_index = max(0, step_2_info.get("last_link_index", -1) + 1)
                # Nếu Bước 1 vừa gom thêm link mới vượt qua vị trí đã cào của Bước 2 -> tự động mở khóa để cào tiếp
                if start_link_index < len(place_urls):
                    step_2_info["completed"] = False
                step_2_info["total_links"] = len(place_urls)
                flag_data["current_step"] = "step_2_crawl_details"
                flag_data["processed_keys"] = list(processed_keys_set)
                save_worker_flag(flag_data, flag_file)

                print(f"\n{'='*60}")
                print(f"  BƯỚC 2 - CRAWL CHI TIẾT TỪNG ĐỊA ĐIỂM (Worker {worker_id})")
                print(f"  Tổng links: {len(place_urls)} | Bắt đầu từ link: #{start_link_index + 1}")
                print(f"  Đã ghi nhận: {len(processed_keys_set)} keys đã xử lý | Đã lưu: {len(existing_records)} nhà hàng")
                print(f"  Tự động lưu cờ và checkpoint mỗi {FLAG_SAVE_EVERY_LINKS} links")
                print(f"  Chế độ tối ưu: chỉ tải DOM, bỏ qua ảnh/font/media")
                print(f"{'='*60}")

                if len(place_urls) == 0:
                    print(f"  [!] Không có link nào trong '{links_file}' để cào chi tiết!")
                elif start_link_index >= len(place_urls):
                    print(f"  [Flag_Worker] ✅ Worker {worker_id}: Đã cào chi tiết hết {len(place_urls)}/{len(place_urls)} links hiện có!")
                elif start_link_index > 0:
                    print(f"  [Flag_Worker] 🚩 Cờ Worker {worker_id}: Phục hồi Bước 2 từ link #{start_link_index + 1}/{len(place_urls)} (Bỏ qua {start_link_index} links trước đó)")

                links_processed_since_flag = 0
                links_since_restart = 0

                for i in range(start_link_index, len(place_urls)):
                    if is_stop_requested():
                        print(f"\n  [!] Dừng crawl theo yêu cầu. Đã thu thập {len(results)} kết quả.")
                        break

                    url = place_urls[i]
                    key = extract_unique_key(url)
                    if key and (key in existing_keys or key in processed_keys_set):
                        step_2_info["last_link_index"] = i
                        step_2_info["last_link_url"] = url
                        continue

                    # Phương thức 3 (Bước 2): Định kỳ đóng trình duyệt -> dọn rác -> mở lại sau mỗi N links
                    if links_since_restart >= BROWSER_RESTART_EVERY_LINKS:
                        flag_data["processed_keys"] = list(processed_keys_set)
                        step_2_info["total_links"] = len(place_urls)
                        step_2_info["total_saved_records"] = len(existing_records) + len(results)
                        save_worker_flag(flag_data, flag_file)
                        atomic_save(existing_records + results, output_file)
                        print(f"\n  [Cycle] 🔄 Đã crawl {links_since_restart} links -> Khởi động lại trình duyệt để dọn Cache & giải phóng RAM...")
                        browser, context, page = restart_browser_for_ram_cleanup(
                            pw, context, browser, using_persistent_context,
                            active_auth_profile, headless_mode, show_browser,
                            output_file, f"Bước 2 ({links_since_restart} links)",
                        )
                        links_since_restart = 0
                    links_since_restart += 1

                    try:
                        print(f"  [{i+1}/{len(place_urls)}] Đang crawl: {url[:80]}...")
                        goto_success = False
                        for retry in range(3):
                            if is_stop_requested():
                                break
                            try:
                                page.goto(url, wait_until="domcontentloaded", timeout=20000)
                                goto_success = True
                                break
                            except Exception as goto_err:
                                if retry < 2:
                                    print(f"  [{i+1}/{len(place_urls)}] ⚠️ Timeout tải trang (20s), đang thử lại ({retry + 2}/3)...")
                                    time.sleep(1.5)
                                else:
                                    print(f"  [{i+1}/{len(place_urls)}] ⚠️ Lỗi/Timeout tải trang sau 3 lần thử (20s), bỏ qua...")

                        if not goto_success:
                            if key:
                                processed_keys_set.add(key)
                            links_processed_since_flag += 1
                            step_2_info["last_link_index"] = i
                            step_2_info["last_link_url"] = url
                            if links_processed_since_flag >= FLAG_SAVE_EVERY_LINKS:
                                flag_data["processed_keys"] = list(processed_keys_set)
                                step_2_info["total_links"] = len(place_urls)
                                step_2_info["total_saved_records"] = len(existing_records) + len(results)
                                save_worker_flag(flag_data, flag_file)
                                atomic_save(existing_records + results, output_file)
                                links_processed_since_flag = 0
                                print(f"\n  [Flag_Worker] 🚩 Đã lưu cờ Worker {worker_id}: Vị trí link {i+1}/{len(place_urls)} | Đã lưu {len(existing_records) + len(results)} địa điểm hợp lệ\n")
                            continue

                        try:
                            page.wait_for_selector('h1, .DUwDvf', timeout=4000)
                        except Exception:
                            pass
                        time.sleep(0.3)

                        # Lấy tên địa điểm với 4 lớp dự phòng (Multi-layer Fallback để không bị N/A do nghẽn mạng)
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

                        # Dự phòng 1: Lấy từ tiêu đề trang trình duyệt (page.title)
                        if not title or title.upper() == "N/A":
                            try:
                                p_title = clean_text(page.title())
                                if p_title:
                                    p_title = re.sub(r'\s*-\s*Google Maps.*$', '', p_title, flags=re.IGNORECASE).strip()
                                    if p_title and p_title.upper() != "N/A":
                                        title = p_title
                            except Exception:
                                pass

                        # Dự phòng 2: Giải mã trực tiếp từ đường dẫn Google Maps URL
                        if not title or title.upper() == "N/A":
                            title = extract_title_from_url(url)

                        address_elements = page.locator('button[data-item-id^="address"]').all()
                        address_raw = address_elements[0].inner_text() if address_elements else "N/A"
                        address = clean_text(address_raw)

                        # Lấy SĐT: hỗ trợ nhiều số điện thoại và tách bằng ' - '
                        phone_elements = page.locator('button[data-item-id^="phone"]').all()
                        phone = ""
                        if phone_elements:
                            phone_raw = phone_elements[0].inner_text()
                            phone_parts = re.split(r'[\n,;/|]', phone_raw)
                            cleaned_phones = []
                            for part in phone_parts:
                                cleaned_phone = re.sub(r'[^0-9+]', '', part.strip())
                                if cleaned_phone and 9 <= len(cleaned_phone) <= 15:
                                    if cleaned_phone not in cleaned_phones:
                                        cleaned_phones.append(cleaned_phone)
                            phone = " - ".join(cleaned_phones)

                        website_elements = page.locator(
                            'a[data-item-id="authority"], a[aria-label*="Website"], a[aria-label*="Trang web"], '
                            'a[aria-label*="website"], a[aria-label*="trang web"]'
                        ).all()
                        website = website_elements[0].get_attribute('href') if website_elements else ""

                        # Category/loại hình
                        category = extract_category(page)

                        # Lọc: chỉ lấy các địa điểm nhà hàng hợp lệ
                        if not is_restaurant(title, category):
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
                                save_worker_flag(flag_data, flag_file)
                                atomic_save(existing_records + results, output_file)
                                links_processed_since_flag = 0
                                print(f"\n  [Flag_Worker] 🚩 Đã lưu cờ Worker {worker_id}: Vị trí link {i+1}/{len(place_urls)} | Đã lưu {len(existing_records) + len(results)} địa điểm hợp lệ\n")
                            continue

                        rating_text = (
                            page.locator('div[role="img"][aria-label*="stars"], div[role="img"][aria-label*="sao"]')
                            .first.get_attribute('aria-label')
                            if page.locator('div[role="img"][aria-label*="stars"], div[role="img"][aria-label*="sao"]').count() > 0
                            else ""
                        )
                        rating_match = re.search(r'(\d+[\.,]\d+|\d+)', rating_text)
                        if rating_match:
                            rating_val = rating_match.group(1).replace(',', '.')
                            rating = f"{float(rating_val):.1f}"
                        else:
                            rating = ""

                        place_id = extract_place_id(url)
                        item_url = f"https://www.google.com/maps/search/?api=1&query={title.replace(' ', '%20')}&query_place_id={place_id}" if place_id else url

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
                                save_worker_flag(flag_data, flag_file)
                                atomic_save(existing_records + results, output_file)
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
                            "totalScore": rating,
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
                            try:
                                atomic_save(existing_records + results, output_file)
                                flag_data["processed_keys"] = list(processed_keys_set)
                                step_2_info["total_links"] = len(place_urls)
                                step_2_info["total_saved_records"] = len(existing_records) + len(results)
                                save_worker_flag(flag_data, flag_file)
                                links_processed_since_flag = 0
                                print(f"\n  [Flag_Worker] 🚩 Đã lưu cờ Worker {worker_id}: Vị trí link {i+1}/{len(place_urls)} | Đã lưu {len(existing_records) + len(results)} địa điểm hợp lệ\n")
                            except Exception as save_err:
                                print(f"[!] Lỗi khi lưu checkpoint/cờ: {save_err}")

                    except Exception as e:
                        print(f"Lỗi khi crawl #{i+1}: {e}")
                        if key:
                            processed_keys_set.add(key)
                        links_processed_since_flag += 1
                        step_2_info["last_link_index"] = i
                        step_2_info["last_link_url"] = url
                        continue

            if step_mode == 3 and not is_stop_requested():
                all_round_records = existing_records + results
                atomic_save(all_round_records, output_file)
                flag_data["processed_keys"] = list(processed_keys_set)
                step_2_info["total_links"] = len(place_urls)
                step_2_info["total_saved_records"] = len(all_round_records)
                if merge_target_file:
                    auto_merge_into_main(all_round_records, merge_target_file, worker_id=worker_id)

                if step_1_completed:
                    step_2_info["completed"] = True
                    flag_data["current_step"] = "completed"
                    save_worker_flag(flag_data, flag_file)
                    print(f"\n  [Cơ chế 3] ✅ Worker {worker_id}: Đã hoàn tất 100% cả Bước 1 ({len(queries)} queries) và Bước 2 ({len(place_urls)} links)!")
                    break
                else:
                    print(f"\n  [Cơ chế 3] 🔄 Worker {worker_id}: Đã cào hết {len(place_urls)} links ở Bước 2 -> Xả RAM & quay lại Bước 1...")
                    browser, context, page = restart_browser_for_ram_cleanup(
                        pw, context, browser, using_persistent_context,
                        active_auth_profile, headless_mode, show_browser,
                        output_file, f"Cơ chế 3 (Vòng {cycle_round}): Xong Bước 2 -> Bước 1",
                    )
                    cycle_phase = 1
                    flag_data["current_step"] = "step_1_collect_links"
                    save_worker_flag(flag_data, flag_file)
                    continue
            else:
                break

        close_browser_context(context, browser, using_persistent_context)
    set_ram_cleanup_marker(output_file, False)

    # Phương thức 3 (Kết thúc phiên): Dọn sạch rác Cache lần cuối sau khi trình duyệt đã đóng hoàn toàn
    if active_auth_profile:
        clean_profile_cache(active_auth_profile)

    if step_mode == 1:
        # Chế độ Bước 1: chỉ lưu links và cờ Bước 1, không đụng vào output_file hay step_2
        if place_urls:
            save_links_atomic(place_urls, links_file)
        flag_data["processed_keys"] = list(processed_keys_set)
        step_1_info["total_links_collected"] = len(place_urls)
        save_worker_flag(flag_data, flag_file)

        print(f"\n{'='*60}")
        if is_stop_requested():
            print(f"  [!] ĐÃ TẠM DỪNG BƯỚC 1 - ĐÃ LƯU VỊ TRÍ QUERY!")
        else:
            print(f"  ✅ HOÀN TẤT BƯỚC 1 (CÀO LINKS)!")
        print(f"  Query gần nhất: #{step_1_info.get('last_query_index', -1) + 1}/{len(queries)} ('{step_1_info.get('last_query_text', '')}')")
        print(f"  Tổng links đã lưu tại '{links_file}': {len(place_urls)}")
        print(f"  Cờ tiến trình lưu tại: '{flag_file}'")
        print(f"{'='*60}")
        return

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
    if is_stop_requested() and place_urls:
        save_links_atomic(place_urls, links_file)
        print(f"  [Lưu] Đã lưu {len(place_urls)} links vào '{links_file}'")

    atomic_save(all_results, output_file)

    # Lưu cờ trạng thái kết thúc phiên
    flag_data["processed_keys"] = list(processed_keys_set)
    step_2_info["total_links"] = len(place_urls)
    step_2_info["total_saved_records"] = len(all_results)
    if not is_stop_requested():
        step_2_info["completed"] = True
        flag_data["current_step"] = "completed"
    save_worker_flag(flag_data, flag_file)

    if is_stop_requested():
        print(f"\n{'='*60}")
        print(f"  [!] ĐÃ LƯU DỮ LIỆU & CỜ SAU KHI TẠM DỪNG")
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
    if not is_stop_requested():
        try:
            with open(output_file + ".done", "w", encoding="utf-8") as f:
                json.dump({"new_results": len(results), "total": len(all_results)}, f)
        except Exception as e:
            print(f"[!] Không ghi được file .done: {e}")

    # Khôi phục signal handler cũ
    signal.signal(signal.SIGINT, old_signal_handler)

    return all_results


# ==================== KHU VỰC KHỞI CHẠY SCRIPT ====================
def build_full_query_list(exclude_areas=None):
    """
    Xây dựng danh sách query tìm kiếm ẩm thực & nhà hàng cho toàn bộ khu vực:
    1. Thành phố Đà Nẵng: Q. Cẩm Lệ (6 phường), Q. Hải Châu (9 phường), Q. Liên Chiểu (5 phường),
       Q. Ngũ Hành Sơn (4 phường), Q. Sơn Trà (6 phường), Q. Thanh Khê (6 phường),
       H. Hòa Vang (11 xã), H. Hoàng Sa (Không phân chia).
    2. Tỉnh Quảng Nam: TX. Điện Bàn (12 phường, 8 xã), H. Thăng Bình (1 thị trấn, 19 xã),
       H. Núi Thành (1 thị trấn, 16 xã), H. Đại Lộc (1 thị trấn, 17 xã), H. Duy Xuyên (1 thị trấn, 12 xã),
       TP. Tam Kỳ (8 phường, 4 xã), H. Quế Sơn (3 thị trấn, 15 xã), TP. Hội An (9 phường, 4 xã),
       H. Phú Ninh (1 thị trấn, 9 xã), H. Tiên Phước (1 thị trấn, 13 xã), H. Bắc Trà My (1 thị trấn, 12 xã),
       H. Hiệp Đức (1 thị trấn, 9 xã), H. Nam Trà My (10 xã), H. Phước Sơn (1 thị trấn, 11 xã),
       H. Nam Giang (1 thị trấn, 11 xã), H. Đông Giang (1 thị trấn, 10 xã), H. Tây Giang (10 xã).
    Tất cả các query đều được neo (anchor) địa lý bằng 'Đà Nẵng', 'Quảng Nam', 'Hội An', 'Tam Kỳ' để tránh nhảy map.
    exclude_areas: tập hợp tên khu vực muốn BỎ QUA.
    """
    exclude_areas = set(exclude_areas or [])

    # ==================== 1. KHU VỰC THÀNH PHỐ ĐÀ NẴNG ====================
    danang_areas = [
        # --- Địa danh tổng quan, du lịch & bãi biển nổi tiếng Đà Nẵng ---
        "Đà Nẵng", "Thành phố Đà Nẵng", "TP Đà Nẵng",
        "Biển Mỹ Khê Đà Nẵng", "Biển Non Nước Đà Nẵng", "Biển Phạm Văn Đồng Đà Nẵng",
        "Bán đảo Sơn Trà Đà Nẵng", "Bà Nà Hills Đà Nẵng", "Ngũ Hành Sơn Đà Nẵng",
        "Cầu Rồng Đà Nẵng", "Cầu Sông Hàn Đà Nẵng", "Chợ Hàn Đà Nẵng", "Chợ Cồn Đà Nẵng",
        "Phố cổ Hải Châu Đà Nẵng", "Làng đá Non Nước Đà Nẵng", "Sân bay Đà Nẵng",

        # --- Quận Cẩm Lệ (6 phường) ---
        "Quận Cẩm Lệ Đà Nẵng", "Cẩm Lệ Đà Nẵng",
        "phường Hòa An Cẩm Lệ Đà Nẵng", "phường Hòa Phát Cẩm Lệ Đà Nẵng",
        "phường Hòa Thọ Đông Cẩm Lệ Đà Nẵng", "phường Hòa Thọ Tây Cẩm Lệ Đà Nẵng",
        "phường Hòa Xuân Cẩm Lệ Đà Nẵng", "phường Khuê Trung Cẩm Lệ Đà Nẵng",

        # --- Quận Hải Châu (9 phường) ---
        "Quận Hải Châu Đà Nẵng", "Hải Châu Đà Nẵng",
        "phường Bình Thuận Hải Châu Đà Nẵng", "phường Hải Châu Hải Châu Đà Nẵng",
        "phường Hòa Cường Bắc Hải Châu Đà Nẵng", "phường Hòa Cường Nam Hải Châu Đà Nẵng",
        "phường Hòa Thuận Tây Hải Châu Đà Nẵng", "phường Phước Ninh Hải Châu Đà Nẵng",
        "phường Thạch Thang Hải Châu Đà Nẵng", "phường Thanh Bình Hải Châu Đà Nẵng",
        "phường Thuận Phước Hải Châu Đà Nẵng",

        # --- Quận Liên Chiểu (5 phường) ---
        "Quận Liên Chiểu Đà Nẵng", "Liên Chiểu Đà Nẵng",
        "phường Hòa Hiệp Bắc Liên Chiểu Đà Nẵng", "phường Hòa Hiệp Nam Liên Chiểu Đà Nẵng",
        "phường Hòa Khánh Bắc Liên Chiểu Đà Nẵng", "phường Hòa Khánh Nam Liên Chiểu Đà Nẵng",
        "phường Hòa Minh Liên Chiểu Đà Nẵng",

        # --- Quận Ngũ Hành Sơn (4 phường) ---
        "Quận Ngũ Hành Sơn Đà Nẵng", "Ngũ Hành Sơn Đà Nẵng",
        "phường Hòa Hải Ngũ Hành Sơn Đà Nẵng", "phường Hòa Quý Ngũ Hành Sơn Đà Nẵng",
        "phường Khuê Mỹ Ngũ Hành Sơn Đà Nẵng", "phường Mỹ An Ngũ Hành Sơn Đà Nẵng",

        # --- Quận Sơn Trà (6 phường) ---
        "Quận Sơn Trà Đà Nẵng", "Sơn Trà Đà Nẵng",
        "phường An Hải Bắc Sơn Trà Đà Nẵng", "phường An Hải Nam Sơn Trà Đà Nẵng",
        "phường Mân Thái Sơn Trà Đà Nẵng", "phường Nại Hiên Đông Sơn Trà Đà Nẵng",
        "phường Phước Mỹ Sơn Trà Đà Nẵng", "phường Thọ Quang Sơn Trà Đà Nẵng",

        # --- Quận Thanh Khê (6 phường) ---
        "Quận Thanh Khê Đà Nẵng", "Thanh Khê Đà Nẵng",
        "phường An Khê Thanh Khê Đà Nẵng", "phường Chính Gián Thanh Khê Đà Nẵng",
        "phường Thạc Gián Thanh Khê Đà Nẵng", "phường Thanh Khê Đông Thanh Khê Đà Nẵng",
        "phường Thanh Khê Tây Thanh Khê Đà Nẵng", "phường Xuân Hà Thanh Khê Đà Nẵng",

        # --- Huyện Hòa Vang (11 xã) ---
        "Huyện Hòa Vang Đà Nẵng", "Hòa Vang Đà Nẵng",
        "xã Hòa Bắc Hòa Vang Đà Nẵng", "xã Hòa Châu Hòa Vang Đà Nẵng",
        "xã Hòa Khương Hòa Vang Đà Nẵng", "xã Hòa Liên Hòa Vang Đà Nẵng",
        "xã Hòa Nhơn Hòa Vang Đà Nẵng", "xã Hòa Ninh Hòa Vang Đà Nẵng",
        "xã Hòa Phong Hòa Vang Đà Nẵng", "xã Hòa Phú Hòa Vang Đà Nẵng",
        "xã Hòa Phước Hòa Vang Đà Nẵng", "xã Hòa Sơn Hòa Vang Đà Nẵng",
        "xã Hòa Tiến Hòa Vang Đà Nẵng",

        # --- Huyện Hoàng Sa (Không phân chia) ---
        "Huyện Hoàng Sa Đà Nẵng", "Hoàng Sa Đà Nẵng"
    ]

    # ==================== 2. KHU VỰC TỈNH QUẢNG NAM ====================
    quangnam_areas = [
        # --- Địa danh tổng quan, du lịch & di sản nổi tiếng Quảng Nam ---
        "Quảng Nam", "Tỉnh Quảng Nam", "Phố cổ Hội An Quảng Nam", "Hội An", "Tam Kỳ",
        "Thánh địa Mỹ Sơn Quảng Nam", "Cù Lao Chàm Hội An", "Biển An Bàng Hội An",
        "Biển Cửa Đại Hội An", "Biển Hà My Điện Bàn Quảng Nam", "Biển Tam Thanh Tam Kỳ",
        "Rừng dừa Bảy Mẫu Hội An", "Làng gốm Thanh Hà Hội An", "Làng rau Trà Quế Hội An",
        "Làng bích họa Tam Thanh Tam Kỳ", "Hồ Phú Ninh Quảng Nam", "Sân bay Chu Lai Quảng Nam",

        # --- Thị xã Điện Bàn (12 phường, 8 xã) ---
        "Thị xã Điện Bàn Quảng Nam", "TX Điện Bàn Quảng Nam", "Điện Bàn Quảng Nam",
        "phường Điện An Điện Bàn Quảng Nam", "phường Điện Dương Điện Bàn Quảng Nam",
        "phường Điện Minh Điện Bàn Quảng Nam", "phường Điện Nam Bắc Điện Bàn Quảng Nam",
        "phường Điện Nam Đông Điện Bàn Quảng Nam", "phường Điện Nam Trung Điện Bàn Quảng Nam",
        "phường Điện Ngọc Điện Bàn Quảng Nam", "phường Điện Phương Điện Bàn Quảng Nam",
        "phường Điện Thắng Bắc Điện Bàn Quảng Nam", "phường Điện Thắng Nam Điện Bàn Quảng Nam",
        "phường Điện Thắng Trung Điện Bàn Quảng Nam", "phường Vĩnh Điện Điện Bàn Quảng Nam",
        "xã Điện Hòa Điện Bàn Quảng Nam", "xã Điện Hồng Điện Bàn Quảng Nam",
        "xã Điện Phong Điện Bàn Quảng Nam", "xã Điện Phước Điện Bàn Quảng Nam",
        "xã Điện Quang Điện Bàn Quảng Nam", "xã Điện Thọ Điện Bàn Quảng Nam",
        "xã Điện Tiến Điện Bàn Quảng Nam", "xã Điện Trung Điện Bàn Quảng Nam",

        # --- Huyện Thăng Bình (1 thị trấn, 19 xã) ---
        "Huyện Thăng Bình Quảng Nam", "Thăng Bình Quảng Nam",
        "thị trấn Hà Lam Thăng Bình Quảng Nam",
        "xã Bình An Thăng Bình Quảng Nam", "xã Bình Đào Thăng Bình Quảng Nam",
        "xã Bình Định Thăng Bình Quảng Nam", "xã Bình Dương Thăng Bình Quảng Nam",
        "xã Bình Giang Thăng Bình Quảng Nam", "xã Bình Hải Thăng Bình Quảng Nam",
        "xã Bình Lãnh Thăng Bình Quảng Nam", "xã Bình Minh Thăng Bình Quảng Nam",
        "xã Bình Nam Thăng Bình Quảng Nam", "xã Bình Nguyên Thăng Bình Quảng Nam",
        "xã Bình Phú Thăng Bình Quảng Nam", "xã Bình Phục Thăng Bình Quảng Nam",
        "xã Bình Quế Thăng Bình Quảng Nam", "xã Bình Quý Thăng Bình Quảng Nam",
        "xã Bình Sa Thăng Bình Quảng Nam", "xã Bình Trị Thăng Bình Quảng Nam",
        "xã Bình Triều Thăng Bình Quảng Nam", "xã Bình Trung Thăng Bình Quảng Nam",
        "xã Bình Tú Thăng Bình Quảng Nam",

        # --- Huyện Núi Thành (1 thị trấn, 16 xã) ---
        "Huyện Núi Thành Quảng Nam", "Núi Thành Quảng Nam",
        "thị trấn Núi Thành Núi Thành Quảng Nam",
        "xã Tam Anh Bắc Núi Thành Quảng Nam", "xã Tam Anh Nam Núi Thành Quảng Nam",
        "xã Tam Giang Núi Thành Quảng Nam", "xã Tam Hải Núi Thành Quảng Nam",
        "xã Tam Hiệp Núi Thành Quảng Nam", "xã Tam Hòa Núi Thành Quảng Nam",
        "xã Tam Mỹ Đông Núi Thành Quảng Nam", "xã Tam Mỹ Tây Núi Thành Quảng Nam",
        "xã Tam Nghĩa Núi Thành Quảng Nam", "xã Tam Quang Núi Thành Quảng Nam",
        "xã Tam Sơn Núi Thành Quảng Nam", "xã Tam Thạnh Núi Thành Quảng Nam",
        "xã Tam Tiến Núi Thành Quảng Nam", "xã Tam Trà Núi Thành Quảng Nam",
        "xã Tam Xuân I Núi Thành Quảng Nam", "xã Tam Xuân II Núi Thành Quảng Nam",

        # --- Huyện Đại Lộc (1 thị trấn, 17 xã) ---
        "Huyện Đại Lộc Quảng Nam", "Đại Lộc Quảng Nam",
        "thị trấn Ái Nghĩa Đại Lộc Quảng Nam",
        "xã Đại An Đại Lộc Quảng Nam", "xã Đại Chánh Đại Lộc Quảng Nam",
        "xã Đại Cường Đại Lộc Quảng Nam", "xã Đại Đồng Đại Lộc Quảng Nam",
        "xã Đại Hiệp Đại Lộc Quảng Nam", "xã Đại Hòa Đại Lộc Quảng Nam",
        "xã Đại Hồng Đại Lộc Quảng Nam", "xã Đại Hưng Đại Lộc Quảng Nam",
        "xã Đại Lãnh Đại Lộc Quảng Nam", "xã Đại Minh Đại Lộc Quảng Nam",
        "xã Đại Nghĩa Đại Lộc Quảng Nam", "xã Đại Phong Đại Lộc Quảng Nam",
        "xã Đại Quang Đại Lộc Quảng Nam", "xã Đại Sơn Đại Lộc Quảng Nam",
        "xã Đại Tân Đại Lộc Quảng Nam", "xã Đại Thạnh Đại Lộc Quảng Nam",
        "xã Đại Thắng Đại Lộc Quảng Nam",

        # --- Huyện Duy Xuyên (1 thị trấn, 12 xã) ---
        "Huyện Duy Xuyên Quảng Nam", "Duy Xuyên Quảng Nam",
        "thị trấn Nam Phước Duy Xuyên Quảng Nam",
        "xã Duy Châu Duy Xuyên Quảng Nam", "xã Duy Hải Duy Xuyên Quảng Nam",
        "xã Duy Hòa Duy Xuyên Quảng Nam", "xã Duy Nghĩa Duy Xuyên Quảng Nam",
        "xã Duy Phú Duy Xuyên Quảng Nam", "xã Duy Phước Duy Xuyên Quảng Nam",
        "xã Duy Sơn Duy Xuyên Quảng Nam", "xã Duy Tân Duy Xuyên Quảng Nam",
        "xã Duy Thành Duy Xuyên Quảng Nam", "xã Duy Trinh Duy Xuyên Quảng Nam",
        "xã Duy Trung Duy Xuyên Quảng Nam", "xã Duy Vinh Duy Xuyên Quảng Nam",

        # --- Thành phố Tam Kỳ (8 phường, 4 xã) ---
        "Thành phố Tam Kỳ Quảng Nam", "TP Tam Kỳ Quảng Nam", "Tam Kỳ Quảng Nam",
        "phường An Mỹ Tam Kỳ Quảng Nam", "phường An Phú Tam Kỳ Quảng Nam",
        "phường An Sơn Tam Kỳ Quảng Nam", "phường An Xuân Tam Kỳ Quảng Nam",
        "phường Hòa Hương Tam Kỳ Quảng Nam", "phường Hòa Thuận Tam Kỳ Quảng Nam",
        "phường Tân Thạnh Tam Kỳ Quảng Nam", "phường Trường Xuân Tam Kỳ Quảng Nam",
        "xã Tam Ngọc Tam Kỳ Quảng Nam", "xã Tam Phú Tam Kỳ Quảng Nam",
        "xã Tam Thanh Tam Kỳ Quảng Nam", "xã Tam Thăng Tam Kỳ Quảng Nam",

        # --- Huyện Quế Sơn (3 thị trấn, 15 xã) ---
        "Huyện Quế Sơn Quảng Nam", "Quế Sơn Quảng Nam",
        "thị trấn Đông Phú Quế Sơn Quảng Nam", "thị trấn Hương An Quế Sơn Quảng Nam",
        "thị trấn Trung Phước Quế Sơn Quảng Nam",
        "xã Ninh Phước Quế Sơn Quảng Nam", "xã Phước Ninh Quế Sơn Quảng Nam",
        "xã Quế An Quế Sơn Quảng Nam", "xã Quế Châu Quế Sơn Quảng Nam",
        "xã Quế Hiệp Quế Sơn Quảng Nam", "xã Quế Lâm Quế Sơn Quảng Nam",
        "xã Quế Long Quế Sơn Quảng Nam", "xã Quế Lộc Quế Sơn Quảng Nam",
        "xã Quế Minh Quế Sơn Quảng Nam", "xã Quế Mỹ Quế Sơn Quảng Nam",
        "xã Quế Phong Quế Sơn Quảng Nam", "xã Quế Phú Quế Sơn Quảng Nam",
        "xã Quế Thuận Quế Sơn Quảng Nam", "xã Quế Xuân 1 Quế Sơn Quảng Nam",
        "xã Quế Xuân 2 Quế Sơn Quảng Nam",

        # --- Thành phố Hội An (9 phường, 4 xã) ---
        "Thành phố Hội An Quảng Nam", "TP Hội An Quảng Nam", "Hội An Quảng Nam",
        "phường Cẩm An Hội An Quảng Nam", "phường Cẩm Châu Hội An Quảng Nam",
        "phường Cẩm Nam Hội An Quảng Nam", "phường Cẩm Phô Hội An Quảng Nam",
        "phường Cửa Đại Hội An Quảng Nam", "phường Minh An Hội An Quảng Nam",
        "phường Sơn Phong Hội An Quảng Nam", "phường Tân An Hội An Quảng Nam",
        "phường Thanh Hà Hội An Quảng Nam",
        "xã Cẩm Hà Hội An Quảng Nam", "xã Cẩm Kim Hội An Quảng Nam",
        "xã Cẩm Thanh Hội An Quảng Nam", "xã Tân Hiệp Hội An Quảng Nam",

        # --- Huyện Phú Ninh (1 thị trấn, 9 xã) ---
        "Huyện Phú Ninh Quảng Nam", "Phú Ninh Quảng Nam",
        "thị trấn Phú Thịnh Phú Ninh Quảng Nam",
        "xã Tam An Phú Ninh Quảng Nam", "xã Tam Đại Phú Ninh Quảng Nam",
        "xã Tam Dân Phú Ninh Quảng Nam", "xã Tam Đàn Phú Ninh Quảng Nam",
        "xã Tam Lãnh Phú Ninh Quảng Nam", "xã Tam Lộc Phú Ninh Quảng Nam",
        "xã Tam Phước Phú Ninh Quảng Nam", "xã Tam Thái Phú Ninh Quảng Nam",
        "xã Tam Thành Phú Ninh Quảng Nam",

        # --- Huyện Tiên Phước (1 thị trấn, 13 xã) ---
        "Huyện Tiên Phước Quảng Nam", "Tiên Phước Quảng Nam",
        "thị trấn Tiên Kỳ Tiên Phước Quảng Nam",
        "xã Tiên An Tiên Phước Quảng Nam", "xã Tiên Cảnh Tiên Phước Quảng Nam",
        "xã Tiên Châu Tiên Phước Quảng Nam", "xã Tiên Hà Tiên Phước Quảng Nam",
        "xã Tiên Hiệp Tiên Phước Quảng Nam", "xã Tiên Lãnh Tiên Phước Quảng Nam",
        "xã Tiên Lập Tiên Phước Quảng Nam", "xã Tiên Lộc Tiên Phước Quảng Nam",
        "xã Tiên Mỹ Tiên Phước Quảng Nam", "xã Tiên Ngọc Tiên Phước Quảng Nam",
        "xã Tiên Phong Tiên Phước Quảng Nam", "xã Tiên Sơn Tiên Phước Quảng Nam",
        "xã Tiên Thọ Tiên Phước Quảng Nam",

        # --- Huyện Bắc Trà My (1 thị trấn, 12 xã) ---
        "Huyện Bắc Trà My Quảng Nam", "Bắc Trà My Quảng Nam",
        "thị trấn Trà My Bắc Trà My Quảng Nam",
        "xã Trà Bui Bắc Trà My Quảng Nam", "xã Trà Đốc Bắc Trà My Quảng Nam",
        "xã Trà Đông Bắc Trà My Quảng Nam", "xã Trà Dương Bắc Trà My Quảng Nam",
        "xã Trà Giác Bắc Trà My Quảng Nam", "xã Trà Giang Bắc Trà My Quảng Nam",
        "xã Trà Giáp Bắc Trà My Quảng Nam", "xã Trà Ka Bắc Trà My Quảng Nam",
        "xã Trà Kót Bắc Trà My Quảng Nam", "xã Trà Nú Bắc Trà My Quảng Nam",
        "xã Trà Sơn Bắc Trà My Quảng Nam", "xã Trà Tân Bắc Trà My Quảng Nam",

        # --- Huyện Hiệp Đức (1 thị trấn, 9 xã) ---
        "Huyện Hiệp Đức Quảng Nam", "Hiệp Đức Quảng Nam",
        "thị trấn Tân Bình Hiệp Đức Quảng Nam",
        "xã Bình Lâm Hiệp Đức Quảng Nam", "xã Bình Sơn Hiệp Đức Quảng Nam",
        "xã Phước Gia Hiệp Đức Quảng Nam", "xã Phước Trà Hiệp Đức Quảng Nam",
        "xã Quế Lưu Hiệp Đức Quảng Nam", "xã Quế Tân Hiệp Đức Quảng Nam",
        "xã Quế Thọ Hiệp Đức Quảng Nam", "xã Sông Trà Hiệp Đức Quảng Nam",
        "xã Thăng Phước Hiệp Đức Quảng Nam",

        # --- Huyện Nam Trà My (10 xã) ---
        "Huyện Nam Trà My Quảng Nam", "Nam Trà My Quảng Nam",
        "xã Trà Cang Nam Trà My Quảng Nam", "xã Trà Don Nam Trà My Quảng Nam",
        "xã Trà Dơn Nam Trà My Quảng Nam", "xã Trà Leng Nam Trà My Quảng Nam",
        "xã Trà Linh Nam Trà My Quảng Nam", "xã Trà Mai Nam Trà My Quảng Nam",
        "xã Trà Nam Nam Trà My Quảng Nam", "xã Trà Tập Nam Trà My Quảng Nam",
        "xã Trà Vân Nam Trà My Quảng Nam", "xã Trà Vinh Nam Trà My Quảng Nam",

        # --- Huyện Phước Sơn (1 thị trấn, 11 xã) ---
        "Huyện Phước Sơn Quảng Nam", "Phước Sơn Quảng Nam",
        "thị trấn Khâm Đức Phước Sơn Quảng Nam",
        "xã Phước Chánh Phước Sơn Quảng Nam", "xã Phước Công Phước Sơn Quảng Nam",
        "xã Phước Đức Phước Sơn Quảng Nam", "xã Phước Hiệp Phước Sơn Quảng Nam",
        "xã Phước Hòa Phước Sơn Quảng Nam", "xã Phước Kim Phước Sơn Quảng Nam",
        "xã Phước Lộc Phước Sơn Quảng Nam", "xã Phước Mỹ Phước Sơn Quảng Nam",
        "xã Phước Năng Phước Sơn Quảng Nam", "xã Phước Thành Phước Sơn Quảng Nam",
        "xã Phước Xuân Phước Sơn Quảng Nam",

        # --- Huyện Nam Giang (1 thị trấn, 11 xã) ---
        "Huyện Nam Giang Quảng Nam", "Nam Giang Quảng Nam",
        "thị trấn Thạnh Mỹ Nam Giang Quảng Nam",
        "xã Cà Dy Nam Giang Quảng Nam", "xã Chà Vàl Nam Giang Quảng Nam",
        "xã Chơ Chun Nam Giang Quảng Nam", "xã Đắc Pre Nam Giang Quảng Nam",
        "xã Đắc Pring Nam Giang Quảng Nam", "xã Đắc Tôi Nam Giang Quảng Nam",
        "xã La Dêê Nam Giang Quảng Nam", "xã La Êê Nam Giang Quảng Nam",
        "xã Tà Bhing Nam Giang Quảng Nam", "xã Tà Pơơ Nam Giang Quảng Nam",
        "xã Zuôih Nam Giang Quảng Nam",

        # --- Huyện Đông Giang (1 thị trấn, 10 xã) ---
        "Huyện Đông Giang Quảng Nam", "Đông Giang Quảng Nam",
        "thị trấn Prao Đông Giang Quảng Nam",
        "xã A Rooi Đông Giang Quảng Nam", "xã A Ting Đông Giang Quảng Nam",
        "xã Ba Đông Giang Quảng Nam", "xã Jơ Ngây Đông Giang Quảng Nam",
        "xã Kà Dăng Đông Giang Quảng Nam", "xã Mà Cooih Đông Giang Quảng Nam",
        "xã Sông Kôn Đông Giang Quảng Nam", "xã Tà Lu Đông Giang Quảng Nam",
        "xã Tư Đông Giang Quảng Nam", "xã Zà Hung Đông Giang Quảng Nam",

        # --- Huyện Tây Giang (10 xã) ---
        "Huyện Tây Giang Quảng Nam", "Tây Giang Quảng Nam",
        "xã A Tiêng Tây Giang Quảng Nam", "xã A Vương Tây Giang Quảng Nam",
        "xã A Xan Tây Giang Quảng Nam", "xã Anông Tây Giang Quảng Nam",
        "xã Bha Lêê Tây Giang Quảng Nam", "xã Ch'ơm Tây Giang Quảng Nam",
        "xã Dang Tây Giang Quảng Nam", "xã Gari Tây Giang Quảng Nam",
        "xã Lăng Tây Giang Quảng Nam", "xã Tr'Hy Tây Giang Quảng Nam"
    ]

    queries = []
    travel_target_areas = danang_areas + quangnam_areas

    # Khu vực trung tâm / điểm du lịch trọng điểm cho nhóm từ khóa bổ sung
    core_tourist_areas = [
        "Đà Nẵng", "Thành phố Đà Nẵng", "TP Đà Nẵng",
        "Biển Mỹ Khê Đà Nẵng", "Biển Non Nước Đà Nẵng", "Biển Phạm Văn Đồng Đà Nẵng",
        "Bán đảo Sơn Trà Đà Nẵng", "Bà Nà Hills Đà Nẵng", "Ngũ Hành Sơn Đà Nẵng",
        "Cầu Rồng Đà Nẵng", "Cầu Sông Hàn Đà Nẵng", "Chợ Hàn Đà Nẵng", "Chợ Cồn Đà Nẵng",
        "Phố cổ Hải Châu Đà Nẵng", "Làng đá Non Nước Đà Nẵng", "Sân bay Đà Nẵng",
        "Quận Hải Châu Đà Nẵng", "Hải Châu Đà Nẵng",
        "Quận Sơn Trà Đà Nẵng", "Sơn Trà Đà Nẵng",
        "Quận Ngũ Hành Sơn Đà Nẵng", "Ngũ Hành Sơn Đà Nẵng",
        "Quận Thanh Khê Đà Nẵng", "Thanh Khê Đà Nẵng",
        "Quận Liên Chiểu Đà Nẵng", "Liên Chiểu Đà Nẵng",
        "Quận Cẩm Lệ Đà Nẵng", "Cẩm Lệ Đà Nẵng",
        "Thành phố Hội An Quảng Nam", "TP Hội An Quảng Nam", "Hội An Quảng Nam",
        "phường Minh An Hội An Quảng Nam", "phường Cẩm Phô Hội An Quảng Nam",
        "phường Cửa Đại Hội An Quảng Nam", "phường Cẩm An Hội An Quảng Nam",
        "Thành phố Tam Kỳ Quảng Nam", "TP Tam Kỳ Quảng Nam", "Tam Kỳ Quảng Nam",
        "Thị xã Điện Bàn Quảng Nam", "Điện Bàn Quảng Nam",
    ]
    core_tourist_areas_set = set(core_tourist_areas)

    for area in travel_target_areas:
        if area in exclude_areas:
            continue

        # Nhóm chạy hàng loạt (ưu tiên cao - mọi khu vực):
        queries.extend([
            f"công ty du lịch {area}",
            f"công ty cổ phần du lịch {area}",
            f"lữ hành {area}",
            f"đại lý du lịch {area}",
            f"tour du lịch {area}",
            f"travel agency {area}",
            f"tour operator {area}",
        ])

        # Nhóm chạy bổ sung (khu vực trung tâm / điểm du lịch trọng điểm):
        if area in core_tourist_areas_set:
            queries.extend([
                f"dịch vụ du lịch {area}",
                f"điều hành tour {area}",
                f"dịch vụ đặt tour {area}",
                f"du thuyền {area}",
                f"cruise agency {area}",
                f"tour tham quan {area}",
                f"sightseeing tour agency {area}",
                f"đại lý vé máy bay {area}",
                f"airline ticket agency {area}",
                f"dịch vụ visa {area}",
                f"visa consulting service {area}",
            ])

    return queries



if __name__ == "__main__":
    # Cho phép chạy theo 2 cách:
    #   1) Không tham số (mặc định, giữ nguyên hành vi cũ):
    #        python map_scraper_restaurant.py
    #      -> chạy đủ các query, lưu vào data_restaurants.json
    #
    #   2) Có tham số (dùng cho chế độ chạy song song worker qua split_map_queries.py hoặc command line):
    #        python map_scraper_restaurant.py <output_file.json> <queries_file.json> [file_chong_trung1,file_chong_trung2,...]
    #      ví dụ:
    #        python map_scraper_restaurant.py crawl_data1.json queries_worker1.json data_restaurants.json
    pos_args = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    step_mode_arg = None
    start_step_arg = 1
    merge_target_arg = None
    for arg in sys.argv[1:]:
        if arg.startswith("--profile-dir="):
            AUTH_PROFILE_PATH = arg.split("=", 1)[1].strip('"').strip("'")
        elif arg.startswith("--step="):
            val = arg.split("=", 1)[1].strip()
            if val in ("1", "2", "3"):
                step_mode_arg = int(val)
        elif arg.startswith("--start-step="):
            val = arg.split("=", 1)[1].strip()
            if val in ("1", "2"):
                start_step_arg = int(val)
        elif arg.startswith("--merge-target="):
            merge_target_arg = arg.split("=", 1)[1].strip('"').strip("'")

    if pos_args:
        output_filename = pos_args[0]
        queries_file = pos_args[1] if len(pos_args) > 1 else None
        extra_dedupe_files = pos_args[2].split(",") if len(pos_args) > 2 else []
        max_results_arg = int(pos_args[3]) if len(pos_args) > 3 and pos_args[3].isdigit() else 500000
        if len(pos_args) > 4 and not AUTH_PROFILE_PATH:
            AUTH_PROFILE_PATH = pos_args[4]

        if step_mode_arg == 2:
            search_queries = []
        elif queries_file and os.path.exists(queries_file):
            with open(queries_file, "r", encoding="utf-8") as f:
                search_queries = json.load(f)
            print(f"[*] Đã nạp {len(search_queries)} query từ '{queries_file}'.")
        else:
            print(f"[!] Không tìm thấy file query '{queries_file}', dùng toàn bộ query mặc định.")
            search_queries = build_full_query_list()
    else:
        output_filename = "data_restaurants.json"
        extra_dedupe_files = []
        max_results_arg = 500000
        search_queries = [] if step_mode_arg == 2 else build_full_query_list()

    scrape_google_maps_multi(
        search_queries,
        max_results=max_results_arg,
        output_file=output_filename,
        extra_dedupe_files=extra_dedupe_files,
        step_mode=step_mode_arg,
        start_step=start_step_arg,
        merge_target_file=merge_target_arg,
    )
