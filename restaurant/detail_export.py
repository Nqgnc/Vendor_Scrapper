"""Publish the bound experimental output at a checkpoint or at end of run."""
import argparse
import json
from pathlib import Path

from config import paths
from .detail import PROFILE, json_row
from .link_store import check_profile
from .query_queue import connection
from .storage_io import bind, digest, encoded, lock, publish, records


def export(database, *, skip_unchanged=False):
    database = Path(database).resolve()
    with connection(database) as db:
        check_profile(db, PROFILE)
        config = json.loads(db.execute("SELECT config FROM session WHERE id=1").fetchone()[0])
        output = Path(config["output"]).resolve()
        if output.suffix.lower() != ".json" or output == database or output.is_relative_to(paths.DATA) or output.is_relative_to(paths.RUNTIME):
            raise ValueError("Expected an isolated trial JSON destination")
        with lock(str(output)+".lock"):
            bind(str(output)+".publisher", dict(database=str(database), profile=PROFILE, config=config), output.exists())
            db.execute("BEGIN")
            try:
                history = db.execute("SELECT original,sha256 FROM source WHERE role='master' ORDER BY path").fetchall()
                if len(history)>1:
                    raise ValueError("Multiple historical masters require explicit reconciliation")
                rows=[]
                for original, sha in history:
                    if digest(original)!=sha:
                        raise ValueError("Historical master checksum mismatch")
                    rows = records(original)
                    for index, row in enumerate(rows):
                        rows[index] = json_row(row, index+1)
                for (payload,) in db.execute("""SELECT p.payload FROM place p
                      JOIN link_task l ON l.url=p.accepted_url
                      WHERE l.state='ACCEPTED' ORDER BY p.accepted_url"""):
                    rows.append(json_row(json.loads(payload),len(rows)+1))
            finally:
                db.rollback()
            raw=encoded(rows)
            if not (skip_unchanged and output.is_file() and output.read_bytes()==raw):
                publish(output,raw)
            return len(rows)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")
    print(export(parser.parse_args().database))
