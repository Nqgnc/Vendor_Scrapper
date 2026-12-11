"""Offline 02J contract tests. Identity truth in these fixtures is assigned independently."""
import json
import multiprocessing as mp
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from restaurant import filters, identity, quality, query_queue as q, recovery as r, link_store as h
from test_link_store import record
from test_recovery import publish

PROFILE = quality.QUALITY_PROFILE
BASE = "https://www.google.com/maps/"
CID = BASE + "?cid=901"
PID = BASE + "search/?api=1&query_place_id=ChIJabcdefghijk"
FID = BASE + "place/X/data=!4m2!1s0x111:0x222"
ROOT = Path(__file__).resolve().parents[1]


def page(lease, final, **fields):
    return dict(record=record(lease.url) | dict(title="An", cuisineType="Restaurant") | fields,
                page_url=final, detail_verified=True)


def race_worker(path, partition, barrier):
    with q.connection(path) as db:
        lease = h.claim_link(db, str(os.getpid()), PROFILE, partition=partition)
        def read(lease, budget):
            assert not db.in_transaction
            barrier.wait(timeout=15)
            return page(lease, CID)
        r.detail_attempt(db, lease, PROFILE, read)


class Quality(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"run.db"

    def init(self, queries, n=1):
        q.initialize(self.path, queries, self.path.with_suffix(".json"), q.SEARCH_BUSINESS,
                     detail_profile=PROFILE, partitions=n)

    def test_J01_to_J07_gold(self):
        labels=json.loads((ROOT/"upgrade_tasks/evidence_02j/labels.json").read_bytes())
        fixtures=[row for row in labels if row["id"].startswith("B")]
        self.assertEqual(len(fixtures),24)
        for row in fixtures:
            expected="ACCEPTED" if row["gold"]=="positive" else "REJECTED"
            self.assertEqual(filters.classify_detail(row["title"],row["category"])[0],expected,row["id"])
        for title,category,description,status in [
                ("Hòn Cò Resort - Cà Ná","","","REVIEW_REQUIRED"),
                ("Nami","Hotel","phục vụ món ăn","ACCEPTED"),
                ("Nami","Hotel","","REVIEW_REQUIRED"),
                ("Phong","", "", "REVIEW_REQUIRED"),
                ("Vải bọc ghế An","Restaurant","","REVIEW_REQUIRED"),
                ("Ốc Mai","","","ACCEPTED"),("OC MAI","","","ACCEPTED")]:
            self.assertEqual(filters.classify_detail(title,category,description)[0],status,title)

    def test_J08_J09_identifiers(self):
        self.assertEqual(identity.maps_key(CID),("cid","901"))
        self.assertEqual(identity.maps_key(PID),("pid","ChIJabcdefghijk"))
        self.assertEqual(identity.maps_key(FID),("fid","0x111:0x222"))
        self.assertEqual(identity.maps_key(BASE+"?ftid=0x111%3A0x222"),identity.maps_key(FID))
        for u in (CID+"&cid=902", BASE+"?cid=-1", BASE+"place/An",CID.replace("www.google.com","example.org"),BASE+"?cid="+str(2**64)):
            self.assertIsNone(identity.maps_key(u))
        self.assertEqual(identity.extract_unique_key(CID),identity.extract_unique_key(BASE+"?cid=902"))
        self.assertNotEqual(identity.operational_key(CID),identity.operational_key(BASE+"?cid=902"))
        self.assertNotEqual(identity.maps_key(FID),identity.maps_key(FID.replace("111","112")))

    def test_J10_J11_J12_J14_relations(self):
        urls=[BASE+"place/"+str(i) for i in range(6)]+[PID, CID+"&test=variant"]
        self.init(["a","b"])
        with q.connection(self.path) as db:
            for _ in range(2):
                publish(db,q.claim(db,"w",partition=0),urls)
            opens=[]
            def read(lease,budget):
                opens.append(lease.url)
                if lease.url==PID:
                    return page(lease,CID)|dict(same_place_reference=PID)
                i=urls.index(lease.url)
                return page(lease, [CID,CID,CID,BASE+"?cid=902",urls[4],urls[5]][i],
                            address="conflict" if i==2 else "",phone="100" if i==1 else "200" if i==2 else "")
            # Order explicitly by delivering opaque paths before the typed, cached variant.
            for u in urls:
                lease=h.claim_link(db,"w",PROFILE,partition=0)
                if lease is None:
                    break
                if lease.url==urls[-1] and not quality.target(db,identity.maps_key(CID)):
                    # First visit via typed variant must verify the canonical ID as well.
                    decision=quality.decision(lease,page(lease,CID))
                else:
                    decision=quality.cached(db,lease) or quality.decision(lease,read(lease,None))
                h.finish_link(db,lease,**decision)
            states=dict(db.execute("SELECT url,state FROM link_task"))
            self.assertEqual(states[urls[2]],"REVIEW_REQUIRED")
            self.assertIn("200",str(db.execute("SELECT evidence FROM link_task WHERE url=?",(urls[2],)).fetchone()))
            rows=[json.loads(v) for (v,) in db.execute("SELECT payload FROM place")]
            self.assertEqual(len(rows),4)
            self.assertEqual(sum(x["phone"]=="100" for x in rows),1)
            self.assertEqual(db.execute("SELECT count(*) FROM observation").fetchone()[0],16)
            self.assertEqual(dict(db.execute("SELECT kind,place_id FROM maps_identifier WHERE value IN ('901','ChIJabcdefghijk')"))["pid"],
                             quality.target(db,identity.maps_key(CID))[0])
            self.assertEqual(set(states.values()),{"ACCEPTED","DUPLICATE_VERIFIED","REVIEW_REQUIRED"})
            self.assertEqual(set(x[0] for x in db.execute("SELECT state FROM task")),{"DISCOVERED"})

    def test_J10_unproven_and_technical(self):
        self.init(["a"])
        with q.connection(self.path) as db:
            publish(db,q.claim(db,"w",partition=0),[PID])
            lease=h.claim_link(db,"w",PROFILE,partition=0)
            self.assertEqual(quality.decision(lease,page(lease,CID))["state"],"REVIEW_REQUIRED")
            self.assertEqual(quality.decision(lease,page(lease,PID+"x"))["state"],"REVIEW_REQUIRED")
            wrong_shop=page(lease,PID+"x",cuisineType="Furniture store")
            self.assertEqual(quality.decision(lease,wrong_shop)["state"],"REVIEW_REQUIRED")
            self.assertEqual(r.detail_attempt(db,lease,PROFILE,lambda l,b:dict(detail_verified=False)),("RETRY_PENDING",None))
            self.assertEqual(db.execute("SELECT count(*) FROM place").fetchone(),(0,))

    def test_J13_race(self):
        ctx=mp.get_context("spawn")
        for n in (1,2,4):
            self.path=self.path.with_name(f"race{n}")
            self.init([f"q{i}" for i in range(n)],n)
            with q.connection(self.path) as db:
                for part in range(n):
                    lease=q.claim(db,"search",partition=part)
                    publish(db,lease,[BASE+"place/"+str(part)])
            barrier=ctx.Barrier(n)
            workers=[ctx.Process(target=race_worker,args=(self.path,i,barrier)) for i in range(n)]
            for worker in workers: worker.start()
            for worker in workers:
                worker.join(25)
                self.assertEqual(worker.exitcode,0)
            with q.connection(self.path) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM place").fetchone(),(1,))
                self.assertEqual(db.execute("SELECT count(*) FROM observation WHERE outcome='DUPLICATE_VERIFIED'").fetchone(),(n-1,))
                self.assertEqual(db.execute("SELECT count(*) FROM task WHERE state='COMPLETED'").fetchone(),(n,))

    def test_copy_migration(self):
        old=ROOT.parent/"Vendor_Scrapper_backup_02j/restored"
        code=("from pathlib import Path; from restaurant import query_queue as q; "
              "p=Path(__import__('sys').argv[1]); q.initialize(p,['a'],p.with_suffix('.json'),"
              "q.SEARCH_BUSINESS,detail_profile='restaurant-quality/1',partitions=1)")
        code += """
import sys
sys.path.insert(0,'tests')
from test_link_store import record
from test_recovery import publish
from restaurant import link_store as h
with q.connection(p) as db:
    raw='https://www.google.com/maps/?cid=901'
    publish(db,q.claim(db,'old',partition=0),[raw,raw+'&old=1'])
    lease=h.claim_link(db,'old','restaurant-quality/1',partition=0)
    h.finish_link(db,lease,'ACCEPTED',reason='old detail fixture',record=record(raw),evidence='old')
    lease=h.claim_link(db,'old','restaurant-quality/1',partition=0)
    h.finish_link(db,lease,'DUPLICATE_VERIFIED',reason='old verified',verified_url=raw,evidence='old alias')
"""
        subprocess.run([sys.executable,"-c",code,str(self.path)],cwd=old,
                       env=dict(os.environ,PYTHONPATH=str(old)),check=True)
        def stored():
            with q.connection(self.path) as db:
                return {t: db.execute("SELECT * FROM " + t).fetchall() for t in
                        ("task","observation","link_task","place","task_event","fault_event")}
        before=stored()
        self.assertEqual(len(before["link_task"]),2)
        with self.assertRaises(ValueError): self.init(["a"])
        self.assertEqual(stored(),before)
        q.initialize(self.path,["a"],self.path.with_suffix(".json"),q.SEARCH_BUSINESS,
                     detail_profile=PROFILE,partitions=1,migrate_copy=True)
        self.assertEqual(stored(),before)
        with q.connection(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(),(5,))
            self.assertEqual(db.execute("SELECT count(*) FROM maps_identifier").fetchone(),(0,))
            self.assertEqual(db.execute("SELECT query FROM task").fetchall(),[("a",)])
