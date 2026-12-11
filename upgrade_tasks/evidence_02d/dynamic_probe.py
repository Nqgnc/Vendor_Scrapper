import importlib.util
from pathlib import Path
for filename,symbol in [('run.py','merge_scraper_results'),('map_scraper_restaurant.py','build_full_query_list'),('login_account.py','main'),('thong_ke.py','check_file_stats'),('export_excel.py','export_json_to_excel')]:
 spec=importlib.util.spec_from_file_location('legacy_'+filename[:-3],Path(filename))
 module=importlib.util.module_from_spec(spec)
 spec.loader.exec_module(module)
 print(filename,symbol,callable(getattr(module,symbol,None)))
