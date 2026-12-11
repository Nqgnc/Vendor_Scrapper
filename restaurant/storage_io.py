"""Durable local JSON writes and bounded inter-process advisory locks."""
from contextlib import contextmanager
import errno
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def sync_dir(directory):
    if os.name != "nt":
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def publish(path, data):
    """Stage in the destination directory. The old name survives any pre-replace error."""
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix="."+path.name+".", suffix=".tmp", delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        if tmp.read_bytes() != data:
            raise OSError("Staged bytes differ")
        os.replace(tmp, path)
        sync_dir(path.parent)
    finally:
        tmp.unlink(missing_ok=True)


def write_json(path, value):
    publish(path, encoded(value))


FIELDS = {"stt", "title", "cuisineType", "email", "phone", "address", "url",
          "totalScore", "website", "facebook", "instagram", "source"}


def records(raw):
    rows = json.loads(raw)
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON array")
    for i, row in enumerate(rows):
        if (not isinstance(row, dict) or set(row) != FIELDS or type(row["stt"]) is not int
                or not all(isinstance(row[k], str) for k in FIELDS - {"stt"})
                or not row["url"].strip()):
            raise ValueError(f"Invalid restaurant record at offset {i}")
    return rows


@contextmanager
def lock(path, timeout=5):
    """A stable inode; kernel releases ownership even if the process dies."""
    with open(path, "a+b") as stream:
        fd = stream.fileno()
        if os.name == "nt":
            import msvcrt
            def acquire():
                stream.seek(0)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            def acquire():
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        deadline = time.monotonic() + timeout
        while True:
            try:
                acquire()
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN):
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Busy: {path}") from exc
                time.sleep(.05)
        yield


def bind(path, config, has_state):
    """Caller owns the corresponding run/worker lock."""
    path = Path(path)
    if path.exists():
        previous = json.loads(path.read_bytes())
        if previous != config:
            raise ValueError(f"Cấu hình checkpoint không khớp ({path}); kiểm tra output, query và worker.")
    elif has_state:
        raise ValueError(f"Trạng thái cũ thiếu manifest {path}; cần đối soát trên bản sao.")
    else:
        write_json(path, config)
