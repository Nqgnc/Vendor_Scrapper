import re
import unicodedata
from functools import lru_cache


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


# Detail-stage policy. The legacy boolean API remains readable by older sessions.
def _words(value):
    value = unicodedata.normalize("NFKD", (value or "").casefold().replace("đ", "d"))
    return " ".join(re.findall(r"[^\W_]+", "".join(c for c in value if not unicodedata.combining(c))))


def _terms(values):
    return frozenset(_words(v) for v in values)


_NEGATIVE_CAT = _terms(EXCLUDE_FNB_CATEGORIES) - {"add hours", "add a photo"} | _terms(
    ("furniture store", "fabric store", "linen store", "hotel supply store", "bay", "vịnh",
     "home goods store", "textile mill", "cửa hàng nội thất", "cửa hàng vải"))
_POSITIVE_CAT = _terms(("restaurant", "cafe", "bar", "pub", "coffee shop", "food court", "deli",
    "bakery", "bistro", "diner", "eatery", "canteen", "cafeteria", "ice cream shop", "noodle shop",
    "tiffin center", "tea house", "dessert shop", "quán ăn", "nhà hàng", "quán cà phê", "quán nhậu"))
_SUPPLIER = re.compile(r"\b(?:ao ghe|chan ga goi nem|noi that|cua hang vai|vai boc ghe|"
                       r"than sach nuong|than nuong khong khoi|thiet bi nha hang|restaurant supply|hotel supply|ban buon|phan phoi nguyen lieu)\b")
_DINING = re.compile(r"\b(?:nha hang|quan an|tiem an|am thuc|bun|com|oc|pho|lau|nuong|"
                     r"banh mi|banh canh|bun cha|buffet|ramen|udon|sushi|pasta|pizza|bbq|"
                     r"ca phe|coffee|bistro|restaurant|kfc|jollibee|izakaya|highlands coffee)\b")
_SERVICE = re.compile(r"\b(?:phuc vu mon an|phuc vu tai cho|serves meals|dine in restaurant)\b")


@lru_cache(maxsize=1024)
def _category(value):
    cat = _words(value)
    if cat in _NEGATIVE_CAT or cat.endswith((" furniture store"," fabric store"," supply store")):
        return "negative"
    if cat in _POSITIVE_CAT or cat.endswith((" restaurant", " noodle shop")) or cat.startswith("nha hang "):
        return "positive"
    return "other"


def classify_detail(title, category, description=""):
    """Return a three-way decision and its reproducible business reason."""
    name = _words(title)
    cat = _category(category)
    if not name or name in {"n a", "google maps", "add website"}:
        return "REVIEW_REQUIRED", "missing usable title"
    supply = _SUPPLIER.search(name)
    if (cat == "positive" and re.search(r"\b(?:dong phuc|cong nghe so|du lich)\b",name)):
        return "REVIEW_REQUIRED", "non-dining business name conflicts with dining category"
    if cat == "negative":
        return "REJECTED", "non-dining category: " + category
    if supply:
        if cat == "positive":
            return "REVIEW_REQUIRED", "supplier name conflicts with dining category"
        return "REJECTED", "supplier phrase: " + supply.group()
    if cat == "positive":
        return "ACCEPTED", "dining category: " + category
    if _words(category) in ("butcher shop", "seafood market") and not _DINING.search(name):
        return "REJECTED", "retail category and no dining evidence"
    # Accent folding must not turn a street or an oasis into a dish.
    if re.search(r"\b(?:phố|ốc đảo)\b", title.casefold()) and not _SERVICE.search(_words(description)):
        name = _words(re.sub(r"\b(?:phố|ốc đảo)\b", " ", title.casefold()))
    if (_DINING.search(name) or name.startswith("nh ") or name.endswith(" quan")
            or _SERVICE.search(_words(description))):
        return "ACCEPTED", "dining name or on-site service evidence"
    return "REVIEW_REQUIRED", "insufficient dining evidence"
