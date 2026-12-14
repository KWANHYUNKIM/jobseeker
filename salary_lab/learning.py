"""Chronological batch evaluation. Pay is in 10,000 KRW."""
from datetime import date
from pathlib import Path
import json
import re
import numpy as np

ROLES=['백엔드|서버|backend','프론트|frontend','데이터|머신러닝|(?<![a-z])AI(?![a-z])','모바일|iOS|Android','보안|인프라','디자인|디자이너']
MIN_TEST=20
MIN_GAIN=.02

def identity(x):
    return x['key'] if x.get('key') and 'None' not in x['key'] else x.get('url') or signature(x)

def signature(x):
    return tuple(x.get(k) for k in ('company','title','career','kind','min','max'))

def accumulate(old,latest):
    by_id={identity(x):x for x in [*old,*latest]}
    by_text={}
    for x in by_id.values():
        k=signature(x)
        if k not in by_text or x['seen']<by_text[k]['seen']:
            by_text[k]=x
    return sorted(by_text.values(),key=lambda x:(x['seen'],str(identity(x))))

def features(x,model):
    c=x['career'] or ''
    m=re.search(r'(\d+)\s*(?:년|~)',c)
    title=x['title'] or ''
    if model.get('clean_company'):
        title=re.sub(re.escape(x['company']),'',title,flags=re.I)
    return [1,int(m[1])/5 if m else 0,int(bool(m)),int(c=='신입'),int('무관' in c)]+[int(bool(re.search(k,title,re.I))) for k in model['roles']]

def predict(x,m):
    return float(np.dot(features(x,m),m['coefficients']))

def eligible(x):
    try:
        return x['kind']=='고정' and bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}',x['seen'])) and date.fromisoformat(x['seen'])<=date.today()
    except (ValueError,TypeError):
        return False

def fit(train):
    model={'roles':ROLES,'clean_company':True}
    X=np.array([features(x,model) for x in train])
    y=np.array([x['min'] for x in train])
    penalty=np.eye(X.shape[1])*4
    penalty[0,0]=0
    model.update(coefficients=np.linalg.solve(X.T@X+penalty,X.T@y).tolist(),
                 firms=sorted({x['company'] for x in train}),train_until=max(x['seen'] for x in train))
    return model

def decision(previous,candidate,baseline,n):
    if n<MIN_TEST:return False,'표본 부족'
    if candidate>=baseline:return False,'중앙값 기준 미달'
    if previous is not None and (previous<=0 or candidate>previous*(1-MIN_GAIN)):return False,'개선 폭 부족'
    return True,'후보 채택'

def evaluate(rows,state,current,when):
    data=[x for x in rows if eligible(x)]
    if len(data)<MIN_TEST:return state,current,len(data)
    if state:
        after=state['through']
        test=[x for x in data if x['seen']>after and x['company'] not in current.get('firms',[])]
        if len(test)<MIN_TEST:return state,current,len(test)
        cutoff=test[0]['seen']
    else:
        cutoff=current.get('cutoff') or data[int(.8*len(data))]['seen']
        test=[x for x in data if x['seen']>=cutoff]
    exclude={x['company'] for x in test}
    train=[x for x in data if x['seen']<cutoff and x['company'] not in exclude]
    if len(train)<20 or len(test)<MIN_TEST:return state,current,len(test)
    if not state and current:
        current=dict(current,firms=sorted({x['company'] for x in train}),train_until=train[-1]['seen'])
    candidate=fit(train)
    truth=np.array([x['min'] for x in test])
    def error(m):
        return float(np.mean(np.abs(truth-[predict(x,m) for x in test])))
    old=error(current) if current else None
    new=error(candidate)
    median=float(np.median([x['min'] for x in train]))
    base=float(np.mean(np.abs(truth-median)))
    promote,reason=decision(old,new,base,len(test))
    candidate.update(mae=new,baseline=base,cutoff=cutoff)
    report=dict(when=when,cutoff=cutoff,train=len(train),test=test,old=old,new=new,base=base,median=median,
                reason=reason,promote=promote,candidate=candidate,previous=current,through=data[-1]['seen'])
    return report,candidate if promote else current,0

def display(report,active,pending,table):
    if not report:return '<section>검증 자료를 모으고 있습니다.</section>'
    def fmt(x):return '—' if x is None else f'{x:,.0f}'
    old,new,base=report['old'],report['new'],report['base']
    label='후보 채택' if report['promote'] else '기존 유지' if active else '채택 보류'
    content=f"""<section><h2>모델 교체 판단　·　{label}</h2>
    <p>{report['when']} 평가　/　{report['reason']}　/　다음 검증용 새 공고 {pending}건</p>
    <p>같은 공고에서 계산한 평균 절대 오차입니다. 값이 작을수록 좋습니다.</p>"""
    content+=table(['기존 모델','후보 모델','중앙값 기준','검증 공고'],[[fmt(old),fmt(new),fmt(base),len(report['test'])]])
    content+=f"""<p>누적 공고를 정리하고 기존 모델이 학습하지 않은 회사의 새 고정액 공고가 {MIN_TEST}건 이상 쌓이면 비교합니다. 후보 오차가 기존보다 {MIN_GAIN:.0%} 이상 줄고 중앙값 기준보다 작아야 교체합니다.</p>
    <small>첫 회차는 과거 자료 재검증입니다. 이후에는 직전 검증 종료일보다 늦은 공고를 씁니다. 검증 대상이 달라 회차 간 오차를 직접 비교하기 어렵습니다. 아래 계산 내역은 후보 기준입니다.</small></section>"""
    return content
