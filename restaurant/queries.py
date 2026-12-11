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
