"""Check pidfd birth and cookie fences using our own isolated sentinel processes."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import uuid
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from restaurant import supervisor as s
cookie=uuid.uuid4().hex
with subprocess.Popen(["sleep","10"],env=dict(os.environ,**{s.TAG:cookie})) as own, subprocess.Popen(["sleep","10"]) as foreign:
    try:
        birth=s.stat(own.pid)[2]
        s.stop_owned(cookie,own.pid,birth+1,signal.SIGKILL)
        s.stop_owned(cookie,foreign.pid,s.stat(foreign.pid)[2],signal.SIGKILL)
        assert own.poll() is None and foreign.poll() is None
        s.stop_owned(cookie,own.pid,birth,signal.SIGKILL)
        assert own.wait(1)==-signal.SIGKILL and foreign.poll() is None
        print("PASS: stale birth and foreign cookie refused; matching identity stopped.")
    finally:
        for p in (own,foreign):
            if p.poll() is None:p.terminate()
