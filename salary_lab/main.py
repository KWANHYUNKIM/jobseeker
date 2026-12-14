from pathlib import Path
import sys, json, re, time, subprocess, os, html
from datetime import datetime
from collections import Counter
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
root=Path(__file__).resolve().parents[1]
out=root/'backend/var/salary_lab'
out.mkdir(exist_ok=True,parents=True)
source=root/'jd-viewer/public/all_jobs_enriched.json'
def build():
    sys.path[:0]=[str(root/'backend'),str(root/'catch_capture')]
    from crawlers.crawl_company_facts import posting_salary,load_jobs,co_norm
    from app.db.session import fetch_all
    stamp=source.stat().st_mtime
    jobs=load_jobs();rows=[];seen=set()
    for j in jobs:
        company=co_norm(j.get('company'))
        if not company:continue
        a=posting_salary(j)
        if not a:continue
        key=(company,a['title'],a['min'],a['max'],a['career'],a['kind'])
        if key in seen:continue
        seen.add(key)
        rows.append(dict(company=company,**a))
    import learning
    def read(path,fallback):
        return json.loads(path.read_text('utf8')) if path.exists() else fallback
    latest=rows
    history=out/'history'
    prior=read(out/'candidates.json',[])
    if not (out/'cycle.json').exists():
        for f in sorted(history.glob('*.json')):
            prior=learning.accumulate(prior,read(f,[]))
    rows=learning.accumulate(prior,latest)
    count=Counter(x['company'] for x in rows)
    firms=fetch_all('select company_key,name,nps_annual_est,nps_month,wanted_avg_pay from company_fact order by name')
    wages=fetch_all("select year,occ_name,career,annual_pay from market_wage where year=(select max(year) from market_wage) order by occ_name,case career when '1년미만' then 1 when '1~3년미만' then 2 when '3~5년미만' then 3 when '5~10년미만' then 4 when '10년이상' then 5 else 6 end")
    cycle=read(out/'cycle.json',{})
    old=cycle.get('active',read(out/'model.json',{}))
    report,active,pending=learning.evaluate(rows,cycle.get('report'),old,datetime.now().strftime('%Y-%m-%d %H:%M'))
    from dashboard import render
    stamptext=datetime.now().strftime('%Y-%m-%d %H:%M')
    if source.stat().st_mtime!=stamp: raise RuntimeError('source changed')
    archive=out/'rounds'
    archive.mkdir(exist_ok=True)
    if report:
        version=archive/(report['through']+'.json')
        if not version.exists():
            tmp=version.with_suffix('.tmp')
            tmp.write_text(json.dumps(report,ensure_ascii=False),'utf8')
            tmp.replace(version)
    logs=[read(f,{}) for f in sorted(archive.glob('*.json'),reverse=True)]
    page=render(logs,rows,firms,wages,count,pending,len(jobs),datetime.fromtimestamp(stamp).strftime('%Y-%m-%d %H:%M'),stamptext)
    if source.stat().st_mtime!=stamp: raise RuntimeError('source changed')
    for fn,content in [('candidates.json',json.dumps(rows,ensure_ascii=False)),('cycle.json',json.dumps(dict(active=active,report=report))),('model.json',json.dumps(active)),('index.html',page)]:
        tmp=out/(fn+'.tmp');tmp.write_text(content,'utf8');tmp.replace(out/fn)
    history=out/'history';history.mkdir(exist_ok=True)
    snap=history/(str(int(stamp*1000))+'.json')
    if not snap.exists():snap.write_text(json.dumps(latest,ensure_ascii=False),'utf8')
    print('Built salary report',stamptext,len(rows),len(logs))
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('Host') not in ('127.0.0.1:8775','localhost:8775') or self.path!='/':return self.send_error(404)
        data=(out/'index.html').read_bytes()
        self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Frame-Options','DENY');self.end_headers();self.wfile.write(data)
def refresh():
    while True:
        time.sleep(900)
        try:
            if source.stat().st_mtime>(out/'index.html').stat().st_mtime or time.time()-(out/'index.html').stat().st_mtime>86400:
                subprocess.run([sys.executable,__file__,'build'],timeout=240,check=True)
        except Exception as e:print(type(e).__name__,flush=True)
if __name__=='__main__':
    if 'serve' in sys.argv:
        import threading
        if not (out/'index.html').exists():build()
        threading.Thread(target=refresh,daemon=True).start()
        ThreadingHTTPServer(('127.0.0.1',8775),Handler).serve_forever()
    else:build()
