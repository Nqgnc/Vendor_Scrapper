"""Installed as sitecustomize in the temporary code copy only."""
import json
import os
import signal
import sys
import time
from pathlib import Path
from urllib.parse import unquote_plus,urlsplit
from playwright.sync_api import Page

sleep=time.sleep
time.sleep=lambda seconds:sleep(min(seconds,0.035))
original=Page.goto
def record(name,value):
    with (Path(os.environ['TRACE'])/name).open('a') as f:
        f.write(json.dumps(value,ensure_ascii=False)+'\n')
if Path(sys.argv[0]).name=='map_scraper_restaurant.py' and len(sys.argv)>2:
    record('workers',dict(pid=os.getpid(),queries=json.loads(Path(sys.argv[2]).read_text()),output=sys.argv[1]))
def goto(page,url,**kwargs):
    if not hasattr(page,'fixture_ready'):
        page.context.set_offline(True)
        def serve(route):
            uri=urlsplit(route.request.url)
            if uri.hostname!='www.google.com':
                record('unexpected',uri.hostname);route.abort();return
            if '/maps/search/' in uri.path:
                query=unquote_plus(uri.path.rsplit('/',1)[-1])
                html=f'<div role="feed"><a href="https://www.google.com/maps/place/{query}/?query_place_id={query}">{query}</a></div>'
                record('visits',['query',query])
            else:
                key=uri.query.split('=')[-1]
                record('visits',['detail',key])
                html=f'<h1>Nhà hàng {key}</h1><button jsaction="pane.rating.category">Restaurant</button><button data-item-id="address">Địa chỉ {key}</button><button data-item-id="phone">0912345678</button><a data-item-id="authority" href="https://fixture.invalid/">Website</a><div role="img" aria-label="4.5 stars"></div>'
            route.fulfill(content_type='text/html; charset=utf-8',body=html)
        page.route('**/*',serve);page.fixture_ready=True
    result=original(page,url,**kwargs)
    if os.environ.get('INTERRUPT') and '/maps/place/' in url:
        os.kill(os.getpid(),signal.SIGINT)
    return result
Page.goto=goto
