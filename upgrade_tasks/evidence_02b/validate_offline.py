"""Validate the actual CLI and worker subprocess in a fresh directory with offline Chromium."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HOOK = """
from playwright.sync_api import BrowserContext, Page
import json
from pathlib import Path
from urllib.parse import urlsplit
original = Page.goto
def offline_goto(page, url, **kwargs):
    if not hasattr(page, '_fixture_ready'):
        page.context.set_offline(True)
        def serve(route):
            url = route.request.url
            Path('fixture_requests.log').open('a').write(url+'\\n')
            if urlsplit(url).hostname != 'www.google.com':
                route.abort()
                return
            if '/maps/place/' in url:
                html = '''<h1>Nhà hàng Test</h1><button jsaction="pane.rating.category">Restaurant</button>
                <button data-item-id="address">Địa chỉ thử</button><button data-item-id="phone">0912345678</button>
                <a data-item-id="authority" href="https://fixture.invalid/">Website</a>
                <div role="img" aria-label="4.5 stars"></div>'''
            else:
                html = '<div role="feed"><a href="https://www.google.com/maps/place/Test/?query_place_id=TEST01">Test</a></div>'
            route.fulfill(body=html, content_type='text/html; charset=utf-8')
        page.route('**/*',serve)
        page._fixture_ready=True
    return original(page,url,**kwargs)
Page.goto = offline_goto
"""
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    for name in ('run.py','map_scraper_restaurant.py','export_excel.py','thong_ke.py','login_account.py','map_scraper_hanoi_spa.py','email_harvester_v3.py'):
        shutil.copy2(ROOT/name,d/name)
    (d/'sitecustomize.py').write_text(HOOK)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=tmp,
               PLAYWRIGHT_BROWSERS_PATH='/workspace/.vendor-scrapper/browsers')
    def cli(*args, ok=True):
        res=subprocess.run([sys.executable,*args],cwd=d,env=env,capture_output=True,text=True,timeout=75)
        print('CMD',args,'EXIT',res.returncode,flush=True)
        if ok:
            assert res.returncode==0, res.stderr+res.stdout
        else:
            assert res.returncode!=0
        return res.stdout+res.stderr
    for args in (['run.py','--hotel'], ['run.py','--type=hotel','--restaurant'],['run.py','--type','hotel','--type','restaurant'],['run.py','--harvest','--restaurant'],['export_excel.py','hotel'],['map_scraper_hanoi_spa.py'],['email_harvester_v3.py']):
        assert 'ngừng hỗ trợ' in cli(*args,ok=False)
    cli('run.py','--scrape',ok=False)
    assert not (d/'crawl_data').exists()
    cli('run.py','--help')
    cli('-c','import run, map_scraper_restaurant, thong_ke, export_excel, login_account')
    args=['--workers','1','--no-auth','--max-results','1']
    first=cli('run.py','--scrape','--restaurant',*args)
    print(first)
    master=d/'data_restaurants.json'
    items=json.loads(master.read_text())
    expected={'stt':1,'title':'Nhà hàng Test','cuisineType':'Restaurant','address':'Địa chỉ thử','phone':'0912345678','url':items[0]['url'],'website':'https://fixture.invalid/','totalScore':'','email':'','source':'','instagram':'','facebook':''}
    assert items==[expected] and 'query_place_id=TEST01' in items[0]['url']
    checkpoint=json.loads(next((d/'Flag_Worker').glob('*.json')).read_text())
    assert checkpoint['current_step']=='completed'
    assert len(json.loads(next((d/'links_workers').glob('*.json')).read_text()))==1
    assert json.loads(next((d/'crawl_data').glob('*.merged')).read_text())==items
    urls=(d/'fixture_requests.log').read_text().splitlines()
    assert len(urls)==2 and all(u.startswith('https://www.google.com/maps/') for u in urls)
    cli('run.py','--type','restaurant',*args)
    assert json.loads(master.read_text())==items and (d/'fixture_requests.log').read_text().splitlines()==urls
    cli('export_excel.py','restaurant')
    import openpyxl
    wb=openpyxl.load_workbook(d/'Danh_sach_Nha_hang.xlsx',read_only=True)
    assert wb.active.max_row==2
    wb.close()
    assert '1 links' in cli('thong_ke.py')
    print('PASS: CLI retirement, imports, real subprocess + offline Chromium, two routed documents, 12 fields, merge/resume, Excel and statistics.')
