"""Run from project venv. All navigation is fulfilled inside an offline context."""
from collections import defaultdict
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote
E=Path(__file__).resolve().parent
ROOT=E.parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
from fixtures.detail_k import html,url,expected as expected_row
from restaurant.detail import ORDER
from restaurant.queries import build_full_query_list
from restaurant import query_queue as q

def fixture(n=16):
    queries=build_full_query_list()[:n]
    search={}
    details={}
    expected={}
    for i,query in enumerate(queries):
        keys=[i,n] if i%2==0 else [i,n,n+1]
        urls=[url(k) for k in keys]+([url(n,1)] if i%4==1 else [])
        expected[query]=sorted(urls)
        for k,u in zip(keys+[n],urls):
            details[u]=html(k)
        links="".join(f'<a href="{u.replace("&","&amp;")}">Place</a>' for u in urls)
        # Later partitions need longer to render their end marker.
        delay=300 if i%4==3 else 15
        search[query]=f'<div role="feed">{links}<p></p></div><script>setTimeout(()=>document.querySelector("p").textContent="You have reached the end of the list.",{delay})</script>'
    return dict(queries=queries,search=search,details=details),expected

def cmd(directory,n,resume=False,extra=()):
    return [sys.executable,str(ROOT/"run.py"),"--sqlite","--resume" if resume else "--new","--session",str(directory/"session"),
            "--workers",str(n),"--output",str(directory/"out.json"),"--offline",str(directory/"fixture.json"),*extra]

def tree(pid):
    children=defaultdict(list);stats={}
    for file in Path("/proc").glob("[0-9]*/stat"):
        try:values=file.read_text().rsplit(")",1)[1].split()
        except (FileNotFoundError,ProcessLookupError):continue
        k=int(file.parent.name);children[int(values[1])].append(k)
        stats[k]=(int(values[11])+int(values[12]),int(values[21]))
    todo=[pid];ticks={};rss=0
    while todo:
        k=todo.pop()
        if k in stats:
            ticks[k],pages=stats[k];rss+=pages;todo+=children[k]
    return ticks,rss*os.sysconf("SC_PAGE_SIZE")/2**20

def run(n,rep):
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        f,expected=fixture()
        (d/"fixture.json").write_text(json.dumps(f))
        t=time.monotonic()
        proc=subprocess.Popen(cmd(d,n),stdout=subprocess.DEVNULL)
        ticks={};rss=0
        while proc.poll() is None:
            sample,mem=tree(proc.pid)
            ticks.update(sample);rss=max(rss,mem)
            time.sleep(.1)
        seconds=time.monotonic()-t
        status=json.loads((d/"session/status.json").read_bytes())
        assert proc.returncode==0,status
        rows=json.loads((d/"out.json").read_bytes())
        with q.connection(d/"session/session.sqlite") as db:
            pairs=defaultdict(list)
            for query,u in db.execute("SELECT query,link FROM task JOIN observation ON task.id=task_id ORDER BY link"):
                pairs[query].append(u)
            assert pairs==expected
            assert len(rows)==len(f["queries"])+2
            for index,row in enumerate(rows,1):
                k=int(row['url'].split('cid=')[1].split('&')[0])-1000
                assert row==dict.fromkeys(ORDER,"")|expected_row(k)|dict(url=row["url"],stt=index)
                assert tuple(row)==ORDER
            assert len({r['title'] for r in rows})==len(rows)
        workers=list(status["workers"].values())
        assert len({w["pid"] for w in workers})==n and len({w["browser_pid"] for w in workers})==n
        assert all(w["timeline"][0][0]=='query' and any(v[0]=='link' for v in w["timeline"]) for w in workers)
        assert all(not w["first_detail_at"] or w["first_detail_at"]>=w["last_search_at"] for w in workers)
        if n==4 and rep==0:
            assert min(w["first_detail_at"] for w in workers if w["first_detail_at"]) < max(w["last_search_at"] for w in workers)
            (E/"timeline.json").write_text(json.dumps(status,indent=2))
            (E/"sample.json").write_bytes((d/"out.json").read_bytes())
            (E/"fixture.json").write_bytes((d/"fixture.json").read_bytes())
        return dict(workers=n,rep=rep,seconds=seconds,cpu_s=sum(ticks.values())/os.sysconf("SC_CLK_TCK"),rss_mib=rss,
                    query_min=len(expected)*60/seconds,url_min=len(f["details"])*60/seconds,place_min=len(rows)*60/seconds,
                    navigation=sum(w["counts"].get("navigation",0) for w in workers),required=len(expected)+len(rows),
                    unresolved=0,export_s=status["exports"][-1]["seconds"],parts=workers)

if __name__=="__main__":
    reps=int(sys.argv[1]) if len(sys.argv)>1 else 5
    for rep in range(reps):
        for n in ((4,2,1),(1,2,4),(2,4,1))[rep%3]:
            print(json.dumps(run(n,rep)),flush=True)
