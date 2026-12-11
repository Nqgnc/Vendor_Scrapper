"""Exercise the ordinary JSON worker twice in a routed, offline Chromium."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
E=Path(__file__).resolve().parent
ROOT=E.parents[1]
with tempfile.TemporaryDirectory() as temp:
    base=Path(temp)
    for folder in ("restaurant","config"):
        shutil.copytree(ROOT/folder,base/folder,ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("data","runtime/crawl_data","runtime/Flag_Worker","runtime/links_workers"):
        (base/name).mkdir(parents=True)
    (base/"queries.json").write_text('["fixture"]')
    shutil.copyfile(ROOT/"map_scraper_restaurant.py",base/"map_scraper_restaurant.py")
    hook=(ROOT/"upgrade_tasks/evidence_02d/fixture_hook.py").read_text()
    hook=hook.replace("if '/maps/search/' in uri.path:", "if uri.path.endswith('/fixture'):")
    a=hook.index("                html=f'<div");b=hook.index("            route.fulfill",a)
    hook=hook[:a]+'''                html='<div role="feed"><a href="https://www.google.com/maps/place/Marugame+Udon">A</a><a href="https://www.google.com/maps/place/Hon+Co+Resort">B</a><a href="https://www.google.com/maps/?cid=325">C</a></div>'
                record('visits',['search',query])
            else:
                name,cat=(('Marugame Udon','') if 'Marugame' in uri.path else ('Hòn Cò Resort - Cà Ná','') if 'Resort' in uri.path else ('Áo ghế nhà hàng','Furniture store'))
                html=f'<h1>{name}</h1><button jsaction="pane.rating.category">{cat}</button>'
                record('visits',['detail',name])
'''+hook[b:]
    (base/"sitecustomize.py").write_text(hook)
    env=dict(os.environ,PYTHONPATH=str(base),TRACE=str(base),PYTHONDONTWRITEBYTECODE="1",
             PLAYWRIGHT_BROWSERS_PATH="/workspace/.vendor-scrapper/browsers")
    out=base/"runtime/crawl_data/w1.json"
    cmd=[sys.executable,str(base/"map_scraper_restaurant.py"),str(out),"queries.json","","3","--no-auth"]
    for attempt in range(2):
        res=subprocess.run(cmd,cwd=base,env=env,capture_output=True,text=True,timeout=30)
        assert res.returncode and 'REVIEW_REQUIRED' in res.stderr,(res.stdout,res.stderr)
        links=json.loads(next((base/"runtime/links_workers").glob("*.json")).read_bytes())
        flag=json.loads(next((base/"runtime/Flag_Worker").glob("*.json")).read_bytes())
        visits=(base/"visits").read_text().splitlines()
        rows=json.loads(out.read_bytes())
        assert len(links)==3 and len(visits)==4 and [v['title'] for v in rows]==["Marugame Udon"]
        assert len(flag["step_2"]["review_required"])==1 and flag["current_step"]=="review_required"
        assert not flag["step_2"]["completed"] and not Path(str(out)+".done").exists()
        print(json.dumps(dict(attempt=attempt+1,links=links,visits=visits,review=flag["step_2"]["review_required"],
                              titles=[v['title'] for v in rows]),ensure_ascii=False))
