"""Read-only ECB AAA Svensson spot curve secondary-tenor audit."""
import csv,io,json,math
from datetime import date
from hashlib import sha256
from pathlib import Path
from validation.fetch_rates_eur_gbp import ECB_TMPL,get
ROOT=Path(__file__).resolve().parents[2]
def need(ok,msg):
    if not ok: raise ValueError(msg)
def parse(raw,tenor,today):
    key=f"YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_{tenor}Y"
    obs={}
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        need(r.get("KEY")==key,"ECB series identity mismatch")
        d=r["TIME_PERIOD"];v=r["OBS_VALUE"]
        need(date.fromisoformat(d).isoformat()==d and d<=today and d not in obs,"invalid date")
        if not v: continue
        v=float(v);need(math.isfinite(v) and -5<=v<=25,"invalid yield")
        obs[d]=v
    need(len(obs)>=100,"short source history")
    return obs
def main():
    m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text())
    n=json.loads((ROOT/"live_data/sections/NATIVE_RATES_DATA.json").read_text())["EUR"]
    out={}
    today=date.today().isoformat()
    for t in (2,5,10,30):
        raw=get(ECB_TMPL.format(series=f"SR_{t}Y"))
        obs=parse(raw,t,today)
        row=next(x for x in m["EUR"] if x["id"]==f"EA_ZC_{t}Y_history_EA_ZC_{t}Y")
        old=dict(zip(row["dates"],row["values"]))
        overlap=sorted(set(old)&set(obs))
        conflicts=[[d,old[d],obs[d]] for d in overlap if abs(old[d]-obs[d])>1e-8]
        out[str(t)]={"id":row["id"],"sha256":sha256(raw).hexdigest(),"source_start":min(obs),"source_end":max(obs),"source_latest":obs[max(obs)],"old_count":len(old),"overlap":len(overlap),"missing_old":sorted(set(old)-set(obs)),"conflicts":conflicts,"new_dates":sum(d>row["last_date"] for d in obs),"native_dates_match":all(d in obs and abs(obs[d]-v)<=1e-8 for d,v in zip(n[f"history{t}"]["dates"],n[f"history{t}"]["values"]) if d>="2026-01-01") if t in (2,10) else None}
    print(json.dumps({"schema":"GMFQ_ECB_SECONDARY_TENOR_AUDIT_V1","production_authorized":False,"results":out},sort_keys=True))
    need(all(out[str(t)]["native_dates_match"] for t in (2,10)),"native benchmark mismatch")
    need(all(not out[str(t)]["missing_old"] for t in (5,30)),"legacy date missing")
if __name__=="__main__":main()
