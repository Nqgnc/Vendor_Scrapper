"""Kill the real offline worker immediately before publishing each durable cursor."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
CHILD='''
import json,os,signal,sys
from pathlib import Path
from playwright.sync_api import Page
from restaurant import maps_scraper as m
orig=Page.goto
def goto(page,url,**kw):
    if not hasattr(page,'ready'):
        page.context.set_offline(True)
        def serve(route):
            url=route.request.url
            if '/maps/place/' in url:
                k=url.split('=')[-1];title='Hotel Fixture' if k=='10' else 'Nhà hàng '+k
                body=f'<h1>{title}</h1><button jsaction="pane.rating.category">{"Hotel" if k=="10" else "Restaurant"}</button>'
            else:
                body='<div role="feed">'+''.join(f'<a href="https://www.google.com/maps/place/Place{i}/?query_place_id={i}">x</a>' for i in range(1,12))+'</div>'
            route.fulfill(content_type='text/html; charset=utf-8',body=body)
        page.route('**/*',serve);page.ready=True
    return orig(page,url,**kw)
Page.goto=goto
original=m.save_worker_flag
def save(flag,path):
    stage=os.environ['STAGE']
    q=flag['step_1']['last_query_index']
    i=flag['step_2']['last_link_index']
    if (stage=='query' and q==0) or (stage=='detail' and i==9):
        os.kill(os.getpid(),signal.SIGKILL)
    original(flag,path)
m.save_worker_flag=save
m.scrape_google_maps_multi(['Fixture'],11,'crawl_data/worker1.json')
'''
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    for sub in ('restaurant','config'):shutil.copytree(ROOT/sub,root/sub)
    for sub in ('data','runtime/Flag_Worker','runtime/links_workers','runtime/crawl_data'):(root/sub).mkdir(parents=True)
    (root/'child.py').write_text(CHILD)
    for stage in ('query','detail','recover'):
        res=subprocess.run([sys.executable,'-u','child.py','--no-auth'],cwd=root,stdout=subprocess.DEVNULL,timeout=60,
                env=dict(os.environ,STAGE=stage,PYTHONDONTWRITEBYTECODE='1',PLAYWRIGHT_BROWSERS_PATH='/workspace/.vendor-scrapper/browsers'))
        flag=json.loads((root/'runtime/Flag_Worker/flag_restaurant_worker1.json').read_bytes())
        links=json.loads((root/'runtime/links_workers/links_restaurant_worker1.json').read_bytes())
        output=root/'runtime/crawl_data/worker1.json'
        rows=json.loads(output.read_bytes()) if output.exists() else []
        print(stage,res.returncode,'links',len(links),'rows',len(rows),'last query',flag['step_1']['last_query_index'],'last link',flag['step_2']['last_link_index'],flush=True)
        assert len(links)==11
        if stage=='query':assert res.returncode==-9 and flag['step_1']['last_query_index']==-1
        elif stage=='detail':assert res.returncode==-9 and len(rows)==9 and flag['step_2']['last_link_index']<9
        else:assert res.returncode==0 and len(rows)==10 and len({r['url'] for r in rows})==10 and flag['current_step']=='completed'
