#!/usr/bin/env python3
from __future__ import annotations
import importlib.util
import json
from pathlib import Path
if __package__:
    from .rates.secondary_tenors_v1 import eligible
else:
    from rates.secondary_tenors_v1 import eligible

ROOT=Path(__file__).resolve().parents[1]
VAL=ROOT/'validation'
RATES=ROOT/'live_data'/'sections'/'NATIVE_RATES_DATA.json'
REGISTRY=VAL/'RATES_SOURCE_ADAPTERS_V1_2026-10-05.json'
OUT=VAL/'RATES_UNIFIED_AUDIT_OUTPUT.json'

def load_module(name:str,path:Path):
    spec=importlib.util.spec_from_file_location(name,path)
    if spec is None or spec.loader is None: raise RuntimeError(f'cannot load {path}')
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

def compare(cur,official_date,y2,y10):
    cd=str(cur.get('date'))
    if official_date<cd:return 'SOURCE_OLDER_THAN_CURRENT'
    if official_date==cd:
        return 'NO_CHANGE' if abs(float(cur['2Y'])-float(y2))<1e-9 and abs(float(cur['10Y'])-float(y10))<1e-9 else 'SAME_DATE_VALUE_MISMATCH'
    return 'UPDATE_AVAILABLE'

def main():
    rates=json.loads(RATES.read_text()); reg=json.loads(REGISTRY.read_text())
    out={'schema':'GMFQ_RATES_UNIFIED_AUDIT_V1','status':'PASS','policy':reg['policy'],'currencies':{},'summary':{}}; failures=[]
    uj=load_module('rates_usd_jpy',VAL/'fetch_rates_usd_jpy.py')
    for c,src in [('USD',uj.parse_treasury(uj.fetch(uj.TREASURY_URL))),('JPY',uj.parse_mof(uj.fetch(uj.MOF_URL)))]:
        state=compare(rates[c],src['date'],src['2Y'],src['10Y']); out['currencies'][c]={'state':state,'coverage_mode':'LIVE_FETCH','authority':src['authority'],'official':{'date':src['date'],'2Y':src['2Y'],'10Y':src['10Y']},'current':{'date':rates[c]['date'],'2Y':rates[c]['2Y'],'10Y':rates[c]['10Y']}}
        for tenor in ('5Y','30Y'):
            if tenor in src: out['currencies'][c]['official'][tenor]=src[tenor]
        if state=='NO_CHANGE' and eligible(c,rates[c],src):
            out['currencies'][c]['state']='UPDATE_AVAILABLE'
            out['currencies'][c]['update_scope']='SECONDARY_TENORS_ONLY'
        if state in {'SOURCE_OLDER_THAN_CURRENT','SAME_DATE_VALUE_MISMATCH'}: failures.append(c)
    eg=load_module('rates_eur_gbp',VAL/'fetch_rates_eur_gbp.py'); e2=eg.ecb('SR_2Y'); e10=eg.ecb('SR_10Y')
    if e2[0]!=e10[0]: raise RuntimeError(f'ECB same-day mismatch {e2[0]} vs {e10[0]}')
    state=compare(rates['EUR'],e2[0],e2[1],e10[1]); out['currencies']['EUR']={'state':state,'coverage_mode':'LIVE_FETCH','authority':'European Central Bank','official':{'date':e2[0],'2Y':e2[1],'10Y':e10[1]},'current':{'date':rates['EUR']['date'],'2Y':rates['EUR']['2Y'],'10Y':rates['EUR']['10Y']}}
    if state in {'SOURCE_OLDER_THAN_CURRENT','SAME_DATE_VALUE_MISMATCH'}: failures.append('EUR')
    b,_=eg.boe(); state=compare(rates['GBP'],b[0],b[1],b[2]); out['currencies']['GBP']={'state':state,'coverage_mode':'LIVE_FETCH','authority':'Bank of England','official':{'date':b[0],'2Y':b[1],'10Y':b[2],'workbook':b[3],'sheet':b[4]},'current':{'date':rates['GBP']['date'],'2Y':rates['GBP']['2Y'],'10Y':rates['GBP']['10Y']}}
    if state in {'SOURCE_OLDER_THAN_CURRENT','SAME_DATE_VALUE_MISMATCH'}: failures.append('GBP')
    cad=load_module('rates_cad',VAL/'fetch_rates_cad.py'); raw=cad.get_json(cad.URL); obs=[]
    for row in raw.get('observations',[]):
        try: obs.append((row.get('d'),float(row[cad.SERIES_2Y]['v']),float(row[cad.SERIES_10Y]['v'])))
        except Exception: continue
    if not obs: raise RuntimeError('CAD: no same-day 2Y/10Y observations')
    d,y2,y10=max(obs,key=lambda x:x[0]); state=compare(rates['CAD'],d,y2,y10); out['currencies']['CAD']={'state':state,'coverage_mode':'LIVE_FETCH','authority':'Bank of Canada','official':{'date':d,'2Y':y2,'10Y':y10},'current':{'date':rates['CAD']['date'],'2Y':rates['CAD']['2Y'],'10Y':rates['CAD']['10Y']}}
    if state in {'SOURCE_OLDER_THAN_CURRENT','SAME_DATE_VALUE_MISMATCH'}: failures.append('CAD')
    aud=load_module('rates_aud',VAL/'fetch_rates_aud.py'); a=aud.latest(); state=compare(rates['AUD'],a['date'],a['2Y'],a['10Y']); out['currencies']['AUD']={'state':state,'coverage_mode':'LIVE_FETCH','authority':a['authority'],'official':{'date':a['date'],'2Y':a['2Y'],'10Y':a['10Y'],'series_2Y':a['series_2Y'],'series_10Y':a['series_10Y'],'source_url':a['source_url'],'source_format':a.get('source_format','RBA_F2_OFFICIAL_CSV'),'publication_date':a['publication_date']},'current':{'date':rates['AUD']['date'],'2Y':rates['AUD']['2Y'],'10Y':rates['AUD']['10Y']},'publication_cadence':a['publication_cadence']}
    if state in {'SOURCE_OLDER_THAN_CURRENT','SAME_DATE_VALUE_MISMATCH'}: failures.append('AUD')
    # Manual-only RBNZ source: verify reviewed registry AND both independent
    # published-table records. An advancing date is never auto-approved.
    from check_nzd_rates_reviewed_snapshot_v1 import validate as validate_nzd
    meta=reg['currencies']['NZD']
    try:
        nz_review=validate_nzd(rates,reg)
        state='NO_CHANGE'
        nz_reason=('Exact reconciled same-benchmark HTML/XLSX observation; no PIT/Core promotion' if nz_review.get('source_access','').startswith('HTML_XLSX_RECONCILED') else meta.get('reason'))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        state='CURRENT_SNAPSHOT_REGISTRY_MISMATCH'
        nz_review=None
        nz_reason=str(exc)
    out['currencies']['NZD']={
        'state':state,'coverage_mode':'OFFICIAL_SOURCE_LAG_ASSERTION',
        'authority':meta['authority'],
        'official_contract_snapshot':nz_review['as_of'] if nz_review else meta['current_snapshot'],
        'current':{'date':rates['NZD']['date'],'2Y':rates['NZD']['2Y'],'10Y':rates['NZD']['10Y']},
        'review_contract':nz_review,
        'reason':nz_reason,
        'runner_access':nz_review['source_access'] if nz_review else 'REVIEW_REQUIRED',
    }
    if state!='NO_CHANGE': failures.append('NZD')
    chf=reg['currencies']['CHF']; out['currencies']['CHF']={'state':'WITHHOLD','coverage_mode':'OFFICIAL_CUBE_LAST_PUBLISHED_DATE_NO_ADVANCE','authority':chf['authority'],'last_validated_snapshot':chf['last_validated_snapshot'],'current':{'date':rates['CHF']['date'],'2Y':rates['CHF']['2Y'],'10Y':rates['CHF']['10Y']},'reason':chf['reason']}
    states={c:v['state'] for c,v in out['currencies'].items()}; out['summary']={'live_fetch_count':sum(v['coverage_mode']=='LIVE_FETCH' for v in out['currencies'].values()),'cadence_or_lag_assertion_count':sum(v['coverage_mode'] in {'OFFICIAL_CADENCE_ASSERTION','OFFICIAL_SOURCE_LAG_ASSERTION'} for v in out['currencies'].values()),'withheld_count':sum(v['state']=='WITHHOLD' for v in out['currencies'].values()),'updates_available':[c for c,s in states.items() if s=='UPDATE_AVAILABLE'],'no_change':[c for c,s in states.items() if s=='NO_CHANGE'],'withheld':[c for c,s in states.items() if s=='WITHHOLD'],'failures':failures}
    if failures: out['status']='FAIL'
    OUT.write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n'); print(json.dumps(out,indent=2,ensure_ascii=False)); return 2 if failures else 0
if __name__=='__main__': raise SystemExit(main())
