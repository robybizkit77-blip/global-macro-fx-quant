"""Append BoE nominal secondary tenors only after exact four-decimal overlap."""
import argparse,copy,json
from datetime import date
from hashlib import sha256
from pathlib import Path
from validation.macro.probe_boe_secondary_tenors_v1 import extract,ARCHIVE,BOE_ZIP,get
ROOT=Path(__file__).resolve().parents[2]
def need(ok,msg):
    if not ok: raise ValueError(msg)
def prepare(m,n,fetcher=get):
    out=copy.deepcopy(m);receipts=[]
    try:
        g=n["GBP"];end=g["date"];start="2026-05-29"
        need(g["quality"]=="FULL_CURRENT_OFFICIAL" and g["source"]=="Bank of England · UK nominal government zero-coupon spot curve · "+end and end<=date.today().isoformat(),"native identity")
        a,b=fetcher(ARCHIVE),fetcher(BOE_ZIP)
        hist,_=extract(a,start,end);latest,_=extract(b,start,end)
        for t in (2,5,10,25):
            for d,v in latest[t].items():
                need(d not in hist[t] or abs(hist[t][d]-v)<=1e-8,"archive/latest conflict")
                hist[t][d]=v
        need(all(max(hist[t])==end and abs(hist[t][end]-g[f"{t}Y"])<=1e-8 for t in (2,10)),"native terminal identity")
        need(all(set(hist[t])==set(hist[2]) for t in (5,10,25)),"source calendar mismatch")
        for t in (5,25):
            ident=f"GBP_RATES_2016_2026_{t}Y"
            r=next(x for x in out["GBP"] if x["id"]==ident)
            ds,vs=r["dates"],r["values"];old=dict(zip(ds,vs));h=hist[t]
            need(r["source_file"]=="GBP_RATES_2016_2026.csv" and r["category"]=="Rates" and len(old)==len(ds)==len(vs) and ds==sorted(ds) and r["last_date"]==ds[-1] and r["last_value"]==vs[-1],"legacy integrity")
            need(set(old)<=set(h),"missing legacy date")
            certified=r.get("boe_secondary_history_bridge",{}).get("legacy_rounded_dates",ds[:])
            need(all(abs(v-h[d])<=(0.00005+1e-10 if d in certified else 1e-8) for d,v in old.items()),"unreviewed historical revision")
            tail=sorted(d for d in h if d>max(old))
            if tail:
                r.update(dates=ds+tail,values=vs+[h[d] for d in tail],last_date=tail[-1],last_value=h[tail[-1]],boe_secondary_history_bridge={"source":"BoE nominal government zero-coupon spot curve","archive_sha256":sha256(a).hexdigest(),"latest_sha256":sha256(b).hexdigest(),"legacy_rounded_dates":certified,"legacy_precision_tolerance_percentage_points":0.00005,"source_as_of":end,"no_interpolation":True,"first_release_PIT_certified":False})
            receipts.append({"id":ident,"status":"READY" if tail else "NO_CHANGE","before":len(ds),"after":len(r["dates"]),"last_date":r["last_date"]})
    except (OSError,ValueError,TypeError,KeyError,StopIteration,IndexError) as e:
        out=m;receipts=[{"id":f"GBP_RATES_2016_2026_{t}Y","status":"WITHHELD","reason":str(e)} for t in (5,25)]
    return out,{"schema":"GMFQ_BOE_SECONDARY_APPEND_V1","series":receipts,"status":"READY" if any(r["status"]=="READY" for r in receipts) else "NO_CHANGE_OR_WITHHELD"}
def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--receipt",type=Path,required=True);a=p.parse_args()
    need(all(x.resolve().is_relative_to(Path("/tmp")) for x in (a.candidate,a.receipt)),"temporary outputs only")
    m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text());n=json.loads((ROOT/"live_data/sections/NATIVE_RATES_DATA.json").read_text())
    out,r=prepare(m,n);a.candidate.parent.mkdir(parents=True,exist_ok=True)
    a.candidate.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n");a.receipt.write_text(json.dumps(r,sort_keys=True)+"\n");print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
