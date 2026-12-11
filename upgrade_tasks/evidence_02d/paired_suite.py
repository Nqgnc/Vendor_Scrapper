"""Run with project venv, passing the extracted 02B root and current 02C root."""
import json,os,shutil,signal,subprocess,sys,tempfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
Q=['Q1','Q2','Q3','Q4']
def read(p):return json.loads(p.read_text())
def write(p,data):p.write_text(json.dumps(data,ensure_ascii=False))
def lines(p):return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
def link(q):return f'https://www.google.com/maps/place/{q}/?query_place_id={q}'

def execute(version,source):
    results={}
    with tempfile.TemporaryDirectory(prefix='02D regression ') as temp:
        root=Path(temp)/'project with spaces';root.mkdir()
        outside=Path(temp)/'foreign cwd';outside.mkdir()
        for p in source.glob('*.py'):shutil.copy2(p,root/p.name)
        modern=version=='02C'
        if modern:
            for sub in ('restaurant','tools','config'):shutil.copytree(source/sub,root/sub)
        shutil.copy2(HERE/'fixture_hook.py',root/'sitecustomize.py')
        shutil.copy2(HERE/'driver.py',root/'driver.py')
        runtime=root/'runtime' if modern else root
        data=root/'data' if modern else root
        data.mkdir(exist_ok=True);runtime.mkdir(exist_ok=True)
        flags=runtime/'Flag_Worker';links=runtime/'links_workers';crawl=runtime/'crawl_data'
        master=data/'data_restaurants.json'
        trace=root/'trace';trace.mkdir()
        def reset():
            for folder in (flags,links,crawl,trace):
                if folder.exists():shutil.rmtree(folder)
                folder.mkdir()
            master.unlink(missing_ok=True)
        logfile=HERE/f'cli-{version}.log'
        logfile.write_text('')
        def cmd(args,cwd=None,interrupt=False,ok=True):
            env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(root),TRACE=str(trace),PLAYWRIGHT_BROWSERS_PATH='/workspace/.vendor-scrapper/browsers')
            env['TEST_ROOT']=str(root)
            if interrupt:env['INTERRUPT']='1'
            with logfile.open('a') as f:
                print('CMD',args,'cwd', 'root' if cwd in (root,None) else 'external',file=f,flush=True)
                p=subprocess.Popen([sys.executable,*args],cwd=cwd or root,env=env,stdout=f,stderr=f,start_new_session=True)
                try:code=p.wait(timeout=75)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid,signal.SIGKILL);p.wait();raise
            if ok:assert code==0,(version,args,code)
            return code
        def run(n,*args,cwd=None):
            cmd([str(root/'driver.py'),'--scrape','--restaurant','--workers',str(n),'--no-auth',*args],cwd=cwd)
        def titles(p):return [row['title'] for row in read(p)]
        for n in (1,2,4):
            reset();run(n)
            workers=lines(trace/'workers')
            parts=[list(reversed(Q[i*4//n:(i+1)*4//n])) if i%2 else Q[i*4//n:(i+1)*4//n] for i in range(n)]
            workers.sort(key=lambda w:w['output'])
            assert [w['queries'] for w in workers]==parts
            for i,x in enumerate(workers,1):
                assert not Path('/proc',str(x['pid'])).exists()
                assert Path(x['output']).name==f'data-scraper-restaurant-{i}.json'
                fl=read(flags/f'flag_restaurant_worker{i}.json')
                assert fl['current_step']=='completed' and set(fl['processed_keys'])==set(parts[i-1])
                assert len(read(links/f'links_restaurant_worker{i}.json'))==len(parts[i-1])
                assert len(read(crawl/f'data-scraper-restaurant-{i}.json.merged'))==len(parts[i-1])
            rows=read(master)
            for idx,row in enumerate(rows,1):
                q=row['title'].split()[-1]
                assert row==dict(stt=idx,title='Nhà hàng '+q,cuisineType='Restaurant',email='',phone='0912345678',address='Địa chỉ '+q,url=f'https://www.google.com/maps/search/?api=1&query=Nhà%20hàng%20{q}&query_place_id={q}',totalScore='',website='https://fixture.invalid/',facebook='',instagram='',source=''),row
            assert set(titles(master))=={'Nhà hàng '+q for q in Q} and len(rows)==4
            assert sorted(lines(trace/'visits'))==sorted([[kind,q] for kind in ('query','detail') for q in Q])
            assert not (trace/'unexpected').exists()
            results[f'workers_{n}']=dict(parts=parts,rows=rows,pids=len(workers),exited=n)
        run(4);assert len(lines(trace/'visits'))==8 and len(read(master))==4
        results['completed_resume']={'visits_added':0,'rows':4}
        other=root/'new total.json'
        run(4,'--output',str(other));results['changed_output']=len(read(other))
        relative='relative total.json';run(4,'--output',relative,cwd=outside if modern else root)
        assert (root/relative).is_file() and not (outside/relative).exists()
        results['relative_output']=len(read(root/relative))
        reset()
        queries=root/'fixture queries.json';write(queries,Q)
        worker=crawl/'data-scraper-restaurant-1.json'
        def direct(interrupt=False):
            cmd([str(root/'map_scraper_restaurant.py'),str(worker),str(queries),str(master),'100','--no-auth'],interrupt=interrupt)
        # On-disk prefix after finishing two searches, before any details.
        write(flags/'flag_restaurant_worker1.json',{'worker_id':'1','step_1':{'last_query_index':1,'completed':False},'step_2':{},'processed_keys':[]})
        write(links/'links_restaurant_worker1.json',[link(q) for q in Q[:2]])
        direct(interrupt=True)
        visits=lines(trace/'visits')
        assert visits==[['query','Q3'],['query','Q4'],['detail','Q1']],visits
        assert len(read(worker))==1 and not Path(str(worker)+'.done').exists()
        before=read(flags/'flag_restaurant_worker1.json')
        assert before['step_2']['last_link_index']==0 and before['current_step']!='completed'
        direct();assert len(read(worker))==4 and Path(str(worker)+'.done').exists()
        assert lines(trace/'visits')[3:]==[['detail',q] for q in Q[1:]]
        results['interruption']=dict(first=visits,resumed=lines(trace/'visits')[3:],index=0)
        run(1);assert len(read(master))==4 and len(lines(trace/'visits'))==6
        results['unmerged']={'recovered':4,'new_visits':0}
        # W1 finished its slice in a 2-worker job; W2 has no state yet.
        reset();write(queries,Q[:2]);direct()
        run(1)
        results['changed_workers']=titles(master)
        # Known P0 on deliberately corrupted fixture only.
        reset();master.write_text('[{"title":"BASE"}')
        run(1);results['corrupt_master']=titles(master)
        # T20b: valid worker output containing no records and invalid existing master.
        empty=crawl/'empty.json';write(empty,[])
        master.write_text('[{"title":"BASE"}')
        cmd(['-c','import run,map_scraper_restaurant as m,sys; run.merge_scraper_results([(sys.argv[1],sys.argv[2])],sys.argv[3],m.extract_unique_key)',str(empty),str(root/'dummy-query'),str(master)])
        results['corrupt_empty_worker']=read(master)
        for name in ('absolute','relative'):
            reset()
            dest=root/f'{name} fresh.json'
            run(1,'--output',str(dest) if name=='absolute' else dest.name,cwd=outside if modern else root)
            assert len(read(dest))==4 and not master.exists()
            results['fresh_'+name]=titles(dest)
        shutil.copy2(dest,master)
        cmd([str(HERE/'profile_probe.py')],cwd=outside if modern else root)
        results['profile']='2 dummy copies'

        cmd([str(root/'export_excel.py'),'restaurant'])
        import openpyxl
        wb=openpyxl.load_workbook(data/'Danh_sach_Nha_hang.xlsx',read_only=True)
        results['xlsx']=[wb.active.max_row,wb.active.max_column];wb.close()
        cmd([str(root/'thong_ke.py')])
        assert not list(outside.iterdir())
    return results
if __name__=='__main__':
 for version,source in zip(('02B','02C'),sys.argv[1:],strict=True):
    write(HERE/f'paired-{version}.json',execute(version,Path(source).resolve()))
    print(version,'finished',flush=True)
