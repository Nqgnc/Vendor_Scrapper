"""Identical full query manifest & imported historical master, five interleaved pairs."""
import json
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import time

E=Path(__file__).resolve().parent
ROOT=E.parents[1]
def run(model):
    source=ROOT if model=="K" else ROOT.parent/"Vendor_Scrapper_backup_02k/restored"
    sys.path[:0]=[str(source),str(source/"tests")]
    from restaurant import quality,recovery as r,query_queue as q,link_store as h,run_store
    from restaurant.queries import build_full_query_list
    from test_link_store import record
    from test_recovery import publish
    if model=="K":
        from restaurant import detail,detail_export
    profile=detail.PROFILE if model=="K" else quality.QUALITY_PROFILE
    queries=build_full_query_list()
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"state";out=Path(d)/"trial.json"
        start=time.perf_counter();cpu=time.process_time()
        q.initialize(path,queries,out,q.SEARCH_BUSINESS,detail_profile=profile,partitions=1)
        with q.connection(path) as db:
            run_store.import_history(db,source,[("data/data_restaurants.json","master")])
            imported=time.perf_counter()
            for i,_ in enumerate(queries):
                l=q.claim(db,"fixture",partition=0)
                publish(db,l,[f"https://www.google.com/maps/?cid={i%4655+1}&entry={i}"])
            searched=time.perf_counter()
            l=h.claim_link(db,"fixture",profile,partition=0)
            while l:
                def read(item,budget):
                    row=record(item.url)|dict(title="An",cuisineType="Restaurant")
                    return dict(record=row,detail_verified=True,page_url=item.url)
                _,l=r.detail_attempt(db,l,profile,read)
            saved=time.perf_counter()
            assert db.execute("SELECT count(*) FROM task WHERE state='COMPLETED'").fetchone()==(9310,)
            assert db.execute("SELECT count(*) FROM place").fetchone()==(4655,)
            assert db.execute("SELECT count(*) FROM observation").fetchone()==(9310,)
        export_s=None
        if model=="K":
            t=time.perf_counter()
            assert detail_export.export(path)==19366
            export_s=time.perf_counter()-t
            rows=json.loads(out.read_bytes())
            assert all(list(row)==list(detail.ORDER) and row["stt"]==i for i,row in enumerate(rows,1))
        return dict(model=model,import_init_s=imported-start,search_s=searched-imported,detail_s=saved-searched,
                    store_s=saved-start,export_s=export_s,cpu_s=time.process_time()-cpu,
                    rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
if __name__=="__main__":
    if len(sys.argv)>1:
        print(json.dumps(run(sys.argv[1])|dict(rep=int(sys.argv[2]))),flush=True)
    else:
        for rep in range(5):
            for model in ("JK" if rep%2==0 else "KJ"):
                subprocess.run([sys.executable,__file__,model,str(rep)],check=True)
