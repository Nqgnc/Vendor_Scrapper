"""Offline tests for H01–H14, run with the project Python and PYTHONPATH=."""
import json
import multiprocessing as mp
import os
from pathlib import Path
import signal
import sqlite3
import tempfile
import time
import unittest

from restaurant import link_store as h, query_queue as q
from restaurant.identity import extract_unique_key
from restaurant.run_store import backup, restore, check
from restaurant.storage_io import FIELDS

PROFILE = "restaurant-detail-fixture/1"
A, B, C = ["https://www.google.com/maps/place/Nh%C3%A0+h%C3%A0ng?cid="+i for i in "123"]


def record(url):
    return {**dict.fromkeys(FIELDS,""),"stt":1,"title":"Fixture","url":url}


def discover(db, urls):
    lease=q.claim(db,"search")
    evidence=dict(query=lease.query,verified=True,reason="feed-end" if urls else "explicit-empty",
                  feed=bool(urls),end="end",observed=len(set(urls)),empty=not urls)
    return q.search_batch(db,lease,urls,"DISCOVERED",evidence)


def accepted(db,lease):
    return h.finish_link(db,lease,"ACCEPTED",reason="fixture eligible",record=record(lease.url),
                         evidence="fixture detail page")


def killed(path, pipe):
    with q.connection(path) as db:
        accepted(db,h.claim_link(db,"dead",PROFILE))
        lease=h.claim_link(db,"dead",PROFILE,ttl=.35)
        pipe.send(lease)
        os.kill(os.getpid(),signal.SIGKILL)


def contender(path, barrier, pipe):
    with q.connection(path) as db:
        barrier.wait(10)
        lease = h.claim_link(db, str(os.getpid()), PROFILE)
        pipe.send(lease)
        pipe.close()


class Relationships(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path=Path(t.name)/"trial.db"
        self.output=Path(t.name)/"out.json"
    def init(self,queries,profile=PROFILE):
        q.initialize(self.path,queries,self.output,q.SEARCH_BUSINESS,detail_profile=profile)

    def test_H01_H13_migrate_real_search(self):
        source=Path("/workspace/Vendor_Scrapper_backup_02g/cli-utf8.sqlite")
        backup(source,self.path)
        with q.connection(self.path) as db:
            config=json.loads(db.execute("SELECT config FROM session").fetchone()[0])
            rows=db.execute("SELECT * FROM observation").fetchall()
            original=db.execute("SELECT * FROM task").fetchall()
            queries=[r[2] for r in original]
        args=(self.path,queries,config["output"],q.SEARCH_BUSINESS)
        with self.assertRaises(ValueError):
            q.initialize(*args,detail_profile=PROFILE)
        q.initialize(*args,detail_profile=PROFILE,migrate_copy=True)
        q.initialize(*args,detail_profile=PROFILE)
        dst=self.path.with_suffix(".backup")
        restore(self.path,dst)
        with q.connection(dst) as db:
            check(db)
            self.assertEqual(db.execute("SELECT * FROM observation").fetchall(),rows)
            self.assertEqual(db.execute("SELECT * FROM task").fetchall(),original)
            self.assertEqual(db.execute("SELECT url,state FROM link_task").fetchall(),[(r[1],"PENDING") for r in rows])
            self.assertEqual(db.execute("SELECT count(*) FROM place").fetchone(),(0,))

    def test_H02_to_H11(self):
        self.init(["q1","q2","late shared","empty"])
        with q.connection(self.path) as db:
            self.assertEqual(extract_unique_key(A),extract_unique_key(B))
            discover(db,[A,A,B,C])
            discover(db,[A,C])
            first=h.claim_link(db,"w1",PROFILE)
            other=h.claim_link(db,"w2",PROFILE)
            alias=h.claim_link(db,"w3",PROFILE)
            self.assertEqual([x.url for x in (first,other,alias)],[A,B,C])
            self.assertIsNone(h.claim_link(db,"w4",PROFILE))
            for bad in (dict(record=record(B)),dict(record={"url":A})):
                with self.assertRaises(ValueError):
                    h.finish_link(db,first,"ACCEPTED",reason="test",evidence="page",**bad)
            with self.assertRaises(ValueError):
                h.finish_link(db,alias,"DUPLICATE_VERIFIED",reason="unverified",verified_url=A,evidence="fixture")
            with self.assertRaises(ValueError):
                h.finish_link(db,other,"REJECTED",reason="category")
            accepted(db,first)
            h.finish_link(db,alias,"DUPLICATE_VERIFIED",reason="verified by fixture manifest",
                          verified_url=A,evidence="fixture alias C maps to place A")
            self.assertEqual(db.execute("SELECT query FROM task WHERE state='COMPLETED'").fetchall(),[("q2",)])
            h.finish_link(db,other,"REJECTED",reason="out of scope",evidence="fixture category: hotel")
            self.assertEqual(discover(db,[C,A]),"COMPLETED")
            self.assertEqual(discover(db,[]),"COMPLETED")
            self.assertIsNone(h.claim_link(db,"again",PROFILE))
            actual=set(db.execute("""SELECT query,link,outcome,accepted_url FROM observation
                JOIN task ON task.id=task_id JOIN link_task ON link_task.url=link
                LEFT JOIN place ON place.id=place_id"""))
            expected={(query,u,("ACCEPTED" if u==A else "REJECTED" if u==B else "DUPLICATE_VERIFIED"),
                       None if u==B else A) for query,urls in [("q1",[A,B,C]),("q2",[A,C]),("late shared",[A,C])]
                      for u in urls}
            self.assertEqual(actual,expected)
            self.assertEqual(json.loads(db.execute("SELECT payload FROM place").fetchone()[0]),record(A))
            self.assertEqual(db.execute("SELECT count(*) FROM task WHERE state='COMPLETED'").fetchone(),(4,))
            self.assertEqual(db.execute("SELECT sum(attempts) FROM link_task").fetchone(),(3,))
            check(db)

    def test_H08_H10_H12(self):
        self.init(["q"])
        with q.connection(self.path) as db:
            discover(db,[A,B,C])
        recv,send=mp.Pipe(False)
        proc=mp.get_context("spawn").Process(target=killed,args=(self.path,send))
        proc.start()
        try:
            self.assertTrue(recv.poll(10));old=recv.recv()
        finally:
            proc.join(5)
            if proc.is_alive():proc.kill();proc.join()
            recv.close();send.close()
        self.assertEqual(proc.exitcode,-signal.SIGKILL)
        time.sleep(.4)
        with q.connection(self.path) as db:
            current=h.claim_link(db,"new",PROFILE)
            self.assertEqual(current.url,old.url)
            with self.assertRaises(q.LeaseLost):accepted(db,old)
            with self.assertRaises(q.LeaseLost):h.renew_link(db,old)
            h.renew_link(db,current)
            h.finish_link(db,current,"RETRY_PENDING",reason="timeout")
            h.finish_link(db,h.claim_link(db,"w",PROFILE),"INCOMPLETE",reason="missing fields")
            h.finish_link(db,h.claim_link(db,"w",PROFILE),"REVIEW_REQUIRED",reason="ambiguous")
            self.assertEqual(set(db.execute("SELECT url,state FROM link_task")),
                             {(A,"ACCEPTED"),(B,"INCOMPLETE"),(C,"REVIEW_REQUIRED")})
            self.assertEqual(db.execute("SELECT state FROM task").fetchone(),("DISCOVERED",))

    def test_H08_four_processes_one_url(self):
        self.init(["q"])
        with q.connection(self.path) as db:
            discover(db,[A])
        ctx=mp.get_context("spawn")
        barrier=ctx.Barrier(4)
        children=[]
        try:
            for _ in range(4):
                reader,writer=ctx.Pipe(False)
                proc=ctx.Process(target=contender,args=(self.path,barrier,writer))
                proc.start();writer.close()
                children.append((proc,reader))
            leases=[]
            for proc,reader in children:
                self.assertTrue(reader.poll(15))
                leases.append(reader.recv())
                proc.join(5)
                self.assertEqual(proc.exitcode,0)
            self.assertEqual([x.url for x in leases if x],[A])
        finally:
            for proc,reader in children:
                if proc.is_alive():proc.kill();proc.join()
                reader.close()

    def test_H09_H10_chained_commit(self):
        self.init(["q"])
        with q.connection(self.path) as db:
            discover(db,[A,B])
            first=h.claim_link(db,"worker",PROFILE)
            with self.assertRaises(ValueError):
                h.advance_link(db,first,"ACCEPTED","other",reason="eligible",record=record(A),evidence="fixture")
            self.assertEqual(db.execute("SELECT count(*) FROM place").fetchone(),(0,))
            state,second=h.advance_link(db,first,"ACCEPTED",PROFILE,reason="eligible",record=record(A),evidence="page A")
            self.assertEqual((state,second.url),("ACCEPTED",B))
            with self.assertRaises(ValueError):
                h.finish_link(db,second,"REJECTED",reason="timeout",evidence="network")
            state,last=h.advance_link(db,second,"DUPLICATE_VERIFIED",PROFILE,reason="verified externally",
                                      verified_url=A,evidence="explicit A-B fixture alias")
            self.assertEqual((state,last),("DUPLICATE_VERIFIED",None))
            self.assertEqual(db.execute("SELECT state FROM task").fetchone(),("COMPLETED",))

    def test_H06_two_places_and_restore(self):
        self.init(["q"])
        with q.connection(self.path) as db:
            discover(db,[A,B])
            for _ in range(2):
                accepted(db,h.claim_link(db,"w",PROFILE))
            self.assertEqual(db.execute("SELECT count(DISTINCT place_id) FROM link_task").fetchone(),(2,))
            copied=self.path.with_suffix(".copy")
            backup(self.path,copied)
        with q.connection(copied) as db:
            check(db)
            self.assertEqual({(url,json.loads(p)["url"]) for url,p in db.execute(
                "SELECT url,payload FROM link_task JOIN place ON place.id=place_id")},{(A,A),(B,B)})
            self.assertIsNone(h.claim_link(db,"replay",PROFILE))

    def test_H01_migration_rollback(self):
        self.init(["q"],profile=None)
        with q.connection(self.path) as db:
            discover(db,[A])
            db.execute("UPDATE observation SET outcome='legacy-unknown'")
        with self.assertRaises(ValueError):
            q.initialize(self.path,["q"],self.output,q.SEARCH_BUSINESS,detail_profile=PROFILE,migrate_copy=True)
        with q.connection(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(),(3,))
            self.assertEqual(db.execute("SELECT link,outcome FROM observation").fetchone(),(A,"legacy-unknown"))
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='link_task'").fetchone())

    def test_H14(self):
        self.init(["q","pending"])
        elsewhere=self.path.with_suffix(".other")
        q.initialize(elsewhere,["q","pending"],self.output,q.SEARCH_BUSINESS,detail_profile=PROFILE)
        with q.connection(self.path) as db,q.connection(elsewhere) as other:
            discover(db,[A,B]);discover(other,[A,B])
            first=h.claim_link(db,"same",PROFILE)
            second=h.claim_link(db,"second",PROFILE)
            h.claim_link(other,"same",PROFILE)
            with self.assertRaises(q.LeaseLost):accepted(other,first)
            with self.assertRaises(ValueError):h.claim_link(db,"x","different")
            h.finish_link(db,second,"RESTRICTED",reason="HTTP 429")
            self.assertIsNone(q.claim(db,"query"))
            self.assertIsNone(h.claim_link(db,"link",PROFILE))
            self.assertEqual(accepted(db,first),"INCOMPLETE")
        with self.assertRaises(ValueError):self.init(["q","pending"],"different")
        with q.connection(elsewhere) as db:
            q.stop(db,q.claim(db,"query"),"RESTRICTED","CAPTCHA")
            self.assertIsNone(h.claim_link(db,"link",PROFILE))

    def test_H11_incomplete_search_and_rollback(self):
        self.init(["q"])
        with q.connection(self.path) as db:
            lease=q.claim(db,"search")
            q.search_batch(db,lease,[A],"INCOMPLETE",{"reason":"timeout"})
            link=h.claim_link(db,"w",PROFILE)
            db.execute("CREATE TRIGGER fail BEFORE UPDATE OF outcome ON observation BEGIN SELECT raise(ABORT,'full'); END")
            with self.assertRaises(sqlite3.IntegrityError):accepted(db,link)
            self.assertEqual(db.execute("SELECT count(*) FROM place").fetchone(),(0,))
            self.assertEqual(db.execute("SELECT state FROM link_task").fetchone(),("RUNNING",))
            db.execute("DROP TRIGGER fail")
            accepted(db,link)
            self.assertEqual(db.execute("SELECT state FROM task").fetchone(),("INCOMPLETE",))


if __name__=="__main__":
    unittest.main(verbosity=2)
