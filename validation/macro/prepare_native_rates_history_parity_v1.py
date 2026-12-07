"""Append validated native 2Y/10Y history to the matching legacy Macro rows.
Only full exact overlap on the same issuer/basis. No interpolation or PIT promotion.
"""
import argparse,copy,json,math,re
from datetime import date
from hashlib import sha256
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
MACRO=ROOT/"live_data/sections/MACRO_SERIES.json"
NATIVE=ROOT/"live_data/sections/NATIVE_RATES_DATA.json"
SOURCES={"GBP":"Bank of England · UK nominal government zero-coupon spot curve · ",
         "JPY":"Japan Ministry of Finance · JGB Interest Rate · ",
         "CAD":"Bank of Canada · benchmark Government of Canada bond yields · "}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def norm(x):
    m=re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})",str(x))
    need(m is not None,"invalid daily date")
    return date(*map(int,m.groups())).isoformat()
def series(h):
    ds=h["dates"];vs=h["values"]
    need(len(ds)==len(vs) and len(ds)>0,"invalid series length")
    need(h["last_date"]==ds[-1] and h["last_value"]==vs[-1],"terminal mismatch")
    out={}
    for d,v in zip(ds,vs):
        p=norm(d)
        need(p not in out and type(v) in (float,int) and math.isfinite(v) and abs(v)<=50,"invalid/duplicate yield")
        out[p]=v
    # Some legacy Native historical rows are stored in nonchronological order;
    # exact overlap and sorted unique dates govern the bridge, not raw ordering.
    need(norm(ds[-1])==max(out),"terminal date not maximum")
    return out
def prepare(macro,native,asof):
    out=copy.deepcopy(macro);receipts=[]
    for c,source in SOURCES.items():
        ids=[f"{c}_RATES_2016_2026_{t}Y" for t in (2,10)]
        staged=[]
        try:
            n=native[c];day=norm(n["date"])
            need(n["quality"]=="FULL_CURRENT_OFFICIAL" and n["source"]==source+day,"native issuer/basis not certified")
            need(day<=asof,"future native observation")
            for t,ident in zip((2,10),ids):
                hits=[r for r in out[c] if r["id"]==ident]
                need(len(hits)==1,"unique macro row required")
                row=hits[0];need(row["source_file"]==f"{c}_RATES_2016_2026.csv" and row["category"]=="Rates","legacy row identity changed")
                old=series(row);h=n[f"history{t}"];new=series(h)
                need(len(old)>=82 and set(old)<=set(new),"insufficient full historical overlap")
                need(all(abs(v-new[d])<=1e-8 for d,v in old.items()),"overlap conflict")
                need(max(new)==day and n[f"{t}Y"]==h["last_value"],"native terminal mismatch")
                dates=sorted(d for d in new if d>max(old))
                q=copy.deepcopy(row)
                if dates:
                    q["dates"]+=dates;q["values"] += [new[d] for d in dates]
                    q["last_date"]=dates[-1];q["last_value"]=new[dates[-1]]
                    q["native_rates_history_bridge"]={"source":source.strip(),"source_section":"NATIVE_RATES_DATA",
                       "source_history":f"history{t}","source_as_of":day,
                       "source_history_sha256":sha256(json.dumps(h,sort_keys=True).encode()).hexdigest(),
                       "verified_overlap":len(old),"appended_count":len(dates),
                       "coverage":"OBSERVED_NATIVE_DATES_ONLY_NO_INTERPOLATION","first_release_PIT_certified":False}
                staged.append((row,q,{"id":ident,"status":"READY" if dates else "NO_CHANGE","before":max(old),"after":q["last_date"],"appended":len(dates),"overlap":len(old)}))
            need(staged[0][2]["after"]==staged[1][2]["after"],"paired history endpoint mismatch")
            for row,q,receipt in staged:row.update(q);receipts.append(receipt)
        except (ValueError,TypeError,KeyError,IndexError) as e:
            receipts.extend({"id":i,"status":"WITHHELD","reason":str(e)} for i in ids)
    return out,{"schema":"GMFQ_NATIVE_RATES_HISTORY_PARITY_V1","series":receipts,
        "status":"READY" if any(r["status"]=="READY" for r in receipts) else "NO_CHANGE_OR_WITHHELD",
        "first_release_PIT_certified":False,"affects_fx_core":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--receipt",type=Path,required=True);a=p.parse_args()
    need(all(x.resolve().is_relative_to(Path("/tmp")) for x in (a.candidate,a.receipt)),"temporary outputs only")
    m=json.loads(MACRO.read_text());n=json.loads(NATIVE.read_text())
    out,r=prepare(m,n,date.today().isoformat())
    a.candidate.parent.mkdir(parents=True,exist_ok=True)
    a.candidate.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
    a.receipt.write_text(json.dumps(r,sort_keys=True)+"\n");print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
