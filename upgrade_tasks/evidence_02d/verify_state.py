from pathlib import Path
import json,hashlib,subprocess,sys,csv,tempfile,os
ROOT=Path(__file__).resolve().parents[2]
os.chdir(ROOT)
sys.path.insert(0,str(ROOT))
from restaurant.queries import build_full_query_list
def h(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(*args):return subprocess.run(args,capture_output=True)
q=build_full_query_list();raw=json.dumps(q,ensure_ascii=False,separators=(',',':')).encode()
assert raw==Path('upgrade_tasks/evidence_02a/query_baseline.json').read_bytes() and len(q)==len(set(q))==9310
files=[]
for s in Path('/workspace/Vendor_Scrapper_backup_02d/before.sha256').read_text().splitlines():
 old,name=s.split('  ',1);p=Path(name)
 if h(p)!=old:files.append(str(p))
wrappers={'map_scraper_restaurant.py','run.py','login_account.py','thong_ke.py','export_excel.py'}
assert set(files)==wrappers,files
inventory=list(csv.DictReader(open('upgrade_tasks/evidence_02a/file_inventory.csv')))
unknown=[r for r in inventory if r['Phân loại']=='UNKNOWN']
assert len(unknown)==8 and all(h(x['Đường dẫn'])==x['SHA256 trước Task'] for x in unknown)
base=json.load(open('upgrade_tasks/evidence_02a/data_baseline.json'))
matched=[]
for r in base['files']:
 name=r['path'];p=Path(name)
 if name=='data_restaurants.json':p=Path('data')/name
 elif p.parts[0] in ('crawl_data','Flag_Worker','links_workers'):p=Path('runtime')/name
 else:continue
 if p.exists():assert h(p)==r['sha256'];matched.append([str(p),h(p)])
assert len(matched)==7
assert len(json.load(open('data/data_restaurants.json')))==14711
important=[Path('run.py'),Path('data/data_restaurants.json'),*Path('restaurant').glob('*.py'),*Path('tools').glob('*.py'),*Path('config').glob('*.py'),*Path('tests').rglob('*.py')]
important += [Path(p) for p,_ in matched]+[p for p in Path('upgrade_tasks').rglob('*') if p.is_file() and '__pycache__' not in p.parts]
for p in important:assert run('git','check-ignore','--no-index',str(p)).returncode==1,p
for p in ['runtime/run.log','runtime/chrome_profile_master/test','a.tmp','a.lock','__pycache__/test.pyc']:
 assert run('git','check-ignore','--no-index',p).returncode==0,p
for r in unknown:assert run('git','ls-files','--error-unmatch',r['Đường dẫn']).returncode==0
print(json.dumps(dict(query=hashlib.sha256(raw).hexdigest(),count=len(q),originals=78,unchanged=78-len(files),intended_changes=files,unknown=len(unknown),data=matched,gitignore_checked=len(important),ignored_patterns=5),indent=2,ensure_ascii=False))
