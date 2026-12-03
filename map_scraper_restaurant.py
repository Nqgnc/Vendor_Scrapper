import sys
import time
import json
import re
import os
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
USER_PROFILE = os.environ.get('USERPROFILE', os.path.expanduser('~'))
CHROME_PROFILE_PATH = os.path.join(USER_PROFILE, r"AppData\Local\Google\Chrome\User Data")

# Profile Chromium riêng đã kích hoạt qua login_account.py
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MASTER_AUTH_PROFILE_PATH = os.path.join(BASE_DIR, "chrome_profile_master")
AUTH_PROFILE_PATH = None  # Sẽ tự động nhận diện từ --profile-dir, sys.argv hoặc chrome_profile_master/.activated

CHECKPOINT_EVERY = 10  # Lưu checkpoint sau mỗi N địa điểm đã quét chi tiết, tránh mất dữ liệu nếu crash giữa chừng

LINKS_FOLDER = "links_workers"
CRAWL_FOLDER = "crawl_data"
LINKS_SAVE_EVERY = 10  # Lưu links ra file mỗi N links mới tìm được, phòng crash mất dữ liệu
FLAGS_FOLDER = "Flag_Worker"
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
# 1. Danh sách Category bị loại trừ triệt để (B2B, Wholesaler, Cung ứng, Phi F&B)
EXCLUDE_FNB_CATEGORIES = [
    # A. B2B, bán buôn, cung ứng, sản xuất
    "seafood wholesaler", "catering food and drink supplier", "dried seafood store",
    "food manufacturer", "food products supplier", "food manufacturing supply",
    "food processing company", "food producer", "wholesaler", "wholesale food store",
    "frozen food manufacturer", "seafood farm", "staple food package", "caterer",
    # B. Bán lẻ nguyên liệu thô / Chợ thực phẩm / Cửa hàng bán lẻ phi F&B
    "health food store", "organic food store", "frozen food store", "food store",
    "meat products store", "grocery store", "fresh food market", "convenience store",
    "general store", "department store", "clothing store", "hardware store", "market",
    # C. Phi F&B, thiết bị, dịch vụ, nội thất, viễn thông, mua sắm
    "restaurant supply store", "bar restaurant furniture store", "food processing equipment",
    "kitchen supply store", "kitchen remodeler", "grill store", "building materials supplier",
    "cell phone store", "cell phone accessory store", "phone repair", "electronics store",
    "telecommunications service provider", "luggage store", "shopping mall",
    "food and beverage consultant", "business development service", "recruiter",
    "taxi service", "transportation service", "transit station", "car rental agency", "car dealer",
    "train station", "train yard", "suburban train line", "subway station", "metro station", "railway station", "railroad station",
    "bus station", "bus stop", "bus company", "bus depot", "bus charter", "car inspection station",
    "electric vehicle charging station", "second hand store",
    "ga tàu", "ga tàu hỏa", "ga xe lửa", "nhà ga", "bến xe", "bến xe khách", "trạm xe buýt",
    # D. Cơ quan công quyền, công ty, tài chính, cộng đồng
    "village hall", "city hall", "police station", "police department", "government office",
    "public safety office", "courthouse", "city courthouse", "post office", "bank", "corporate office", "holding company",
    "software company", "construction company", "logistics service",
    "property management company", "community center", "cultural house",
    # E. Y tế, giáo dục & Thú cưng (Bổ sung từ bộ lọc khách sạn)
    "hospital", "clinic", "medical clinic", "pharmacy", "drugstore", "veterinarian", "animal hospital",
    "community health center", "community health centre", "health center", "health centre",
    "educational institution", "education center", "kindergarten", "preschool", "nursery school",
    "day care", "child care", "school", "primary school", "high school", "university", "college",
    "vocational school", "public school", "public library",
    "pet groomer", "pet sitter", "pet store", "pet supply store",
    # F. Làm đẹp, Cắt tóc, Tiệm tóc, Giặt ủi & Xe cộ (Khắc phục lỗi Barber shop & Car wash)
    "barber shop", "barber", "hair salon", "hairdresser", "beauty salon",
    "car wash", "auto repair shop", "car repair", "gas station", "garage",
    # G. Địa điểm sự kiện, lưu trú, giải trí, tôn giáo, cư trú phi F&B (ĐÃ CHO PHÉP WEDDING VENUE / TIỆC CƯỚI)
    "wedding planner", "wedding service", "wedding store", "wedding photographer", "bridal shop",
    "event planner", "training center", "bus stop", "tourist attraction",
    "rv park", "farm", "fishing pond", "barbecue area", "religious institution", "catholic church", "church",
    "buddhist temple", "temple", "pagoda", "place of worship",
    "housing complex", "condominium complex", "apartment building",
    "internet cafe", "video game store", "video game rental store", "gaming center", "electrical supply store",
    "video karaoke", "cabaret club", "night club", "badminton complex", "internet shop",
    "fishing camp", "fishing lake", "fishing area", "fishing store",
    "campground", "camping", "glamping", "corporate campus",
    "children's camp", "children’s camp", "children camp",
    "children's amusement center", "children’s amusement center", "children amusement center",
    "children's club", "children’s club", "children's party service", "children’s party service",
    "indoor playground", "playground", "trại trẻ em", "trại hè thiếu nhi",
    # H. Rác giao diện Google Maps
    "add hours", "add a photo"
]

# 2. Danh sách từ khóa cấm trong Tên và Category (B2B, thiết bị, vật tư, lưu trú, công quyền, y tế, giáo dục)
EXCLUDED_FNB_KEYWORDS = [
    # B2B & Chuỗi cung ứng
    "wholesaler", "supplier", "manufacturer", "processing company",
    "bán buôn", "ban buon", "đại lý sỉ", "dai ly si", "kho sỉ", "kho si",
    "tổng kho", "tong kho", "phân phối", "phan phoi",
    "công ty", "cong ty", "cty", "tnhh", "cổ phần", "co phan", "jsc",
    "xí nghiệp", "xi nghiep", "tổng công ty", "tong cong ty", "tập đoàn", "tap doan", "văn phòng đại diện",
    "nhà máy", "nha may",
    # Cơ quan công quyền, hành chính & Đoàn thể (Bổ sung từ bộ lọc khách sạn)
    "công an", "cong an", "cảnh sát", "canh sat",
    "ủy ban", "uy ban", "ubnd", "hội đồng nhân dân", "hdnd",
    "chi cục", "chi cuc", "tòa án", "toa an", "viện kiểm sát",
    "trụ sở", "tru so", "ban chỉ huy", "nhà văn hóa", "nha van hoa",
    "tổ dân phố", "to dan pho", "hợp tác xã", "hop tac xa", "htx",
    "trạm điện", "nghĩa trang", "nghia trang",
    # Y tế & Giáo dục (Bổ sung từ bộ lọc khách sạn)
    "bệnh viện", "benh vien", "phòng khám", "phong kham",
    "trạm y tế", "tram y te", "trung tâm y tế", "trung tam y te", "nhà thuốc", "nha thuoc", "hiệu thuốc", "hieu thuoc",
    "trường học", "truong hoc", "nhà trường", "nha truong", "mầm non", "mam non", "tiểu học", "tieu hoc",
    "thcs", "thpt", "đại học", "dai hoc", "cao đẳng", "cao dang", "học viện", "hoc vien",
    "giáo dục", "giao duc",
    # Tài chính, Bưu điện, Dịch vụ cá nhân, Xe cộ & Giặt là (Bổ sung từ bộ lọc khách sạn)
    "ngân hàng", "ngan hang", "bưu điện", "buu dien", "cầm đồ", "cam do",
    "garage", "sửa xe", "sua xe", "rửa xe", "rua xe",
    "cắt tóc", "cat toc", "barber", "hair salon", "tiệm tóc", "tiem toc",
    "tiệm may", "tiem may", "giặt là", "giat la", "giặt ủi", "giat ui",
    # Trại chăn nuôi (Bổ sung từ bộ lọc khách sạn)
    "trại gà", "trại heo", "trại lợn", "trại vịt", "trại bò", "trại giống",
    # Thiết bị, Vật tư & Xưởng phi F&B
    "vật tư", "vat tu", "thiết bị bếp", "thiet bi bep", "máy chế biến", "may che bien",
    "nội thất", "noi that", "vật liệu xây dựng", "vat lieu xay dung", "sửa chữa", "sua chua",
    "nhôm kính", "nhom kinh", "cơ khí", "co khi",
    "điện máy", "dien may", "điện lạnh", "dien lanh", "điện tử", "dien tu", "điện nước", "dien nuoc",
    "thiết bị điện", "thiet bi dien", "điện thoại", "dien thoai", "điện", "dien",
    # Bất động sản, du lịch, lưu trú
    "bất động sản", "bat dong san", "du lịch", "du lich", "tourist", "tour operator",
    "khách sạn", "khach san", "hotel", "homestay", "resort", "motel", "nhà nghỉ", "nha nghi",
    # Dịch vụ khác, Game & Dịch vụ cưới hỏi phi ẩm thực (Studio, váy cưới, chụp ảnh)
    "game", "quán game", "quan game", "tiệm game", "tiem game", "phòng game", "phong game", "cầu lông", "cau long",
    "cyber game", "gaming", "game center", "quán net", "quan net", "phòng net", "phong net",
    "tiệm net", "tiem net", "quán nét", "quan nét", "quán internet",
    "karaoke", "massage", "thú cưng", "thu cung", "pet shop", "thú y", "thu y",
    "chụp ảnh", "chup anh", "studio", "áo cưới", "ao cuoi", "váy cưới", "vay cuoi", "nhiếp ảnh", "make up",
    "bia mộ", "bia mo", "khắc bia", "khac bia", "bia đá", "bia da", "bắn bia", "ban bia", "bida", "bi-a", "billiards",
    # Hồ câu cá & Dã ngoại
    "hồ câu cá", "ho cau ca", "câu cá", "cau ca",
    # Bến bãi, Nhà ga, Trạm tàu xe
    "ga tàu", "ga tau", "ga xe lửa", "ga xe lua", "bến xe", "ben xe", "trạm xe buýt", "tram xe buyt"
]

# 3. Danh mục nhạy cảm & Từ khóa cứu dữ liệu (Context-aware Rescue Rules)
AMBIGUOUS_CATEGORIES = [
    "butcher shop", "seafood market", "hotel", "5-star hotel", "event venue", "convention center"
]

STRONG_DINING_KEYWORDS = [
    "buffet", "lẩu", "lau", "nướng", "nuong", "bbq", "grill",
    "nhà hàng", "nha hang", "quán", "quan", "bistro", "ẩm thực", "am thuc",
    "restaurant", "dining", "rooftop", "bar", "tiệc cưới", "tiec cuoi", "wedding venue", "sảnh tiệc",
    "cơm tấm", "com tam", "cơm niêu", "com nieu", "quán ốc", "quan oc",
    "quán nhậu", "quan nhau", "bún đậu", "bun dau", "bún chả", "bun cha",
    "bia hơi", "bia hoi", "trà sữa", "tra sua"
]

# 4. Danh mục Category F&B hợp lệ (Whitelist)
CATEGORY_FNB_KEYWORDS = [
    # Tiệc cưới & Sự kiện ẩm thực
    "wedding venue", "banquet hall", "trung tâm tiệc cưới", "nhà hàng tiệc cưới", "tiệc cưới",
    # Nhà hàng & Ẩm thực (Mọi quốc gia & phân khúc)
    "restaurant", "nhà hàng", "nha hang", "bistro", "diner", "eatery", "canteen", "cafeteria",
    "food court", "hawker stall", "deli", "snack bar", "fast food", "takeout", "delivery",
    "vietnamese", "asian", "korean", "japanese", "chinese", "thai", "indian", "italian",
    "french", "american", "mexican", "taiwanese", "spanish", "singaporean", "western", "european",
    # Món ăn & Chuyên đề
    "seafood", "hải sản", "hai san", "barbecue", "bbq", "grill", "lẩu", "lau", "hot pot",
    "nướng", "nuong", "pho", "phở", "bún", "bun", "noodle", "mì", "rice", "cơm", "com",
    "sushi", "ramen", "udon", "dim sum", "dumpling", "steak", "pizza", "burger", "hamburger",
    "taco", "tapas", "chicken", "gà", "ga", "duck", "vịt", "vit", "fish", "cá", "ca",
    "porridge", "cháo", "chao", "tofu", "đậu phụ", "yakiniku", "izakaya", "crab", "oyster",
    "vegetarian", "chay", "vegan",
    # Cafe, Trà sữa, Đồ uống, Bar, Bia
    "coffee", "cafe", "cà phê", "ca phe", "tea", "trà", "tra", "bubble tea", "milk tea",
    "juice", "sinh tố", "smoothie", "bar", "pub", "brewpub", "brewery", "brewing", "beer", "bia", "wine", "cocktail",
    "gastropub", "lounge", "beer garden", "beer hall", "tea house",
    # Bánh & Tráng miệng
    "bakery", "tiệm bánh", "tiem banh", "pastry", "cake", "dessert", "chè", "che",
    "ice cream", "kem", "gelato", "sweet", "waffle", "pancake", "donut", "ice cream shop", "dessert shop"
]

# 5. Từ khóa trong Tên địa điểm hợp lệ (Whitelist Title - Ưu tiên 2 khi Category chung chung/thiếu)
# Đã được làm giàu toàn diện từ tệp tham khảo 9000+ Nhà hàng Hà Nội
TITLE_FNB_KEYWORDS = [
    # 1. Cơm & Quán ăn bình dân, cơm văn phòng, xôi
    "cơm tấm", "com tam", "cơm niêu", "com nieu", "cơm bình dân", "com binh dan",
    "cơm gà", "com ga", "cơm rang", "com rang", "cơm thố", "com tho", "cơm văn phòng", "com van phong",
    "cơm sườn", "com suon", "cơm lam", "com lam", "bếp cơm", "bep com", "tiệm cơm", "tiem com",
    "quán cơm", "quan com", "cơm gia đình", "cơm xuất", "cơm đảo", "com dao", "cơm đĩa", "cơm hộp",
    "cơm trộn", "xôi", "xoi", "xôi xéo", "xôi gà", "xôi bắp", "xôi thịt", "xôi xíu", "quán xôi", "tiệm xôi",

    # 2. Quán Nhậu, Bia Hơi, Mồi Nhậu & Đặc sản
    "quán nhậu", "quan nhau", "nhậu", "nhau", "bia hơi", "bia hoi", "bia tươi", "bia tuoi",
    "bia cỏ", "bia co", "quán bia", "quan bia", "craft beer", "bia thủ công", "beer club", "beer",
    "bia ", " bia", "tiệm bia", "tiem bia", "vườn bia", "vuon bia", "trạm bia", "tram bia",
    "thế giới bia", "the gioi bia", "hội quán bia", "vị bia",
    "mồi nhậu", "moi nhau", "lòng lợn", "long lon", "tiết canh", "tiet canh", "lòng rán", "lòng nướng",
    "dồi sụn", "doi sun", "lòng se điếu", "nầm nướng", "nam nuong", "nầm bò", "lai rai",
    "thịt chó", "thit cho", "thịt cầy", "thit cay", "thịt trâu", "thit trau", "trâu giật", "trau giat",
    "trâu nhúng mẻ", "dê tươi", "de tuoi", "dê ré", "dê núi", "de nui", "dê chao", "lẩu dê", "nhậu đêm",

    # 3. Quán Ốc, Hải Sản & Đồ Biển
    "quán ốc", "quan oc", "ốc luộc", "oc luoc", "ốc xào", "oc xao", "ốc hương", "oc huong",
    "ốc móng tay", "ngao hấp", "ngao hap", "sò huyết", "so huyet", "hàu nướng", "hau nuong",
    "hàu phô mai", "hải sản", "hai san", "hải sản tươi sống", "vựa hải sản", "tôm nướng",
    "cua cà mau", "ghẹ hấp", "mực nướng", "bạch tuộc", "seafood", "càng ghẹ", "ốc nóng", "ốc cay", "cháo hải sản",

    # 4. Lẩu, Nướng & Hotpot, BBQ
    "lẩu nướng", "lau nuong", "lẩu", "lau", "nướng", "nuong", "bbq", "grill", "hotpot", "yakiniku",
    "lẩu ếch", "lau ech", "lẩu cua đồng", "lau cua dong", "lẩu riêu cua", "lau rieu cua",
    "lẩu bò", "lau bo", "lẩu thái", "lau thai", "lẩu gà lá é", "lẩu gà", "lẩu nấm", "lau nam",
    "lẩu dê", "lau de", "lẩu hơi", "lẩu cháo", "bò sốt hàu", "bò nhúng dấm", "nướng ngói",
    "nướng bơ", "nướng chảo", "nướng vỉa hè", "nướng than hoa", "buffet nướng", "buffet lẩu",
    "bò né", "bò tơ", "bo to", "bò tơ quán mộc", "bò tơ tây ninh", "bò tơ củ chi",

    # 5. Món Nước, Sợi Truyền Thống & Quốc Tế (Phở, Bún, Mì, Noodle, Bánh Canh, Hủ Tiếu, Cháo)
    "noodle", "noodles", "tiệm mì", "tiem mi", "quán mì", "quan mi", "mì cay", "my cay", "mì quảng",
    "mì vằn thắn", "mỳ vằn thắn", "mì trộn", "mi tron", "mì xào", "mi xao", "mì kéo", "mi keo",
    "mì gà tần", "mì vịt tiềm", "mì ramen", "ramen", "udon", "soba", "pasta", "spaghetti",
    "phở", "pho", "phở bò", "phở gà", "phở cuốn", "phở xào", "phở tái lăn", "phở sốt vang", "phở bát đá",
    "phở lý quốc sư", "phở thìn", "bún", "bun", "bún chả", "bun cha", "bún đậu", "bun dau", "mắm tôm", "mam tom",
    "bún cá", "bun ca", "bún riêu", "bun rieu", "bún bò huế", "bun bo hue", "bún bò", "bun bo",
    "bún hải sản", "bún ốc", "bun oc", "bún ngan", "bun ngan", "ngan cháy tỏi", "bún vịt", "bún thang", "bún mọc",
    "bún cá cay", "bún đậu mẹt", "bánh cuốn", "banh cuon", "bánh đa cua", "banh da cua", "bánh canh", "banh canh",
    "bánh canh ghẹ", "hủ tiếu", "hu tieu", "sủi cảo", "sui cao", "dimsum", "dim sum", "cháo lòng", "cháo sườn",
    "cháo ếch", "cháo trai", "cháo gà", "cháo vịt", "bánh mì chảo", "bánh mì cay", "bánh xèo", "banh xeo", "bánh tôm",

    # 6. Trà Sữa, Cafe, Trà Chanh, Tea & Đồ Uống
    "tea", "milk tea", "bubble tea", "boba", "matcha", "tiệm trà", "tiem tra", "quán trà", "quan tra",
    "trà sữa", "tra sua", "trà chanh", "tra chanh", "trà tắc", "tra tac", "trà đào", "tra dao",
    "trà mãng cầu", "trà hoa quả", "trà trái cây", "trà ô long", "nước mía", "dừa dầm", "nước dừa",
    "cà phê", "ca phe", "cafe", "coffee", "cà phê muối", "ca phe muoi", "cà phê trứng", "ca phe trung",
    "cà phê cốt dừa", "bạc xỉu", "bac xiu", "cafe cóc", "espresso", "latte", "cappuccino", "cold brew",
    "nước ép", "nuoc ep", "sinh tố", "sinh to", "juice", "smoothie",

    # 7. Bánh Ngọt, Kem, Chè & Tráng Miệng
    "tiệm bánh", "tiem banh", "bánh ngọt", "bakery", "pastry", "bánh sinh nhật", "bánh kem",
    "quán chè", "quan che", "tiệm chè", "chè ", "che ", "chè bưởi", "chè sầu", "chè thái", "chè khúc bạch", "tào phớ", "tao pho",
    "sữa chua trân châu", "sua chua tran chau", "sữa chua dẻo", "tiệm kem", "tiem kem", "kem bơ", "kem dừa",
    "kem xôi", "ice cream", "gelato", "bingsu",

    # 8. Đồ Ăn Vặt & Món Đường Phố
    "ăn vặt", "an vat", "nem nướng", "nem nuong", "nem chua rán", "nem chua ran", "nem lụi",
    "chân gà sả ớt", "chân gà nướng", "chân gà sốt thái", "nộm bò khô", "cút lộn xào me",
    "bánh tráng nướng", "bánh tráng trộn", "bánh tráng cuộn", "phô mai que", "xiên que", "xiên bẩn",
    "bánh mì", "banh mi", "bánh bao", "bánh gối", "bánh rán",

    # 9. Chuyên Đề Gà, Vịt, Thịt & Đặc Sản
    "gà tươi", "ga tuoi", "gà ta", "gà đồi", "gà nướng lu", "gà tần", "gà ủ muối", "gà rán", "gà mẹt",
    "chicken", "gà không lối thoát", "cơm gà xối mỡ", "vịt ", "vit ", "vịt cỏ", "vit co", "vịt quay", "vit quay",
    "vịt nướng", "vịt om sấu", "quán vịt", "tiệm vịt", "heo quay", "thịt nướng", "chả cá lã vọng",
    "chả cá", "cha ca", "chả mực", "lợn mán", "thắng cố", "cá tầm", "cá hồi", "cá chép giòn",

    # 10. Đồ Chay & Thực Dưỡng
    "chay", "quán chay", "quan chay", "cơm chay", "com chay", "lẩu chay", "lau chay", "buffet chay",
    "chay dưỡng sinh", "chay thực dưỡng", "tâm chay", "chay an lạc", "ẩm thực chay", "vegetarian", "vegan",

    # 11. Chuỗi & Thương hiệu F&B nổi tiếng từ file tham khảo
    "chang hi", "gogi", "kichi", "manwah", "haidilao", "dookki", "jollibee", "lotteria", "kfc", "texas chicken",
    "mcdonald", "sumo bbq", "king bbq", "hotpot story", "meat plus", "thai express", "pizza company",
    "pizza hut", "domino", "marukame", "daruma", "isushi", "yakimono", "kpub", "buk buk", "koi thé",
    "gong cha", "tocotoco", "ding tea", "phúc long", "highlands", "starbucks", "the coffee house",

    # 12. Ẩm thực Châu Á & Quốc tế
    "kimbap", "gimbap", "tokbokki", "tobokki", "tteokbokki", "samgyetang", "bibimbap", "bulgogi",
    "sushi", "sashimi", "dimsum", "dim sum", "há cảo", "sủi cảo", "taco", "tapas", "pizza",
    "burger", "hamburger", "steak", "bít tết",

    # 13. Tiệc Cưới & Sự Kiện Ẩm Thực
    "tiệc cưới", "tiec cuoi", "wedding venue", "wedding restaurant", "trung tâm tiệc cưới", "trung tam tiec cuoi",
    "nhà hàng tiệc cưới", "nha hang tiec cuoi", "trung tâm hội nghị tiệc cưới", "sảnh tiệc", "sanh tiec",

    # 14. Loại hình chung & Quốc tế
    "nhà hàng", "nha hang", "quán ăn", "quan an", "quán", "quan", "tiệm ăn", "tiem an",
    "ẩm thực", "am thuc", "bếp", "bep", "buffet", "búp phê", "bistro", "restaurant", "dining", "eatery"
]


def is_restaurant(title, category):
    """
    Bộ lọc F&B toàn diện (Nhà hàng, Quán ăn, Đồ uống, Cafe, Bánh, Mô hình ngách):
    1. Kiểm tra Category rác / Blacklist B2B / Phi F&B
    2. Kiểm tra Blacklist từ khóa cấm trong Tên và Category (loại trừ B2B, vật tư, máy móc...)
    3. Áp dụng quy tắc ngoại lệ: Cứu các quán có Category nghi vấn (như Butcher shop / Hotel)
       nếu Tên quán chứa từ khóa ăn uống rõ ràng (như Kong Buffet, Lẩu Nướng...)
    4. Mức ưu tiên 1: Chấp nhận nếu Category thuộc Whitelist F&B hợp lệ
    5. Mức ưu tiên 2: Chấp nhận nếu Tên quán (Title) chứa từ khóa F&B hợp lệ
    """
    if not title:
        return False

    title_clean = title.strip()

    # Chuẩn hóa nháy đơn (curly quotes / typographic apostrophes) về dấu nháy đơn ASCII chuẩn '
    title_lower = re.sub(r"[\u2018\u2019\u201a\u201b\u00b4\`]", "'", title_clean.lower())
    title_lower = re.sub(r'[\u201c\u201d\u201e\u201f]', '"', title_lower)

    cat_raw = (category or "").strip()
    cat_lower = re.sub(r"[\u2018\u2019\u201a\u201b\u00b4\`]", "'", cat_raw.lower())
    cat_lower = re.sub(r'[\u201c\u201d\u201e\u201f]', '"', cat_lower)


    # 1. Loại bỏ các tiêu đề rác hoặc quá ngắn
    if len(title_clean) <= 2 or title_lower in ["n/a", "add website", "google maps", "xem thêm"]:
        return False

    # 2. Xử lý ngoại lệ cho các Category nhạy cảm (Butcher shop, Hotel, Seafood market...)
    is_ambiguous = any(ac in cat_lower for ac in AMBIGUOUS_CATEGORIES)
    has_strong_dining = any(sk in title_lower for sk in STRONG_DINING_KEYWORDS)

    if is_ambiguous:
        if has_strong_dining:
            return True
        else:
            return False

    # 3. Kiểm tra danh mục bị cấm (B2B, Wholesaler, Nhà sản xuất, Phi F&B)
    if cat_lower == "store":
        return False

    for ex_cat in EXCLUDE_FNB_CATEGORIES:
        if ex_cat in cat_lower:
            return False

    # 4. Kiểm tra từ khóa cấm trong Title hoặc Category
    for ex_kw in EXCLUDED_FNB_KEYWORDS:
        if ex_kw in title_lower or ex_kw in cat_lower:
            # Ngoại lệ an toàn: không loại trừ chuỗi Marugame Udon nổi tiếng nếu dính từ cấm "game"
            if ex_kw == "game" and "marugame" in title_lower:
                continue
            # Ngoại lệ an toàn: không loại trừ phố Điện Biên Phủ, Cột Điện Quán, Bốt Điện Quán, Cầu Diễn nếu dính từ cấm "điện"
            if ex_kw in ["điện", "dien"] and any(safe in title_lower for safe in ["điện biên phủ", "dien bien phu", "cột điện", "cot dien", "bốt điện", "bot dien", "cầu diễn", "cau dien"]):
                continue
            return False

    # 5. Mức ưu tiên 1: Kiểm tra categoryName
    if cat_lower and any(kw in cat_lower for kw in CATEGORY_FNB_KEYWORDS):
        return True

    # 6. Mức ưu tiên 2: Kiểm tra Title (Tên quán)
    if title_lower and any(kw in title_lower for kw in TITLE_FNB_KEYWORDS):
        return True

    return False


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


def scrape_google_maps_multi(queries, max_results=5000, output_file="data_restaurants.json", extra_dedupe_files=None):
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
                    if _interrupted:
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
                        p = re.sub(r'[^0-9+]', '', part.strip())
                        if p and 9 <= len(p) <= 15:
                            if p not in cleaned_phones:
                                cleaned_phones.append(p)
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
    Xây dựng danh sách query tìm kiếm ẩm thực & nhà hàng cho toàn bộ:
    1. Tỉnh Khánh Hòa: TP. Nha Trang, TP. Cam Ranh, TX. Ninh Hòa, H. Cam Lâm, H. Diên Khánh,
       H. Vạn Ninh, H. Khánh Vĩnh, H. Khánh Sơn, H. đảo Trường Sa.
    2. Tỉnh Ninh Thuận: TP. Phan Rang – Tháp Chàm, H. Ninh Hải, H. Ninh Phước, H. Ninh Sơn,
       H. Thuận Nam, H. Thuận Bắc, H. Bác Ái.
    Tất cả các query đều được neo địa lý bằng 'Khánh Hòa', 'Nha Trang', 'Ninh Thuận', 'Phan Rang' để tránh nhảy map.
    exclude_areas: tập hợp tên khu vực muốn BỎ QUA.
    """
    exclude_areas = set(exclude_areas or [])

    # ==================== 1. KHU VỰC TỈNH KHÁNH HÒA ====================
    khanhhoa_areas = [
        # --- Địa danh du lịch, vịnh đảo & biểu tượng nổi tiếng Khánh Hòa ---
        "Khánh Hòa", "Tỉnh Khánh Hòa", "Nha Trang", "TP Nha Trang Khánh Hòa", "Thành phố Nha Trang",
        "Bãi Dài Cam Ranh Khánh Hòa", "Bán đảo Cam Ranh Khánh Hòa", "Vinpearl Nha Trang",
        "Vịnh Ninh Vân Khánh Hòa", "Đảo Hòn Tre Nha Trang", "Đảo Hòn Mun Nha Trang",
        "Đảo Bình Ba Cam Ranh", "Đảo Bình Hưng Cam Ranh", "Bình Lập Cam Ranh",
        "Tháp Bà Ponagar Nha Trang", "Chợ Đầm Nha Trang", "Hòn Chồng Nha Trang",
        "Biển Dốc Lết Ninh Hòa", "Vịnh Vân Phong Khánh Hòa", "Mũi Đôi Vạn Ninh", "Sân bay Cam Ranh",

        # --- Thành phố Nha Trang (tất cả 14 phường và 8 xã trước/sau sáp nhập) ---
        "phường Lộc Thọ Nha Trang", "phường Tân Lập Nha Trang", "phường Phước Tiến Nha Trang",
        "phường Phước Hòa Nha Trang", "phường Vạn Thạnh Nha Trang", "phường Vạn Thắng Nha Trang",
        "phường Xương Huân Nha Trang", "phường Phương Sài Nha Trang", "phường Phương Sơn Nha Trang",
        "phường Vĩnh Thọ Nha Trang", "phường Vĩnh Phước Nha Trang", "phường Ngọc Hiệp Nha Trang",
        "phường Phước Tân Nha Trang", "phường Phước Hải Nha Trang", "phường Vĩnh Hải Nha Trang",
        "phường Vĩnh Hòa Nha Trang", "phường Vĩnh Nguyên Nha Trang", "phường Vĩnh Trường Nha Trang",
        "xã Phước Đồng Nha Trang", "xã Vĩnh Phương Nha Trang", "xã Vĩnh Thạnh Nha Trang",
        "xã Vĩnh Trung Nha Trang", "xã Vĩnh Hiệp Nha Trang", "xã Vĩnh Ngọc Nha Trang",
        "xã Vĩnh Thái Nha Trang", "xã Vĩnh Lương Nha Trang",

        # --- Thành phố Cam Ranh (9 phường, 6 xã) ---
        "Thành phố Cam Ranh Khánh Hòa", "TP Cam Ranh Khánh Hòa", "Cam Ranh Khánh Hòa",
        "phường Ba Ngòi Cam Ranh Khánh Hòa", "phường Cam Linh Cam Ranh Khánh Hòa",
        "phường Cam Lộc Cam Ranh Khánh Hòa", "phường Cam Lợi Cam Ranh Khánh Hòa",
        "phường Cam Nghĩa Cam Ranh Khánh Hòa", "phường Cam Phú Cam Ranh Khánh Hòa",
        "phường Cam Phúc Nam Cam Ranh Khánh Hòa", "phường Cam Phúc Bắc Cam Ranh Khánh Hòa",
        "phường Cam Thuận Cam Ranh Khánh Hòa", "xã Cam Bình Cam Ranh Khánh Hòa",
        "xã Cam Lập Cam Ranh Khánh Hòa", "xã Cam Phước Đông Cam Ranh Khánh Hòa",
        "xã Cam Thành Nam Cam Ranh Khánh Hòa", "xã Cam Thịnh Đông Cam Ranh Khánh Hòa",
        "xã Cam Thịnh Tây Cam Ranh Khánh Hòa",

        # --- Thị xã Ninh Hòa (7 phường, 19 xã) ---
        "Thị xã Ninh Hòa Khánh Hòa", "TX Ninh Hòa Khánh Hòa", "Ninh Hòa Khánh Hòa",
        "phường Ninh Đa Ninh Hòa Khánh Hòa", "phường Ninh Diêm Ninh Hòa Khánh Hòa",
        "phường Ninh Giang Ninh Hòa Khánh Hòa", "phường Ninh Hà Ninh Hòa Khánh Hòa",
        "phường Ninh Hải Ninh Hòa Khánh Hòa", "phường Ninh Hiệp Ninh Hòa Khánh Hòa",
        "phường Ninh Thủy Ninh Hòa Khánh Hòa", "xã Ninh An Ninh Hòa Khánh Hòa",
        "xã Ninh Bình Ninh Hòa Khánh Hòa", "xã Ninh Đông Ninh Hòa Khánh Hòa",
        "xã Ninh Hưng Ninh Hòa Khánh Hòa", "xã Ninh Ích Ninh Hòa Khánh Hòa",
        "xã Ninh Lộc Ninh Hòa Khánh Hòa", "xã Ninh Phú Ninh Hòa Khánh Hòa",
        "xã Ninh Phụng Ninh Hòa Khánh Hòa", "xã Ninh Quang Ninh Hòa Khánh Hòa",
        "xã Ninh Sim Ninh Hòa Khánh Hòa", "xã Ninh Sơn Ninh Hòa Khánh Hòa",
        "xã Ninh Tân Ninh Hòa Khánh Hòa", "xã Ninh Tây Ninh Hòa Khánh Hòa",
        "xã Ninh Thân Ninh Hòa Khánh Hòa", "xã Ninh Thọ Ninh Hòa Khánh Hòa",
        "xã Ninh Thượng Ninh Hòa Khánh Hòa", "xã Ninh Trung Ninh Hòa Khánh Hòa",
        "xã Ninh Vân Ninh Hòa Khánh Hòa", "xã Ninh Xuân Ninh Hòa Khánh Hòa",

        # --- Huyện Cam Lâm (1 thị trấn, 13 xã) ---
        "Huyện Cam Lâm Khánh Hòa", "Cam Lâm Khánh Hòa",
        "thị trấn Cam Đức Cam Lâm Khánh Hòa", "xã Cam An Bắc Cam Lâm Khánh Hòa",
        "xã Cam An Nam Cam Lâm Khánh Hòa", "xã Cam Hải Đông Cam Lâm Khánh Hòa",
        "xã Cam Hải Tây Cam Lâm Khánh Hòa", "xã Cam Hiệp Bắc Cam Lâm Khánh Hòa",
        "xã Cam Hiệp Nam Cam Lâm Khánh Hòa", "xã Cam Hòa Cam Lâm Khánh Hòa",
        "xã Cam Phước Tây Cam Lâm Khánh Hòa", "xã Cam Tân Cam Lâm Khánh Hòa",
        "xã Cam Thành Bắc Cam Lâm Khánh Hòa", "xã Sơn Tân Cam Lâm Khánh Hòa",
        "xã Suối Cát Cam Lâm Khánh Hòa", "xã Suối Tân Cam Lâm Khánh Hòa",

        # --- Huyện Diên Khánh (1 thị trấn, 16 xã) ---
        "Huyện Diên Khánh Khánh Hòa", "Diên Khánh Khánh Hòa",
        "thị trấn Diên Khánh Diên Khánh Khánh Hòa", "xã Bình Lộc Diên Khánh Khánh Hòa",
        "xã Diên An Diên Khánh Khánh Hòa", "xã Diên Điền Diên Khánh Khánh Hòa",
        "xã Diên Đồng Diên Khánh Khánh Hòa", "xã Diên Hòa Diên Khánh Khánh Hòa",
        "xã Diên Lạc Diên Khánh Khánh Hòa", "xã Diên Lâm Diên Khánh Khánh Hòa",
        "xã Diên Phước Diên Khánh Khánh Hòa", "xã Diên Sơn Diên Khánh Khánh Hòa",
        "xã Diên Tân Diên Khánh Khánh Hòa", "xã Diên Thạnh Diên Khánh Khánh Hòa",
        "xã Diên Thọ Diên Khánh Khánh Hòa", "xã Diên Toàn Diên Khánh Khánh Hòa",
        "xã Diên Xuân Diên Khánh Khánh Hòa", "xã Suối Hiệp Diên Khánh Khánh Hòa",
        "xã Suối Tiên Diên Khánh Khánh Hòa",

        # --- Huyện Vạn Ninh (1 thị trấn, 12 xã) ---
        "Huyện Vạn Ninh Khánh Hòa", "Vạn Ninh Khánh Hòa",
        "thị trấn Vạn Giã Vạn Ninh Khánh Hòa", "xã Đại Lãnh Vạn Ninh Khánh Hòa",
        "xã Vạn Bình Vạn Ninh Khánh Hòa", "xã Vạn Hưng Vạn Ninh Khánh Hòa",
        "xã Vạn Khánh Vạn Ninh Khánh Hòa", "xã Vạn Long Vạn Ninh Khánh Hòa",
        "xã Vạn Lương Vạn Ninh Khánh Hòa", "xã Vạn Phú Vạn Ninh Khánh Hòa",
        "xã Vạn Phước Vạn Ninh Khánh Hòa", "xã Vạn Thắng Vạn Ninh Khánh Hòa",
        "xã Vạn Thạnh Vạn Ninh Khánh Hòa", "xã Vạn Thọ Vạn Ninh Khánh Hòa",
        "xã Xuân Sơn Vạn Ninh Khánh Hòa",

        # --- Huyện Khánh Vĩnh (1 thị trấn, 13 xã) ---
        "Huyện Khánh Vĩnh Khánh Hòa", "Khánh Vĩnh Khánh Hòa",
        "thị trấn Khánh Vĩnh Khánh Vĩnh Khánh Hòa", "xã Cầu Bà Khánh Vĩnh Khánh Hòa",
        "xã Giang Ly Khánh Vĩnh Khánh Hòa", "xã Khánh Bình Khánh Vĩnh Khánh Hòa",
        "xã Khánh Đông Khánh Vĩnh Khánh Hòa", "xã Khánh Hiệp Khánh Vĩnh Khánh Hòa",
        "xã Khánh Nam Khánh Vĩnh Khánh Hòa", "xã Khánh Phú Khánh Vĩnh Khánh Hòa",
        "xã Khánh Thành Khánh Vĩnh Khánh Hòa", "xã Khánh Thượng Khánh Vĩnh Khánh Hòa",
        "xã Khánh Trung Khánh Vĩnh Khánh Hòa", "xã Liên Sang Khánh Vĩnh Khánh Hòa",
        "xã Sơn Thái Khánh Vĩnh Khánh Hòa", "xã Sông Cầu Khánh Vĩnh Khánh Hòa",

        # --- Huyện Khánh Sơn (1 thị trấn, 7 xã) ---
        "Huyện Khánh Sơn Khánh Hòa", "Khánh Sơn Khánh Hòa",
        "thị trấn Tô Hạp Khánh Sơn Khánh Hòa", "xã Ba Cụm Bắc Khánh Sơn Khánh Hòa",
        "xã Ba Cụm Nam Khánh Sơn Khánh Hòa", "xã Sơn Bình Khánh Sơn Khánh Hòa",
        "xã Sơn Hiệp Khánh Sơn Khánh Hòa", "xã Sơn Lâm Khánh Sơn Khánh Hòa",
        "xã Sơn Trung Khánh Sơn Khánh Hòa", "xã Thành Sơn Khánh Sơn Khánh Hòa",

        # --- Huyện đảo Trường Sa ---
        "Huyện đảo Trường Sa Khánh Hòa", "thị trấn Trường Sa Khánh Hòa"
    ]

    # ==================== 2. KHU VỰC TỈNH NINH THUẬN ====================
    ninhthuan_areas = [
        # --- Địa danh tổng quan, vịnh biển & di tích nổi tiếng Ninh Thuận ---
        "Ninh Thuận", "Tỉnh Ninh Thuận", "Phan Rang", "TP Phan Rang Tháp Chàm Ninh Thuận",
        "Vịnh Vĩnh Hy Ninh Thuận", "Hang Rái Ninh Thuận", "Biển Ninh Chữ Ninh Thuận",
        "Biển Cà Ná Ninh Thuận", "Biển Bình Tiên Ninh Thuận", "Tháp Po Klong Garai Ninh Thuận",
        "Đồi cát Nam Cương Ninh Thuận", "Mũi Dinh Ninh Thuận", "Vườn quốc gia Núi Chúa Ninh Thuận",
        "Vườn nho Ba Mọi Ninh Thuận", "Làng gốm Bàu Trúc Ninh Thuận",

        # --- Thành phố Phan Rang – Tháp Chàm (12 phường, 1 xã) ---
        "Thành phố Phan Rang Tháp Chàm Ninh Thuận", "Phan Rang Tháp Chàm Ninh Thuận",
        "phường Bảo An Phan Rang Ninh Thuận", "phường Đài Sơn Phan Rang Ninh Thuận",
        "phường Đạo Long Phan Rang Ninh Thuận", "phường Đô Vinh Phan Rang Ninh Thuận",
        "phường Đông Hải Phan Rang Ninh Thuận", "phường Kinh Dinh Phan Rang Ninh Thuận",
        "phường Mỹ Bình Phan Rang Ninh Thuận", "phường Mỹ Đông Phan Rang Ninh Thuận",
        "phường Mỹ Hải Phan Rang Ninh Thuận", "phường Mỹ Hương Phan Rang Ninh Thuận",
        "phường Phủ Hà Phan Rang Ninh Thuận", "phường Phước Mỹ Phan Rang Ninh Thuận",
        "phường Tấn Tài Phan Rang Ninh Thuận", "phường Thanh Sơn Phan Rang Ninh Thuận",
        "xã Thành Hải Phan Rang Ninh Thuận",

        # --- Huyện Ninh Hải (1 thị trấn, 8 xã) ---
        "Huyện Ninh Hải Ninh Thuận", "Ninh Hải Ninh Thuận",
        "thị trấn Khánh Hải Ninh Hải Ninh Thuận", "xã Hộ Hải Ninh Hải Ninh Thuận",
        "xã Nhơn Hải Ninh Hải Ninh Thuận", "xã Phương Hải Ninh Hải Ninh Thuận",
        "xã Tân Hải Ninh Hải Ninh Thuận", "xã Thanh Hải Ninh Hải Ninh Thuận",
        "xã Tri Hải Ninh Hải Ninh Thuận", "xã Vĩnh Hải Ninh Hải Ninh Thuận",
        "xã Xuân Hải Ninh Hải Ninh Thuận",

        # --- Huyện Ninh Phước (1 thị trấn, 8 xã) ---
        "Huyện Ninh Phước Ninh Thuận", "Ninh Phước Ninh Thuận",
        "thị trấn Phước Dân Ninh Phước Ninh Thuận", "xã An Hải Ninh Phước Ninh Thuận",
        "xã Phước Hải Ninh Phước Ninh Thuận", "xã Phước Hậu Ninh Phước Ninh Thuận",
        "xã Phước Hữu Ninh Phước Ninh Thuận", "xã Phước Nam Ninh Phước Ninh Thuận",
        "xã Phước Sơn Ninh Phước Ninh Thuận", "xã Phước Thái Ninh Phước Ninh Thuận",
        "xã Phước Thuận Ninh Phước Ninh Thuận", "xã Phước Vinh Ninh Phước Ninh Thuận",

        # --- Huyện Ninh Sơn (1 thị trấn, 7 xã) ---
        "Huyện Ninh Sơn Ninh Thuận", "Ninh Sơn Ninh Thuận",
        "thị trấn Tân Sơn Ninh Sơn Ninh Thuận", "xã Hòa Sơn Ninh Sơn Ninh Thuận",
        "xã Lâm Sơn Ninh Sơn Ninh Thuận", "xã Lương Sơn Ninh Sơn Ninh Thuận",
        "xã Ma Nới Ninh Sơn Ninh Thuận", "xã Mỹ Sơn Ninh Sơn Ninh Thuận",
        "xã Nhơn Sơn Ninh Sơn Ninh Thuận", "xã Quảng Sơn Ninh Sơn Ninh Thuận",

        # --- Huyện Thuận Nam (8 xã) ---
        "Huyện Thuận Nam Ninh Thuận", "Thuận Nam Ninh Thuận",
        "xã Cà Ná Thuận Nam Ninh Thuận", "xã Phước Diêm Thuận Nam Ninh Thuận",
        "xã Phước Dinh Thuận Nam Ninh Thuận", "xã Phước Hà Thuận Nam Ninh Thuận",
        "xã Phước Minh Thuận Nam Ninh Thuận", "xã Phước Nam Thuận Nam Ninh Thuận",
        "xã Phước Ninh Thuận Nam Ninh Thuận", "xã Phước Chiến Thuận Nam Ninh Thuận",

        # --- Huyện Thuận Bắc (6 xã) ---
        "Huyện Thuận Bắc Ninh Thuận", "Thuận Bắc Ninh Thuận",
        "xã Bắc Phong Thuận Bắc Ninh Thuận", "xã Bắc Sơn Thuận Bắc Ninh Thuận",
        "xã Công Hải Thuận Bắc Ninh Thuận", "xã Lợi Hải Thuận Bắc Ninh Thuận",
        "xã Phước Chiến Thuận Bắc Ninh Thuận", "xã Phước Kháng Thuận Bắc Ninh Thuận",

        # --- Huyện Bác Ái (9 xã) ---
        "Huyện Bác Ái Ninh Thuận", "Bác Ái Ninh Thuận",
        "xã Phước Bình Bác Ái Ninh Thuận", "xã Phước Chính Bác Ái Ninh Thuận",
        "xã Phước Đại Bác Ái Ninh Thuận", "xã Phước Hòa Bác Ái Ninh Thuận",
        "xã Phước Tân Bác Ái Ninh Thuận", "xã Phước Thắng Bác Ái Ninh Thuận",
        "xã Phước Thành Bác Ái Ninh Thuận", "xã Phước Tiến Bác Ái Ninh Thuận",
        "xã Phước Trung Bác Ái Ninh Thuận"
    ]

    queries = []

    # Danh sách tổng hợp toàn bộ địa bàn Khánh Hòa & Ninh Thuận
    fnb_target_areas = khanhhoa_areas + ninhthuan_areas

    # Mở rộng toàn diện 35 phân khúc từ khóa F&B (Đặc sản biển, Truyền thống, Fast Food & Món Âu)
    for area in fnb_target_areas:
        if area not in exclude_areas:
            queries.extend([
                # 1. Ẩm thực truyền thống, quán nhậu & gia đình
                f"nhà hàng {area}",
                f"quán ăn {area}",
                f"quán cơm {area}",
                f"quán nhậu {area}",
                f"quán bia {area}",
                f"quán bia hơi {area}",
                f"quán ốc {area}",
                f"quán lẩu nướng {area}",
                f"quán bún phở {area}",
                f"quán bún chả cá {area}",
                f"quán nem nướng {area}",
                f"quán bánh xèo {area}",
                f"quán bánh căn {area}",
                # 2. Đặc sản biển & Ăn uống giải trí
                f"nhà hàng hải sản {area}",
                f"quán hải sản {area}",
                f"hải sản bờ kè {area}",
                f"quán trà sữa {area}",
                f"quán cafe {area}",
                f"quán ăn vặt {area}",
                f"nhà hàng chay {area}",
                f"trung tâm tiệc cưới {area}",
                f"nhà hàng tiệc cưới {area}",
                f"restaurant {area}",
                f"buffet {area}",
                # 3. Thức ăn nhanh (Fast Food & QSR)
                f"pizza {area}",
                f"burger {area}",
                f"gà rán {area}",
                f"fast food {area}",
                f"tiệm bánh mì {area}",
                # 4. Món Âu (Western Cuisine & Bistro cho khách du lịch quốc tế)
                f"steak {area}",
                f"bít tết {area}",
                f"nhà hàng ý {area}",
                f"món âu {area}",
                f"western restaurant {area}",
                f"bistro {area}",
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
    for arg in sys.argv[1:]:
        if arg.startswith("--profile-dir="):
            AUTH_PROFILE_PATH = arg.split("=", 1)[1].strip('"').strip("'")

    if pos_args:
        output_filename = pos_args[0]
        queries_file = pos_args[1] if len(pos_args) > 1 else None
        extra_dedupe_files = pos_args[2].split(",") if len(pos_args) > 2 else []
        max_results_arg = int(pos_args[3]) if len(pos_args) > 3 and pos_args[3].isdigit() else 5000
        if len(pos_args) > 4 and not AUTH_PROFILE_PATH:
            AUTH_PROFILE_PATH = pos_args[4]

        if queries_file and os.path.exists(queries_file):
            with open(queries_file, "r", encoding="utf-8") as f:
                search_queries = json.load(f)
            print(f"[*] Đã nạp {len(search_queries)} query từ '{queries_file}'.")
        else:
            print(f"[!] Không tìm thấy file query '{queries_file}', dùng toàn bộ query mặc định.")
            search_queries = build_full_query_list()
    else:
        output_filename = "data_restaurants.json"
        extra_dedupe_files = []
        max_results_arg = 5000
        search_queries = build_full_query_list()

    scrape_google_maps_multi(
        search_queries,
        max_results=max_results_arg,
        output_file=output_filename,
        extra_dedupe_files=extra_dedupe_files
    )
