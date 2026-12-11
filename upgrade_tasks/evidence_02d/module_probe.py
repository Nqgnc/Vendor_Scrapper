import hashlib, importlib.util, json
from pathlib import Path
from playwright.sync_api import sync_playwright
import map_scraper_restaurant as m

def hash_list(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
q=m.build_full_query_list()
out=dict(query=[len(q),len(set(q)),hash_list(q)],excluded=hash_list(m.build_full_query_list(['Khánh Hòa'])))
out['sector']=[m.is_restaurant(t,c) for t,c in [('NH An',''),('An','Restaurant'),('Bếp Mây','Restaurant'),('Hotel An','Hotel'),('Kong Buffet','Hotel'),('Vịnh Vân Phong','Bay'),('Ốc Mai',''),('Cơm Mai','')]]
urls=['','https://maps.test/a?query_place_id=AAA','https://maps.test/a?place_id=BBB','https://maps.test/place/Test/data=!1s0x123:0x456','https://maps.test/maps/?cid=101','https://maps.test/maps/?cid=202','https://maps.test/maps/place/Foo/@10.1,11.1,16z']
out['keys']=[m.extract_unique_key(u) for u in urls]
out['helpers']=[m.clean_text(' A\nB\ue000'),m.extract_title_from_url('https://maps.test/maps/place/C%C6%A1m+Mai/'),m.extract_place_id(urls[1])]
with sync_playwright() as p:
 b=p.chromium.launch(); pg=b.new_page();pg.context.set_offline(True);out['browser']=b.version
 out['categories']=[]
 for html in ['<button jsaction="pane.rating.category">Vietnamese restaurant</button>','<h1>Test</h1><span>Vietnamese restaurant</span>','<button jsaction="pane.rating.category">4.4</button>']:
  pg.set_content(html);out['categories'].append(m.extract_category(pg))
 b.close()
print(json.dumps(out,ensure_ascii=False))
