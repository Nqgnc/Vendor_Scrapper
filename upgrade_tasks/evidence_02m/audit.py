"""Independent end-state, decision and timeline checks on the stored offline evidence."""
from collections import Counter
import json
from pathlib import Path
E=Path(__file__).resolve().parent

def case(name):
    return json.loads((E/f"{name}.jsonl").read_bytes()),json.loads((E/f"M-{name}-timeline.json").read_bytes())
def launches(t):
    return Counter(x["part"] for s in t["status"] for x in s["recovery"] if x["event"]=="launch")
def scopes(r):
    return [a[1] for a in r["actions"]]
def events(t):
    return [x for s in t["status"] for x in s["recovery"]]

for mode,scope,count in (("browser","browser",1),("renderer","page",1),("before","worker",2),
                         ("detail","worker",2),("during","worker",2),("link-tx","worker",2),("link-after","worker",2)):
    r,t=case(mode)
    assert r["codes"]==[0] and scopes(r)==[scope] and launches(t)==Counter({0:count,1:1,2:1,3:1})
    assert not r["live"] and r["zombies"]==0
    print(mode,"PASS",launches(t))
r,t=case("double")
first=min(e["at"] for e in r["injections"])
end=min(e["at"]+gap for e,gap in zip(r["injections"],r["gap"]))
peers={p:sum(first<x["at"]<end and x["event"] in ("query","link") for x in t["events"][str(p)]) for p in (2,3)}
assert launches(t)==Counter({0:2,1:2,2:1,3:1}) and all(peers.values())
print("Two healthy partitions continued between injection and replacement",peers)
for mode,reason in (("heartbeat","heartbeat expired"),("hang","main deadline exceeded"),("callback","main deadline exceeded")):
    r,t=case(mode)
    x=next(x for x in events(t) if x.get("reason")==reason)
    if mode!="heartbeat":assert x["heartbeat"]>x["activity"]["at"]+2
    print(mode,reason,"heartbeat advance",round(x["heartbeat"]-x["activity"]["at"],3))
r,t=case("repairhang")
assert scopes(r)==["browser","worker"] and r["codes"]==[0]
r,t=case("restriction")
assert launches(t)[0]==1 and r["codes"]==[2]
for mode,scope in (("budget","worker"),("pagebudget","page"),("browserbudget","browser")):
    r,t=case(mode)
    assert scopes(r)==[scope] and r["codes"]==[4,4]
    assert not any(x["event"]=="launch" and x["part"]==0 for x in t["status"][-1]["recovery"])
    print(mode,"PASS across manual Resume")
for mode,code in (("lock",0),("config",3),("storage",4),("terminal",0),("dual",0)):
    r,t=case(mode)
    assert scopes(r)==[] and r["codes"]==[code]
for mode in ("fence","fence-link"):
    r,t=case(mode)
    assert r["live_fences"]==1
    print(mode,"stale write rejected during replacement's active lease")
print("All persisted assertions passed")
