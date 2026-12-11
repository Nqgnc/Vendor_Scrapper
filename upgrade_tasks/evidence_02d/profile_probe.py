import json,os
from pathlib import Path
import login_account as login
import run
master=Path(login.PROFILE_DIR).resolve()
assert not master.exists()
master.mkdir(parents=True)
(master/'.activated').write_text('fixture')
(master/'marker.txt').write_text('dummy')
(master/'Cache').mkdir()
assert run.is_master_profile_activated()
workers=[Path(run.prepare_worker_profile(i)).resolve() for i in (1,2)]
assert len(set(workers))==2 and all(p!=master and (p/'marker.txt').read_text()=='dummy' and not (p/'Cache').exists() for p in workers)
print(json.dumps({'master':str(master.relative_to(Path(os.environ['TEST_ROOT']))),'workers':[str(p.relative_to(Path(os.environ['TEST_ROOT']))) for p in workers]}))
