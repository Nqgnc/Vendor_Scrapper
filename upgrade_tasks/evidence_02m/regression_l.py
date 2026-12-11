"""Independent fresh session per scenario; all Chromium contexts offline."""
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import tempfile
import time
from unittest.mock import patch
from trial import fixture,cmd,E
from restaurant import coordinator as c,query_queue as q,detail,link_store as h
from fixtures.detail_k import url,expected
from test_recovery import publish

def save(d,f): (d/"fixture.json").write_text(json.dumps(f))
def run(d,n,code=0,resume=False,extra=()):
    p=subprocess.run(cmd(d,n,resume,extra),capture_output=True,text=True,timeout=100)
    assert p.returncode==code,(p.returncode,code,p.stderr, (d/"session/status.json").read_text())
    return json.loads((d/"session/status.json").read_bytes())
def initialized(d,n,f):
    save(d,f)
    with patch.object(c,"drive",return_value=0):
        assert c.cli(cmd(d,n)[3:])==0
    return d/"session/session.sqlite"
def counts(s,key):return sum(w["counts"].get(key,0) for w in s["workers"].values())

def seeded(stage):
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp); f,pairs=fixture(3); dbpath=initialized(d,1,f)
        with q.connection(dbpath) as db:
            for i,query in enumerate(f["queries"]):
                lease=q.claim(db,"seed",partition=0)
                if stage=="retry" and i==2:
                    assert q.search_batch(db,lease,[],"INCOMPLETE",dict(reason="navigation timeout"))=="RETRY_PENDING"
                    break
                publish(db,lease,pairs[query])
                if stage=="search":break
            if stage in ("detail","unpublished"):
                while (lease:=h.claim_link(db,"seed",detail.PROFILE,partition=0)):
                    def read(l,b):
                        i=int(l.url.split("cid=")[1].split("&")[0])-1000
                        return dict(record=dict.fromkeys(detail.ORDER,"")|expected(i)|dict(stt=1,url=l.url),detail_verified=True,page_url=l.url)
                    from restaurant.quality import decision,cached
                    h.finish_link(db,lease,**(cached(db,lease) or decision(lease,read(lease,None))))
                    if stage=="detail":break
            baseline=dict(db.execute("SELECT url,attempts FROM link_task WHERE state IN ('ACCEPTED','DUPLICATE_VERIFIED')"))
        assert not (d/"out.json").exists()
        s=run(d,1,resume=True)
        assert counts(s,"queries")=={"search":2,"retry":1}.get(stage,0)
        if stage=="unpublished":assert counts(s,"navigation")==0
        with q.connection(dbpath) as db:
            now=dict(db.execute("SELECT url,attempts FROM link_task"))
            assert all(now[u]==v for u,v in baseline.items())
        print(stage,s["state"],"new searches",counts(s,"queries"),"previous resolved URLs",len(baseline),flush=True)

if __name__=="__main__":
    for stage in ("search","boundary","detail","retry","unpublished"):seeded(stage)
    for case in ("blocked","detail-timeout","restricted","publisher","shared","kill"):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);f,edges=fixture(4);first=f["queries"][0]
            if case=="blocked":f["search"][first]="<div role='progressbar'>Loading</div>"
            if case=="detail-timeout":f["details"][url(0)]="<main>Invalid panel</main>"
            if case=="restricted":f["search"][first]="<p>Limited view of Google Maps</p>"
            if case=="publisher": (d/"out.json.publisher").write_text("{}")
            if case=="shared":
                for query in f["queries"]:
                    f["search"][query]=f'<div role="feed"><a href="{url(0)}">X</a><p>You have reached the end of the list.</p></div>'
                f["details"][url(0)]=f["details"][url(0)].replace("<main ","<main aria-busy='true' ")+"<script>setTimeout(()=>document.querySelector('main').removeAttribute('aria-busy'),700)</script>"
            save(d,f)
            if case=="kill":
                proc=subprocess.Popen(cmd(d,2,extra=("--worker-restarts","0")))
                path=d/"session/session.sqlite"
                until=time.monotonic()+20
                while time.monotonic()<until:
                    if path.exists():
                        with q.connection(path) as db:
                            active=db.execute("SELECT owner FROM task WHERE part=0 AND state='RUNNING'").fetchone()
                        if active:
                            pid=int(active[0].split(":")[1])
                            assert int(Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()[1])==proc.pid
                            os.kill(pid,signal.SIGKILL)
                            break
                    time.sleep(.02)
                assert proc.wait(45)==c.PROCESS
                s=json.loads((d/"session/status.json").read_bytes())
            else:
                code={"blocked":1,"detail-timeout":1,"restricted":2,"publisher":5,"shared":0}[case]
                s=run(d,2,code,extra=("--export-every","2") if case=="publisher" else ())
            if case=="blocked":
                assert s["workers"]["0"]["state"]=="query_blocked" and s["workers"]["1"]["state"]=="done"
                assert all(t!="link" for t,_ in s["workers"]["0"]["timeline"])
            if case=="shared":
                assert counts(s,"navigation")==5 and sum(w["seconds"].get("wait_shared",0) for w in s["workers"].values())>0
            if case=="detail-timeout":assert s["link_states"].get("REVIEW_REQUIRED")==1
            print(case,s["state"],s["exit_codes"],flush=True)
            if case=="publisher":
                (d/"out.json.publisher").unlink()
                s=run(d,2,resume=True)
                assert s["state"]=="DONE"
            if case=="shared":
                assert run(d,2,resume=True)["exports"][-1]["kind"]=="FINAL"
                run(d,1,3,resume=True)
