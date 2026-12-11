"""Dedicated test parent for inherited, older Playwright tests that launch browsers directly."""
import ctypes
import os
import subprocess
import sys
import time

if ctypes.CDLL(None).prctl(36,1,0,0,0):raise RuntimeError("subreaper unavailable")
p=subprocess.run(sys.argv[1:])
count=0
deadline=time.monotonic()+4
while time.monotonic()<deadline:
    try:pid,_=os.waitpid(-1,os.WNOHANG)
    except ChildProcessError:break
    if pid:count+=1
    else:time.sleep(.05)
else:raise RuntimeError("test descendant still running")
print("Test parent reaped",count,"adopted descendants",file=sys.stderr)
sys.exit(p.returncode)
