"""Approved same-basis secondary tenor snapshots; never rewrite core 2Y/10Y."""
import math
from datetime import date

APPROVED={'USD': {'5Y','30Y'}, 'JPY': {'5Y','30Y'}}

def eligible(currency, current, official):
    dt=str(official['date'])
    if currency not in APPROVED or date.fromisoformat(dt).isoformat()!=dt:
        return []
    if dt < current['date']:
        return []
    out=[]
    rows=current.get('tenors',[])
    for tenor in sorted(APPROVED[currency]):
        hits=[r for r in rows if r.get('tenor')==tenor]
        value=official.get(tenor)
        if len(hits)!=1 or type(value) not in (int,float) or not math.isfinite(value) or not -5<=value<=25:
            continue
        old=hits[0].get('date')
        if not isinstance(old,str): continue
        try:
            if date.fromisoformat(old).isoformat()!=old or old>=dt: continue
        except ValueError: continue
        out.append((tenor,value,dt))
    return out

def apply_secondary(currency, current, official):
    changes=eligible(currency,current,official)
    for tenor,value,dt in changes:
        row=next(r for r in current['tenors'] if r['tenor']==tenor)
        row.update(value=value,date=dt)
    return changes

def secondary_only_change(currency, before, after):
    if currency not in APPROVED or before.get('date')!=after.get('date'):
        return False
    if {k:v for k,v in before.items() if k!='tenors'}!={k:v for k,v in after.items() if k!='tenors'}:
        return False
    old=before.get('tenors',[]); new=after.get('tenors',[])
    if not isinstance(old,list) or not isinstance(new,list) or len(old)!=len(new):
        return False
    changed=0
    for a,b in zip(old,new):
        if a==b: continue
        tenor=a.get('tenor')
        if tenor not in APPROVED[currency] or sum(r.get('tenor')==tenor for r in old)!=1:
            return False
        if {k:v for k,v in a.items() if k not in ('date','value')}!={k:v for k,v in b.items() if k not in ('date','value')}:
            return False
        if (b.get('date')!=after['date'] or type(b.get('value')) not in (int,float)
                or not math.isfinite(b['value']) or not -5<=b['value']<=25):
            return False
        try:
            if date.fromisoformat(a['date'])>=date.fromisoformat(b['date']): return False
        except (KeyError,ValueError,TypeError): return False
        changed+=1
    return changed>0
