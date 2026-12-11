"""Export a small reproducible JSON sample through the normal partition adapter."""
from pathlib import Path
import os
import sys
import tempfile
import json
E=Path(__file__).resolve().parent
ROOT=E.parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
from fixtures.detail_k import url,route,expected
from playwright.sync_api import sync_playwright
from restaurant import detail, query_queue as q
from test_recovery import publish
from test_detail import init
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/"state.db"
    init(p,1)
    with q.connection(p) as db:
        publish(db,q.claim(db,"fixture",partition=0),[url(0),url(0,1),url(1)])
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        seen=[]
        with browser.new_context() as ctx:
            route(ctx,lambda i:"full" if i==0 else "missing",seen)
            assert detail.process_ready(p,ctx.new_page(),"fixture",0)==3
        browser.close()
    raw=p.with_suffix(".json").read_bytes()
    rows=json.loads(raw)
    for i,row in enumerate(rows):
        gold=dict.fromkeys(detail.ORDER,"")|expected(i,"full" if i==0 else "missing")|dict(stt=i+1,url=url(i))
        assert row==gold
    assert len(rows)==2 and len(seen)==2
    (E/"sample.json").write_bytes(raw)
    print("2 Place, 3 URL, 2 navigation, 12 fields match the independent fixture")
