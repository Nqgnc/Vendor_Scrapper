import re
from urllib.parse import parse_qsl, unquote, urlsplit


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



DETAIL_PROFILE = "restaurant-quality/1+detail/1"
QUALITY_PROFILE = "restaurant-quality/1"
_FID = re.compile(r"0x[0-9a-fA-F]{1,16}:0x[0-9a-fA-F]{1,16}")
_PID = re.compile(r"[A-Za-z0-9_-]{12,255}")


def maps_page(url):
    """Recognize supported HTTPS Maps origins and place/search routes."""
    if not isinstance(url,str):
        return None
    try:
        u = urlsplit(url)
    except ValueError:
        return None
    if u.scheme != "https" or u.netloc not in ("www.google.com", "maps.google.com"):
        return None
    if u.path.rstrip("/") not in ("/maps", "/maps/search") and not u.path.startswith("/maps/place/"):
        return None
    return u


def maps_key(url):
    """One unambiguous, typed ID on a supported Maps URL; never fall back to the slug."""
    u = maps_page(url)
    if u is None:
        return None
    keys = set()
    for name, val in parse_qsl(u.query, keep_blank_values=True):
        if name in ("place_id", "query_place_id"):
            if not _PID.fullmatch(val):
                return None
            keys.add(("pid",val))
        elif name == "cid":
            if not re.fullmatch("[0-9]{1,20}",val) or not 0 < int(val) < 2**64:
                return None
            keys.add(("cid",str(int(val))))
        elif name == "ftid":
            if not _FID.fullmatch(val):
                return None
            keys.add(("fid",val.lower()))
    if "/data=" in u.path:
        for val in re.findall(r"!1s([^!/]+)",unquote(u.path.split("/data=",1)[1])):
            if not _FID.fullmatch(val):
                return None
            keys.add(("fid",val.lower()))
    return next(iter(keys)) if len(keys)==1 else None


def operational_key(url):
    """Legacy JSON checkpoint compatibility for PID/FID; preserve CID and opaque URLs."""
    key = maps_key(url)
    if key:
        kind,value = key
        return "cid:"+value if kind=="cid" else value
    if url and re.search(r"[?&](?:cid|ftid|place_id|query_place_id)=",url):
        # Old fixtures and checkpoints also contain short opaque place IDs.
        if maps_page(url) and re.fullmatch(r"[A-Za-z0-9_-]{1,11}", extract_place_id(url) or ""):
            ids=[v for k,v in parse_qsl(urlsplit(url).query) if k in ("place_id","query_place_id","cid","ftid")]
            if len(ids)==1:
                return ids[0]
    return url or ""
