"""Offline execution adapter for the experimental query queue."""
import multiprocessing
import os
import time
from pathlib import Path

from . import query_queue as queue


def fixture_worker(path, limit=None):
    with queue.connection(path) as db:
        count = 0
        while limit is None or count < limit:
            lease = queue.claim(db, f"fixture-{os.getpid()}")
            if lease is None:
                expiry = db.execute("SELECT min(expires) FROM task WHERE token IS NOT NULL").fetchone()[0]
                if expiry is None:
                    return
                # A crashed peer can still own its lease. Wait outside a transaction.
                time.sleep(max(0.02, min(1.0, expiry - time.time())))
                continue
            link = "fixture://" + lease.id
            queue.observe(db, lease, [link], end_marker="fixture:end-of-list")
            queue.resolve(db, lease, link, "fixture:saved")
            queue.complete(db, lease)
            count += 1
            # Give other SQLite writers a turn even with a zero-latency fixture.
            time.sleep(0.001)


def run_workers(path, workers, *, limit_per_worker=None):
    if workers < 1:
        raise ValueError("At least one worker is required")
    processes = []
    try:
        for _ in range(workers):
            proc = multiprocessing.get_context("spawn").Process(
                target=fixture_worker, args=(path, limit_per_worker))
            proc.start()
            processes.append(proc)
        for proc in processes:
            proc.join()
        if any(proc.exitcode != 0 for proc in processes):
            raise RuntimeError("Fixture worker failed; resume from the SQLite queue")
    finally:
        for proc in processes:
            if proc.is_alive():
                proc.terminate()
            proc.join()


def run_trial(directory, workers, queries, output=None):
    root = Path(directory).resolve()
    root.mkdir(parents=True, exist_ok=True)
    path = root / "queue-trial.sqlite"
    target = output or root / "fixture-output.json"
    queue.initialize(path, queries, target, "restaurant-offline-fixture-v1")
    run_workers(path, workers)
    with queue.connection(path) as db:
        counts = dict(db.execute("SELECT state,count(*) FROM task GROUP BY state"))
    print("SQLite fixture:", counts, path)
    if counts != {"COMPLETED": len(queries)}:
        raise RuntimeError("Trial contains unfinished queries")
