"""Four independent PIDs: partition zero finishes search only after another partition commits detail."""
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
import tempfile
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
from restaurant import recovery as r,query_queue as q,link_store as h
from test_recovery import publish,A
from test_link_store import record,PROFILE


def work(path,part,barrier,detail_committed,events):
    with q.connection(path) as db:
        owner=str(os.getpid())
        safe=lambda fn:r.write_cached(fn,2)
        lease=safe(lambda:q.claim(db,owner,partition=part))
        events.put((part,owner,"search start",time.monotonic()))
        barrier.wait(10)
        if part==0 and not detail_committed.wait(10):
            raise RuntimeError("Other partitions were blocked by a global phase barrier")
        safe(lambda:publish(db,lease,[A,f"https://www.google.com/maps/place/p{part}"]))
        events.put((part,owner,"search end",time.monotonic()))
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            lease=safe(lambda:h.claim_link(db,owner,PROFILE,partition=part,ttl=1))
            if lease:
                safe(lambda:h.finish_link(db,lease,"ACCEPTED",record=record(lease.url),
                                          reason="valid",evidence="fixture"))
                events.put((part,owner,"detail "+lease.url,time.monotonic()))
                detail_committed.set()
            else:
                stage,wake=r.phase(db,part)
                if stage=="done":return
                assert stage=="link"
                time.sleep(max(0,wake-time.time()))
        raise TimeoutError("partition did not finish")


if __name__=="__main__":
    ctx=mp.get_context("spawn")
    with tempfile.TemporaryDirectory() as d:
        dbfile=Path(d)/"fixture"
        q.initialize(dbfile,["q0","q1","q2","q3"],Path(d)/"out",q.SEARCH_BUSINESS,
                     detail_profile=PROFILE,partitions=4)
        barrier=ctx.Barrier(4);gate=ctx.Event();events=ctx.Queue()
        ps=[ctx.Process(target=work,args=(dbfile,i,barrier,gate,events)) for i in range(4)]
        try:
            for p in ps:p.start()
            for p in ps:p.join(20)
            assert all(p.exitcode==0 for p in ps)
            rows=sorted([events.get(timeout=2) for _ in range(13)],key=lambda x:x[3])
            assert len({pid for _,pid,_,_ in rows})==4
            assert min(t for _,_,name,t in rows if name.startswith("detail ")) < next(
                t for part,_,name,t in rows if part==0 and name=="search end")
            with q.connection(dbfile) as db:
                assert db.execute("SELECT count(*),sum(attempts) FROM link_task").fetchone()==(5,5)
                assert db.execute("SELECT count(*) FROM observation").fetchone()==(8,)
                assert db.execute("SELECT count(*) FROM task WHERE state='COMPLETED'").fetchone()==(4,)
            print(json.dumps(rows,indent=2))
        finally:
            for p in ps:
                if p.is_alive():p.kill();p.join()
