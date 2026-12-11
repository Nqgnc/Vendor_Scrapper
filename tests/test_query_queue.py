"""Offline F01–F13. Execute as a script for a full manifest simulation."""
import hashlib
import json
import multiprocessing
from pathlib import Path
import signal
import tempfile
import time
import unittest

from restaurant import query_queue as q
from restaurant.queries import build_full_query_list
from restaurant.queue_trial import run_workers
from restaurant.run_store import backup, check, restore
from restaurant.storage_io import encoded

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "upgrade_tasks/evidence_02a/query_baseline.json"
QUERY_HASH = "05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699"


def crash(path, pipe):
    with q.connection(path) as db:
        lease = q.claim(db, "crashed", ttl=0.3)
        q.observe(db, lease, ["fixture://" + lease.id])
        pipe.send(lease)
        signal.pause()


class QueueTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "queue.sqlite"
        self.output = self.root / "out.json"

    def init(self, queries, path=None):
        q.initialize(path or self.path, queries, self.output, "fixture")

    def test_full_manifest_F01_F02_F03_F04_F07_F09_F12(self):
        queries = build_full_query_list()
        self.assertEqual(encoded(queries), BASE.read_bytes())
        self.assertEqual(hashlib.sha256(BASE.read_bytes()).hexdigest(), QUERY_HASH)
        ids = {q.identity(s) for s in queries}
        self.assertEqual(len(ids), 9310)
        self.init(queries)
        self.init(queries)
        recv, send = multiprocessing.Pipe(duplex=False)
        proc = multiprocessing.get_context("spawn").Process(target=crash, args=(self.path, send))
        proc.start()
        try:
            self.assertTrue(recv.poll(10))
            old = recv.recv()
        finally:
            proc.kill()
            proc.join(10)
            send.close()
            recv.close()
        self.assertEqual(proc.exitcode, -signal.SIGKILL)
        time.sleep(.35)
        previous = set()
        for workers, limit in [(1,350),(2,350),(4,350),(1,None)]:
            run_workers(self.path, workers, limit_per_worker=limit)
            self.init(queries)
            with q.connection(self.path) as db:
                done = {i for i, in db.execute("SELECT id FROM task WHERE state='COMPLETED'")}
                counts = dict(db.execute("SELECT state,count(*) FROM task GROUP BY state"))
                self.assertEqual(sum(counts.values()), 9310)
                self.assertTrue(previous <= done <= ids)
                self.assertEqual(len(done-previous), workers*limit if limit else len(ids-previous))
                print("workers", workers, counts, flush=True)
                previous = done
        with q.connection(self.path) as db:
            check(db)
            self.assertEqual(done, ids)
            rows = db.execute("SELECT task_id,link,outcome FROM observation").fetchall()
            self.assertEqual(set(rows), {(i,"fixture://"+i,"fixture:saved") for i in ids})
            active, issued, reclaimed, finished, discovered, tokens = {}, set(), set(), set(), set(), set()
            owners = set()
            for i,state,owner,token in db.execute("SELECT task_id,state,owner,token FROM task_event ORDER BY seq"):
                if state == "RUNNING":
                    self.assertNotIn(i, active)
                    self.assertNotIn(token,tokens)
                    tokens.add(token)
                    owners.add(owner)
                    active[i] = token
                    issued.add(i)
                else:
                    self.assertEqual(active[i],token)
                    if state == 'DISCOVERED':
                        discovered.add(i)
                    else:
                        del active[i]
                        (reclaimed if state=='RETRY_PENDING' else finished).add(i)
            self.assertEqual((issued,discovered,finished),(ids,ids,ids))
            self.assertEqual((reclaimed, active, len(tokens)), ({old.id},{},9311))
            self.assertEqual(len(owners),9)
            print("ID sets equal; claims", len(tokens), "reclaimed ID",old.id,"owners",len(owners),
                  "set digest",hashlib.sha256(encoded(sorted(ids))).hexdigest())
            with self.assertRaises(q.LeaseLost):
                q.complete(db,old)

    def test_F05_F06_F08(self):
        self.init(["one","two","three","four"])
        with q.connection(self.path) as db:
            a=q.claim(db,"w",ttl=.1)
            q.renew(db,a,ttl=1)
            time.sleep(.12)
            q.observe(db,a,["a"])
            q.stop(db,a,"RETRY_PENDING","operator revoke")
            b=q.claim(db,"w",ttl=.08)
            self.assertEqual(b.id,a.id)
            time.sleep(.10)
            for lease in (a,b):
                for action in (lambda:q.observe(db,lease,["late"]),lambda:q.renew(db,lease),
                               lambda:q.stop(db,lease,"RESTRICTED","late"),lambda:q.resolve(db,lease,"a","fixture:saved"),
                               lambda:q.complete(db,lease)):
                    with self.assertRaises(q.LeaseLost):
                        action()
            c=q.claim(db,"next")
            with self.assertRaises(q.LeaseLost):
                q.observe(db,b,["stale-after-reclaim"])
            with self.assertRaises(ValueError):
                q.complete(db,c)
            with self.assertRaises(ValueError):
                q.observe(db,c,[],end_marker="worker exited")
            q.observe(db,c,[],end_marker="fixture:end-of-list")
            with self.assertRaises(q.LeaseLost):
                q.observe(db,b,["stale-after-reclaim"])
            with self.assertRaises(ValueError):
                q.complete(db,c)
            q.resolve(db,c,"a","fixture:excluded")
            q.complete(db,c)
            for state in ("INCOMPLETE","RESTRICTED","REVIEW_REQUIRED"):
                q.stop(db,q.claim(db,"w"),state,"fixture technical/access/review case")
            self.assertIsNone(q.claim(db,"w"))
            self.assertEqual(db.execute("SELECT link FROM observation").fetchall(),[("a",)])
            self.assertEqual(db.execute("SELECT COUNT(DISTINCT state) FROM task").fetchone(),(4,))

    def test_resume_before_last_lease_expires(self):
        self.init(["orphan"])
        with q.connection(self.path) as db:
            old = q.claim(db, "departed", ttl=.5)
        run_workers(self.path, 1)
        with q.connection(self.path) as db:
            self.assertEqual(db.execute("SELECT state,attempts FROM task").fetchone(),("COMPLETED",2))
            with self.assertRaises(q.LeaseLost):
                q.renew(db,old)

    def test_F10_F11(self):
        self.init(["A","B"])
        other=self.root/"other.db"
        self.init(["A","B"],other)
        with q.connection(self.path) as db, q.connection(other) as isolated:
            token=q.claim(db,"same")
            q.claim(isolated,"same")
            with self.assertRaises(q.LeaseLost):
                q.renew(isolated,token)
        for queries,output,business in [(["B","A"],self.output,"fixture"),
                                        (["A","B"],self.root/"moved","fixture"),(["A","B"],self.output,"other")]:
            with self.assertRaises(ValueError):
                q.initialize(self.path,queries,output,business)

    def test_F13_historical_copy(self):
        historical=Path("/workspace/Vendor_Scrapper_backup_02e/migration")
        backup(historical/"restored.sqlite", self.path)
        import sqlite3
        def inventory(db):
            h=hashlib.sha256()
            for table,order in [("session","id"),("receipt","worker,position"),
                                ("source","path"),("source_item","path,ordinal")]:
                for row in db.execute(f"SELECT * FROM {table} ORDER BY {order}"):
                    for v in row:
                        raw=v if isinstance(v,bytes) else encoded(v)
                        h.update(len(raw).to_bytes(8,"big")+raw)
            return h.hexdigest()
        with sqlite3.connect(self.path) as v1:
            before=inventory(v1)
        args=(self.path,build_full_query_list(),historical/"export.json","restaurant-v1")
        with self.assertRaises(ValueError):
            q.initialize(*args)
        q.initialize(*args,migrate_copy=True)
        backup(self.path,self.root/"backup")
        restore(self.root/"backup",self.root/"restored")
        for path in (self.path,self.root/"restored"):
            with q.connection(path) as db:
                check(db)
                self.assertEqual(inventory(db),before)
                self.assertEqual(db.execute("SELECT state,count(*) FROM task GROUP BY state").fetchall(),
                                 [("PENDING",9310)])
                self.assertEqual(db.execute("SELECT count(*) FROM observation").fetchone(),(0,))
                self.assertEqual(db.execute("SELECT count(*) FROM task_event").fetchone(),(0,))
        print("v1/v2/restore history digest",before)


if __name__=="__main__":
    unittest.main(verbosity=2)
