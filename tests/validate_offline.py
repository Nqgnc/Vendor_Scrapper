"""Validate the actual CLI and worker subprocess in a fresh directory with offline Chromium."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp) / "project"
    outside = Path(tmp) / "different-cwd"
    d.mkdir()
    outside.mkdir()
    for name in ("restaurant", "tools", "config"):
        shutil.copytree(ROOT/name, d/name, ignore=shutil.ignore_patterns("__pycache__"))
    for directory in ("data", "runtime/Flag_Worker", "runtime/crawl_data", "runtime/links_workers"):
        (d/directory).mkdir(parents=True)

    for name in ('run.py','map_scraper_restaurant.py','export_excel.py','thong_ke.py','login_account.py','map_scraper_hanoi_spa.py','email_harvester_v3.py'):
        shutil.copy2(ROOT/name,d/name)
    shutil.copy2(ROOT/'tests/fixtures/offline_browser.py', d/'sitecustomize.py')
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=str(d), FIXTURE_REQUESTS=str(d/'fixture_requests.log'),
               PLAYWRIGHT_BROWSERS_PATH='/workspace/.vendor-scrapper/browsers')
    def cli(*args, ok=True, cwd=outside):
        cmd=list(args)
        if cmd[0].endswith(".py"):
            cmd[0]=str(d/cmd[0])
        res=subprocess.run([sys.executable,*cmd],cwd=cwd,env=env,capture_output=True,text=True,timeout=75)
        print('CMD',args,'EXIT',res.returncode,flush=True)
        if ok:
            assert res.returncode==0, res.stderr+res.stdout
        else:
            assert res.returncode!=0
        return res.stdout+res.stderr
    for args in (['run.py','--hotel'], ['run.py','--type=hotel','--restaurant'],['run.py','--type','hotel','--type','restaurant'],['run.py','--harvest','--restaurant'],['export_excel.py','hotel'],['map_scraper_hanoi_spa.py'],['email_harvester_v3.py']):
        assert 'ngừng hỗ trợ' in cli(*args,ok=False)
    cli('run.py','--scrape',ok=False)
    assert not list((d/'runtime/Flag_Worker').iterdir())
    (d/'links_workers').mkdir()
    assert 'đường dẫn cũ' in cli('run.py','--restaurant','--no-auth',ok=False)
    (d/'links_workers').rmdir()
    (d/'runtime/Flag_Worker').rename(d/'runtime/flags_saved')
    assert 'Thiếu thư mục' in cli('run.py','--restaurant','--no-auth',ok=False)
    assert not (d/'runtime/Flag_Worker').exists()
    (d/'runtime/flags_saved').rename(d/'runtime/Flag_Worker')
    cli('run.py','--help')
    cli('-c','import run, restaurant.maps_scraper, map_scraper_restaurant, tools.thong_ke, tools.export_excel, tools.login_account')
    args=['--workers','1','--no-auth','--max-results','1']
    first=cli('run.py','--scrape','--restaurant',*args,cwd=d)
    print(first)
    master=d/'data/data_restaurants.json'
    items=json.loads(master.read_text())
    expected={'stt':1,'title':'Nhà hàng Test','cuisineType':'Restaurant','address':'Địa chỉ thử','phone':'0912345678','url':items[0]['url'],'website':'https://fixture.invalid/','totalScore':'','email':'','source':'','instagram':'','facebook':''}
    assert items==[expected] and 'query_place_id=TEST01' in items[0]['url']
    checkpoint=json.loads(next((d/'runtime/Flag_Worker').glob('*.json')).read_text())
    assert checkpoint['current_step']=='completed'
    assert len(json.loads(next((d/'runtime/links_workers').glob('*.json')).read_text()))==1
    assert json.loads(next((d/'runtime/crawl_data').glob('*.merged')).read_text())==items
    urls=(d/'fixture_requests.log').read_text().splitlines()
    assert len(urls)==2 and all(u.startswith('https://www.google.com/maps/') for u in urls)
    cli('run.py','--type','restaurant',*args)
    assert json.loads(master.read_text())==items and (d/'fixture_requests.log').read_text().splitlines()==urls
    cli('export_excel.py','restaurant')
    import openpyxl
    wb=openpyxl.load_workbook(d/'data/Danh_sach_Nha_hang.xlsx',read_only=True)
    assert wb.active.max_row==2
    wb.close()
    assert '1 links' in cli('thong_ke.py')
    assert '1 links' in cli('-m','tools.thong_ke',cwd=d)
    cli('-m','tools.export_excel','restaurant',cwd=d)
    cli('-c','from config import paths; import run, thong_ke, export_excel, login_account; '
        'assert paths.output_path("data_restaurants.json")==str(paths.MASTER); '
        'assert paths.output_path("crawl_data/w1.json")==str(paths.WORKERS/"w1.json"); '
        'assert callable(run.merge_scraper_results) and callable(export_excel.export_json_to_excel)')
    assert not list(outside.iterdir())
    print('PASS: CLI retirement, imports, real subprocess + offline Chromium, two routed documents, 12 fields, merge/resume, Excel and statistics.')
