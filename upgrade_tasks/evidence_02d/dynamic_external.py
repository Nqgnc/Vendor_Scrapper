"""Test direct file loading, including calls, in an interpreter without the repo on sys.path."""
import importlib.util
from pathlib import Path
import sys,tempfile,json
root=Path(sys.argv[1])
def load(filename):
 spec=importlib.util.spec_from_file_location('legacy_'+filename[:-3],root/filename)
 module=importlib.util.module_from_spec(spec)
 spec.loader.exec_module(module)
 return module
initial=list(sys.path)
with tempfile.TemporaryDirectory() as tmp:
 w=load('map_scraper_restaurant.py')
 assert len(w.build_full_query_list())==9310
 assert load('run.py').split_list([1,2,3],2)==[[1,2],[3]]
 import asyncio
 assert asyncio.iscoroutinefunction(load('login_account.py').main)
 p=Path(tmp)/'mock.json';p.write_text('[{"title":"Restaurant fixture"}]')
 load('thong_ke.py').check_file_stats(str(p),'fixture')
 assert load('export_excel.py').export_json_to_excel(str(p),str(p.with_suffix('.xlsx')))
 assert p.with_suffix('.xlsx').is_file()
 assert initial==sys.path
 print('PASS 5/5, retained module objects and original sys.path')
