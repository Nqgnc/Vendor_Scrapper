"""Run invalid options with a process launch trap, in copies containing no data."""
import os,shutil,subprocess,sys,tempfile
from pathlib import Path
for root in map(Path,sys.argv[1:]):
 with tempfile.TemporaryDirectory() as tmp:
  d=Path(tmp)
  for f in root.glob('*.py'):shutil.copy2(f,d/f.name)
  for name in ('restaurant','tools','config'):
   if (root/name).is_dir():shutil.copytree(root/name,d/name)
  (d/'sitecustomize.py').write_text("import sys\ndef audit(event, args):\n if event=='subprocess.Popen': raise RuntimeError('LAUNCH TRAP')\nsys.addaudithook(audit)\n")
  for flags in (['--restaurant','--typo'],['--type','bad'],['--restaurant','--workers','four'],[]):
   res=subprocess.run([sys.executable,d/'run.py',*flags],cwd=d,capture_output=True,text=True,timeout=5,env={**os.environ,'PYTHONPATH':tmp,'PYTHONDONTWRITEBYTECODE':'1'})
   assert res.returncode==2 and 'LAUNCH TRAP' not in res.stderr and not list(d.rglob('*.json'))
   print(root.name,flags,res.returncode)
