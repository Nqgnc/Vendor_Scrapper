"""Offline Maps HTML and field-level truth; expected values are independent of the reader."""
from html import escape
from urllib.parse import urlsplit,parse_qs

BASE="https://www.google.com/maps/place/"
def url(i, variant=0):
    return f"{BASE}An+{i}?cid={1000+i}&v={variant}"

def expected(i, mode="full"):
    return dict(title=f"Nhà hàng An {i}",cuisineType="Vietnamese restaurant",
                phone="" if mode=="missing" else "+84912345678 - 02812345678 - 0907654321",
                address="" if mode=="missing" else f"{i} Phố Huế",
                website="" if mode=="missing" else ["https://facebook.com/quan","https://instagram.com/quan","https://an.example/"][i%3])

def html(i,mode="full"):
    if mode=="restricted":return "<main>Limited view of Google Maps</main>"
    ref=url(i+1 if mode=="conflict" else i)
    title="Trang cũ" if mode=="stale" else f"Nhà hàng An {i}"
    category='<div class="LBgpqf"><button>Chỉ đường</button></div><span itemprop="servesCuisine">Vietnamese restaurant</span>'
    phone='<button data-item-id="phone:1">+84 (912) 345-678 - 028 1234 5678</button><a href="tel:0907654321">0907-654-321</a>'
    address=f'<address>{i} Phố Huế</address>'
    external=("https://facebook.com/quan","https://instagram.com/quan","https://an.example/")[i%3]
    website=f'<a data-item-id="authority" href="{escape(external)}">Website</a>'
    script=""
    if mode=="missing":
        phone='<button>Add phone number</button>'
        website='<button>Thêm trang web</button>'
        address='<button>Add address</button>'
    if mode=="broken":phone='<span>liên hệ theo giao diện mới</span>'
    if mode in ("late","stale"):
        script="""<script>setTimeout(()=>{document.querySelector('footer').innerHTML=PHONE;
        document.querySelector('h1').textContent=TITLE;document.querySelector('main').removeAttribute('aria-busy')},100)</script>"""
        import json
        script=script.replace("PHONE",json.dumps(phone)).replace("TITLE",json.dumps(f"Nhà hàng An {i}"))
        phone=""
    if mode=="noheading": title=""
    busy='aria-busy="true"' if mode=="stale" else ""
    return f"""<main {busy} itemscope itemtype="https://schema.org/Restaurant">
    <h1>{title}</h1><a itemprop="url" href="{escape(ref)}">Maps</a>{category}{address}{phone}{website}
    <aside><a href="tel:0999999999">0999999999</a></aside><footer></footer></main>{script}"""

def route(ctx, mode_for, visited):
    ctx.set_offline(True)
    def serve(r):
        u=urlsplit(r.request.url)
        if u.hostname!="www.google.com": raise AssertionError(u.hostname)
        i=int(parse_qs(u.query)["cid"][0])-1000
        visited.append(r.request.url)
        r.fulfill(body=html(i,mode_for(i)),content_type="text/html; charset=utf-8")
    ctx.route("**/*",serve)
