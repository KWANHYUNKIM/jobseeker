from pathlib import Path
import json
import base64
import learning

def run_view(report):
    details=[]
    for row in report['test']:
        model=report['candidate']
        previous=report['previous']
        details.append(dict(company=row['company'],title=row['title'],career=row['career'],seen=row['seen'],
            quote=row['quote'],actual=row['min'],prediction=learning.predict(row,model),
            before=learning.predict(row,previous) if previous else None,
            inputs=learning.features(row,model)))
    return dict(when=report['when'],start=report['cutoff'],end=report['through'],train=report['train'],
        old=report['old'],new=report['new'],median=report['median'],base=report['base'],
        status='후보 채택' if report['promote'] else '기존 유지' if report['previous'] else '채택 보류',
        reason=report['reason'],weights=report['candidate']['coefficients'],details=details)

def render(logs,rows,firms,wages,count,pending,jobs,stamp,now):
    obj=dict(runs=list(map(run_view,logs)),jobs=jobs,threshold=learning.MIN_TEST,gain=learning.MIN_GAIN,
        pending=pending,stamp=stamp,now=now,companies=len(count),five=sum(n>=5 for n in count.values()),
        rows=[{k:a.get(k) for k in ('company','career','title','min','max','kind','seen','quote')} for a in reversed(rows)],
        firms=[dict(**f,n=count[f['company_key']]) for f in firms],wages=wages,
        eligible=sum(learning.eligible(x) for x in rows))
    encoded=json.dumps(obj,ensure_ascii=False,default=str,allow_nan=False).replace('<',r'\u003c')
    base=Path(__file__).resolve().parent
    logo=base.parent/'jd-viewer/public/brand-logo-winter.jpg'
    template=(base/'dashboard.html').read_text('utf-8-sig')
    return (template.replace('__THEME__',(base/'theme.css').read_text('utf-8-sig'))
            .replace('__BRAND__',base64.b64encode(logo.read_bytes()).decode('ascii'))
            .replace('__PAYLOAD__',encoded))
