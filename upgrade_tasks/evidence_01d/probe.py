"""Run once from a fresh evidence directory with the project's venv and browser cache."""
import inspect
import json
import os
import platform
import re
import sys
import time
from importlib.metadata import version
from pathlib import Path
from urllib.parse import unquote_plus, urlsplit

from playwright.sync_api import Page

sys.path.insert(0, '/workspace/Vendor_Scrapper')
import map_scraper_restaurant as m

if Path('events.jsonl').exists():
    raise SystemExit('Use a fresh working directory')
start = time.monotonic()
def emit(event, **data):
    with open('events.jsonl', 'a') as f:
        print(json.dumps(dict(t=round(time.monotonic()-start,3), event=event, **data), ensure_ascii=False),file=f)

q = m.build_full_query_list()[-1]
Path('query.json').write_text(json.dumps([q],ensure_ascii=False))
page = None
restricted = []
details = []
phase = 'search'
class Stop(BaseException):
    pass

def guard():
    body = page.locator('body').inner_text(timeout=3000) if page.locator('body').count() else ''
    if restricted or re.search(r'unusual traffic|before you continue to Google|not a robot|bất thường từ mạng|verify you are human|access denied',body,re.I):
        emit('stop_access', signals=restricted, visible=body[:500])
        page.screenshot(path='access.png',timeout=5000)
        raise Stop('access')

def snapshot(label):
    guard()
    data=page.evaluate("""() => ({links:[...document.querySelectorAll('a[href*="/maps/place/"]')].map(a=>a.href),feed:!!document.querySelector('[role=feed]'),text:document.body.innerText.slice(-1200), cards:[...document.querySelectorAll('[role=article]')].length})""")
    emit(label, **data)
    return data

orig_goto=Page.goto
def goto(pg,url,**kw):
    global page,phase
    page=pg
    if phase=='search' and not details and not hasattr(pg,'wired'):
        pg.wired=True
        emit('runtime',python=platform.python_version(),pw=version('playwright'),chromium=pg.context.browser.version,query=q,exact=unquote_plus(url.split('/search/')[-1])==q)
        def response(r):
            host=urlsplit(r.url).hostname or ''
            if r.status in (403,429) or (r.request.is_navigation_request() and (r.status in (401,451) or '/sorry/' in r.url or host=='consent.google.com')):
                restricted.append([host,r.status])
            if r.request.is_navigation_request() or r.status>=400:
                emit('response',host=host,status=r.status,type=r.request.resource_type)
        pg.on('response',response)
        pg.on('requestfailed',lambda r: emit('network_error',host=urlsplit(r.url).hostname,error=r.failure,type=r.resource_type))
        pg.add_init_script("""new MutationObserver(()=>{if(!window.feedTime&&document.querySelector('[role=feed]'))window.feedTime=performance.now()}).observe(document,{childList:true,subtree:true})""")
    elif url not in details:
        if len(details)>=2:
            raise Stop('two details')
        details.append(url)
        phase='detail'
    if restricted: raise Stop('access')
    t=time.monotonic()
    try:
        r=orig_goto(pg,url,**kw)
    except Exception:
        if restricted: raise Stop('access')
        raise
    emit('navigation',phase=phase,status=r.status if r else None,seconds=round(time.monotonic()-t,3),url=pg.url)
    guard()
    return r
Page.goto=goto
control_done=False
def control():
    global control_done
    if control_done:return
    control_done=True
    snapshot('worker_stop')
    page.screenshot(path='search.png',timeout=5000)
    for i in range(4):
        page.wait_for_timeout(2000)
        snapshot('control_wait')
    for i in range(2):
        if not page.locator('[role=feed]').count():break
        page.locator('[role=feed]').first.evaluate('(f)=>f.scrollTo(0,f.scrollHeight)')
        page.wait_for_timeout(2000)
        snapshot('control_scroll')
    emit('feed_time',ms=page.evaluate('window.feedTime || null'))

def monitor(*args,**kw):
    print(*args,**kw,flush=True)
    msg=' '.join(map(str,args))
    loc=inspect.currentframe().f_back.f_locals
    if 'Số liên kết mới:' in msg:
        snapshot('worker_scan')
        emit('accepted',links=list(loc['place_urls']))
    if 'Đang crawl:' in msg and len(details)>=2 and loc['url'] not in details:
        m._interrupted=True
    if phase=='detail' and (re.search(r'\] #\d+:|Bỏ qua \(',msg)):
        guard()
        emit('detail_view',url=page.url,text=page.locator('body').inner_text()[:16000],fields=page.locator('button[data-item-id],a[data-item-id]').evaluate_all("(els)=>els.map(e=>[e.getAttribute('data-item-id'),e.innerText,e.getAttribute('aria-label'),e.getAttribute('href')])"))
        page.screenshot(path=f'detail-{len(details)}.png')
m.print=monitor
orig_save=m.save_worker_flag
def save(flag,path):
    if page and phase=='search' and not control_done and flag['step_1'].get('last_query_index')==0:
        control()
    return orig_save(flag,path)
m.save_worker_flag=save
try:
    m.scrape_google_maps_multi([q],100000,'crawl_data/data-scraper-restaurant-1.json')
except Stop as err:
    emit('stopped',reason=str(err))
