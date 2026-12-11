"""Verify archival provenance and absence of invented edges through the v3->v4 bridge."""
from pathlib import Path
import hashlib
import json
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from restaurant import query_queue as q
from restaurant.run_store import backup,check,import_history
from restaurant.identity import extract_unique_key
from contextlib import closing
import sqlite3

def inventory(db):
    h=hashlib.sha256()
    counts={}
    for table,order in [("source","path"),("source_item","path,ordinal")]:
        n=0
        for row in db.execute(f"SELECT * FROM {table} ORDER BY {order}"):
            for v in row:
                raw=v if isinstance(v,bytes) else str(v).encode()
                h.update(len(raw).to_bytes(8,"big")+raw)
            n+=1
        counts[table]=n
    return counts,h.hexdigest()

with tempfile.TemporaryDirectory() as t:
    d=Path(t)
    for version,path in enumerate([
        ROOT.parent/"Vendor_Scrapper_backup_02e/migration/restored.sqlite",
        ROOT.parent/"Vendor_Scrapper_backup_02f/final-cli/queue-trial.sqlite",
        ROOT.parent/"Vendor_Scrapper_backup_02g/cli-utf8.sqlite"],start=1):
        dest=d/f"v{version}"
        before=hashlib.sha256(path.read_bytes()).hexdigest()
        backup(path,dest)
        with closing(sqlite3.connect(dest)) as db:
            check(db)
            assert db.execute("PRAGMA user_version").fetchone()==(version,)
            if version==1:
                sources=db.execute("SELECT path,role FROM source ORDER BY path").fetchall()
                old=inventory(db)
                links={extract_unique_key(u) for blob, in db.execute("SELECT original FROM source WHERE role='links'") for u in json.loads(blob)}
                assert len(links)==16878 and len(sources)==7
                assert len(json.loads(db.execute("SELECT original FROM source WHERE role='master'").fetchone()[0]))==14711
        assert hashlib.sha256(path.read_bytes()).hexdigest()==before
        print("v",version,"original sha256",before)
    path=d/"new"
    args=(path,["known query"],d/"out",q.SEARCH_BUSINESS)
    q.initialize(*args)
    with q.connection(path) as db:
        import_history(db,ROOT.parent/"Vendor_Scrapper_backup_02h/restored",sources)
        assert inventory(db)==old
        lease=q.claim(db,"old worker")
        q.search_batch(db,lease,["fixture://known"],"RUNNING",{})
    q.initialize(*args,detail_profile="fixture-v1",migrate_copy=True)
    with q.connection(path) as db:
        check(db)
        assert inventory(db)==old
        assert db.execute("SELECT state FROM task").fetchone()==("RETRY_PENDING",)
        try:q.renew(db,lease)
        except q.LeaseLost:pass
        else:raise AssertionError("copied token survived migration")
        assert db.execute("SELECT task_id,link,outcome FROM observation").fetchall()==[(q.identity("known query"),"fixture://known",None)]
        assert db.execute("SELECT url,state FROM link_task").fetchall()==[("fixture://known","PENDING")]
        assert db.execute("SELECT count(*) FROM place").fetchone()==(0,)
        print("history tables:", old, "restaurant rows: 14711, union keys: 16878, known edge: 1, invented: 0")
