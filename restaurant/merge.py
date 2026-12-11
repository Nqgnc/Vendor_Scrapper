from contextlib import ExitStack
from pathlib import Path
import os
from .storage_io import digest, encoded, lock, publish, records, sync_dir


def merge_scraper_results(worker_files, main_file, extract_key, label="ĐỊA ĐIỂM"):
    target = Path(main_file).resolve()
    sources = [(Path(w).resolve(), Path(q).resolve()) for w, q in worker_files]
    paths = [target, Path(str(target)+".previous")]
    for w, q in sources:
        paths.extend([w, q, Path(str(w)+".merged"), Path(str(w)+".done")])
    if len(paths) != len(set(paths)):
        raise ValueError("Overlapping merge paths")
    with ExitStack() as locks:
        locks.enter_context(lock(str(target)+".lock"))
        for worker, _ in sorted(sources):
            locks.enter_context(lock(str(worker)+".lock"))
        original = target.read_bytes() if target.exists() else None
        rows = records(original) if original is not None else []
        keys = {extract_key(r["url"]) for r in rows}
        pending = []
        for worker, query in sources:
            archive = Path(str(worker)+".merged")
            if not worker.exists():
                if not archive.is_file() or original is None:
                    raise FileNotFoundError(worker)
                if any(extract_key(r["url"]) not in keys for r in records(archive.read_bytes())):
                    raise ValueError(f"Archive not reconciled: {archive}")
                continue
            raw = worker.read_bytes()
            for row in records(raw):
                key = extract_key(row["url"])
                if not key:
                    raise ValueError("Missing place identity")
                if key not in keys:
                    rows.append(row)
                    keys.add(key)
            pending.append((worker, query, archive))
        for i, row in enumerate(rows, 1):
            row["stt"] = i
        if original is None or rows != records(original):
            data = encoded(rows)
            records(data)
            if original is not None:
                publish(str(target)+".previous", original)
            publish(target, data)
        # A retry may follow a replace whose directory sync previously failed.
        sync_dir(target.parent)
        for worker, query, archive in pending:
            if archive.exists() and archive.read_bytes() != worker.read_bytes():
                previous = archive.read_bytes()
                publish(str(archive)+"."+digest(previous), previous)
            os.replace(worker, archive)
            sync_dir(worker.parent)
            query.unlink(missing_ok=True)
            Path(str(worker)+".done").unlink(missing_ok=True)
    print(f"Đã đối soát {len(rows)} bản ghi {label}: {target}")
