"""Local storage failure injection. Run with python -m unittest discover -s tests."""
import errno
import json
import multiprocessing as mp
import os
from pathlib import Path
import signal
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from restaurant import run_store as store
from restaurant.identity import extract_unique_key
from restaurant.merge import merge_scraper_results
from restaurant.storage_io import FIELDS, encoded, lock


def row(key):
    return dict(dict.fromkeys(FIELDS, ""), stt=1, title=key, url=f"https://fixture/?query_place_id={key}")


def merge(master, worker):
    merge_scraper_results([(worker,str(worker)+".queries")],master,extract_unique_key)


def write_many(path, cfg, worker):
    with store.open_store(path,cfg) as db:
        for i in range(15):
            store.save_result(db,str(worker),i,row(f"{worker}-{i}"))


def crash_sql(path,cfg,when):
    with store.open_store(path,cfg) as db:
        if when=='before':
            db.set_trace_callback(lambda sql: os.kill(os.getpid(),signal.SIGKILL) if sql=='COMMIT' else None)
        store.save_result(db,'1',0,row('A'))
        os.kill(os.getpid(),signal.SIGKILL)


def crash_merge(master, worker, after):
    replace=os.replace
    def terminate(src,dst):
        if Path(dst)==master:
            if after:replace(src,dst)
            os.kill(os.getpid(),signal.SIGKILL)
        replace(src,dst)
    with patch('os.replace',terminate):
        merge(master,worker)


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.master=self.root/'master.json'
        self.worker=self.root/'worker.json'
        self.db=self.root/'store.sqlite'
        self.cfg=store.configuration(['Q'],self.master,'restaurant',1)
        self.base=encoded([row('BASE')])
        self.master.write_bytes(self.base)

    def group(self,func,args):
        procs=[mp.Process(target=func,args=a) for a in args]
        for p in procs:p.start()
        for p in procs:
            p.join(12)
            if p.is_alive():
                p.kill();p.join()
                self.fail('child timeout')
        return [p.exitcode for p in procs]

    def test_E01_invalid_master(self):
        for rows in ([row('A')],[]):
            damaged=self.base[:-1]
            self.master.write_bytes(damaged)
            self.worker.write_bytes(encoded(rows))
            with self.assertRaises(ValueError):merge(self.master,self.worker)
            self.assertEqual(self.master.read_bytes(),damaged)
            self.assertEqual(self.worker.read_bytes(),encoded(rows))
            self.assertFalse(Path(str(self.worker)+'.merged').exists())

    def test_E02_invalid_worker(self):
        for bad in (b'',b'null',b'[{}]',b'[',b'[{"url":4}]'):
            self.worker.write_bytes(bad)
            mark=Path(str(self.worker)+'.done');mark.write_text('test')
            with self.assertRaises(ValueError):merge(self.master,self.worker)
            self.assertEqual(self.worker.read_bytes(),bad)
            self.assertEqual(self.master.read_bytes(),self.base)
            self.assertTrue(mark.exists())

        good = self.root/'valid-worker'
        good.write_bytes(encoded([row('valid')]))
        archive = Path(str(self.worker)+'.merged')
        archive.write_bytes(encoded([row('prior')]))
        with self.assertRaises(ValueError):
            merge_scraper_results([(good,self.root/'q1'),(self.worker,self.root/'q2')],
                                  self.master,extract_unique_key)
        self.assertTrue(good.exists())
        self.assertEqual(archive.read_bytes(),encoded([row('prior')]))
        self.assertEqual(self.master.read_bytes(),self.base)

    def test_E03_concurrent_merge(self):
        jobs=[]
        for i in range(4):
            p=self.root/f'w{i}';p.write_bytes(encoded([row(str(i)),row('common')]))
            jobs.append((self.master,p))
        self.assertEqual(self.group(merge,jobs),[0]*4)
        rows=json.loads(self.master.read_bytes())
        self.assertEqual(sorted(r['title'] for r in rows),['0','1','2','3','BASE','common'])

    def test_E04_crash_at_replace(self):
        self.worker.write_bytes(encoded([row('A')]))
        for after in (False,True):
            self.assertEqual(self.group(crash_merge,[(self.master,self.worker,after)]),[-signal.SIGKILL])
            self.assertTrue(self.worker.exists())
            self.assertEqual(len(json.loads(self.master.read_bytes())),2 if after else 1)
            self.assertEqual(Path(str(self.master)+'.previous').read_bytes(),self.base)
        merge(self.master,self.worker)
        self.assertEqual(len(json.loads(self.master.read_bytes())),2)

    def test_E05_commit_boundary(self):
        for when,count in [('before',0),('after',1)]:
            self.assertEqual(self.group(crash_sql,[(self.db,self.cfg,when)]),[-signal.SIGKILL])
            with store.open_store(self.db,self.cfg) as db:
                store.check(db)
                self.assertEqual(db.execute('select count(*) from receipt').fetchone(),(count,))

    def test_E06_rollback_and_constraints(self):
        with store.open_store(self.db,self.cfg) as db:
            for name,value in [('journal_mode','wal'),('synchronous',2),('foreign_keys',1)]:
                self.assertEqual(db.execute('pragma '+name).fetchone(),(value,))
            with self.assertRaises(sqlite3.IntegrityError),store.transaction(db):
                db.execute("insert into source_item values('absent',0,x'00')")
            with self.assertRaises(ValueError):store.save_result(db,'1',1,row('A'))
            with self.assertRaises(ValueError):store.save_result(db,'1',0,{})
            self.assertEqual(db.execute('select count(*) from receipt').fetchone(),(0,))
            store.check(db)

    def test_E07_concurrent_writes(self):
        for n in (1,2,4):
            path=self.root/f'{n}.sqlite'
            with store.open_store(path,self.cfg):pass
            self.assertEqual(self.group(write_many,[(path,self.cfg,k) for k in range(n)]),[0]*n)
            with store.open_store(path,self.cfg) as db:
                self.assertEqual(db.execute('select count(*) from receipt').fetchone(),(15*n,))
                store.check(db)

    def test_E08_restore(self):
        with store.open_store(self.db,self.cfg) as db:
            store.save_result(db,'1',0,row('A'))
            store.backup(self.db,self.root/'backup')
            store.save_result(db,'1',1,row('B'))
        store.restore(self.root/'backup',self.root/'restored')
        with store.open_store(self.root/'restored',self.cfg) as db:
            self.assertEqual(db.execute('select count(*) from receipt').fetchone(),(1,))
        with self.assertRaises(FileExistsError):store.restore(self.root/'backup',self.db)

    def test_E09_source_identity(self):
        self.worker.write_bytes(encoded([row('A'),row('A')]))
        sources=[(self.worker.name,'worker')]
        with store.open_store(self.db,self.cfg) as db:
            for _ in range(2):store.import_history(db,self.root,sources)
            self.assertEqual(db.execute('select count(*) from source_item').fetchone(),(2,))
            self.worker.write_bytes(b'[]')
            with self.assertRaises(ValueError):store.import_history(db,self.root,sources)
            self.assertEqual(db.execute('select count(*) from source_item').fetchone(),(2,))

    def test_E10_session_binding(self):
        with store.open_store(self.db,self.cfg):pass
        for change in [dict(output='other'),dict(workers=4),dict(query_sha256='changed'),dict(business='new')]:
            with self.assertRaises(ValueError),store.open_store(self.db,self.cfg|change):pass

    def test_E11_space_lock_and_write(self):
        self.worker.write_bytes(encoded([row('A')]))
        with patch('os.fsync',side_effect=OSError(errno.ENOSPC,'injected')):
            with self.assertRaises(OSError):merge(self.master,self.worker)
        self.assertEqual(self.master.read_bytes(),self.base)
        self.assertTrue(self.worker.exists())
        filename=str(self.master)+'.lock'
        Path(filename).write_text('stale PID')
        with lock(filename):
            with self.assertRaises(TimeoutError),lock(filename,timeout=.05):pass
        merge(self.master,self.worker)
        with store.open_store(self.db,self.cfg) as db:
            db.execute('pragma max_page_count=16')
            with self.assertRaises(sqlite3.OperationalError) as err:
                store.save_result(db,'1',0,row('X'*200000))
            self.assertEqual(err.exception.sqlite_errorcode,sqlite3.SQLITE_FULL)
            self.assertEqual(db.execute('select count(*) from receipt').fetchone(),(0,))
            with self.assertRaises(sqlite3.OperationalError):
                with store.transaction(db),store.open_store(self.db,self.cfg,timeout=.05):pass
            store.check(db)

    def test_E12_replay(self):
        self.worker.write_bytes(encoded([row('A')]))
        merge(self.master,self.worker)
        committed=self.master.read_bytes()
        merge(self.master,self.worker)
        self.assertEqual(committed,self.master.read_bytes())
        with store.open_store(self.db,self.cfg) as db:
            store.save_result(db,'1',0,row('A'));store.save_result(db,'1',0,row('A'))
            with self.assertRaises(ValueError):store.save_result(db,'1',0,row('B'))
            self.assertEqual(db.execute('select count(*) from receipt').fetchone(),(1,))
