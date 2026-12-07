"""Append full official MOF secondary-tenor observations, preserving exact legacy overlap."""
import argparse,copy,json
from datetime import date,timedelta
from hashlib import sha256
from pathlib import Path
from validation.rates.probe_usd_jpy_secondary_histories_v1 import extract,MOF_HISTORY_URL,MOF_URL,fetch
ROOT=Path(__file__).resolve().parents[2]
def need(ok,msg):
    if not ok:raise ValueError(msg)
def prepare(macro,native,archive,current):
    out=copy.deepcopy(macro);receipts=[]
    try:
        hist=extract(archive,"JPY");cur=extract(current,"JPY")
        n=native["JPY"]
        need(n["quality"]=="FULL_CURRENT_OFFICIAL" and n["source"]=="Japan Ministry of Finance · JGB Interest Rate · "+n["date"],"native issuer/basis mismatch")
        cutoff=n["date"];staged=[]
        for t in (5,30):
            h,c=hist[t],cur[t];shared=set(h)&set(c)
            need(all(abs(h[d]-c[d])<=1e-8 for d in shared),"official archive/current conflict")
            if not shared:
                prev=date.fromisoformat(max(h));first=date.fromisoformat(min(c))
                need(0<(first-prev).days<=7 and prev.strftime("%Y-%m")==(first.replace(day=1)-timedelta(days=1)).strftime("%Y-%m"),"nonconsecutive official archive rollover")
            merged={**h,**c}
            ident=f"JPY_RATES_2016_2026_{t}Y"
            hits=[r for r in out["JPY"] if r["id"]==ident]
            need(len(hits)==1,"unique legacy tenor required");row=hits[0]
            need(row["source_file"]=="JPY_RATES_2016_2026.csv" and row["category"]=="Rates","legacy identity mismatch")
            ds,vs=row["dates"],row["values"];old=dict(zip(ds,vs))
            need(len(old)==len(ds)==len(vs) and ds==sorted(ds) and row["last_date"]==ds[-1] and row["last_value"]==vs[-1],"legacy integrity")
            need(len(old)>=82 and set(old)<=set(merged) and all(abs(v-merged[d])<=1e-8 for d,v in old.items()),"full exact MOF overlap required")
            snap=[x for x in n["tenors"] if x["tenor"]==f"{t}Y"]
            need(len(snap)==1 and snap[0]["date"]==cutoff and cutoff in merged and abs(snap[0]["value"]-merged[cutoff])<=1e-8,"native secondary tenor snapshot mismatch")
            need(cutoff>=max(old),"native cutoff regression")
            need(not any(min(old)<=d<=max(old) and d not in old for d in merged),"unexpected legacy interior gap")
            tail=sorted(d for d in merged if max(old)<d<=cutoff)
            q=copy.deepcopy(row)
            if tail:
                q["dates"]+=tail;q["values"] += [merged[d] for d in tail];q["last_date"]=tail[-1];q["last_value"]=merged[tail[-1]]
                q["mof_official_history_bridge"]={"source":"Japan Ministry of Finance · JGB Interest Rate","archive_url":MOF_HISTORY_URL,"current_url":MOF_URL,
                    "archive_sha256":sha256(archive).hexdigest(),"current_sha256":sha256(current).hexdigest(),
                    "archive_end":max(h),"current_start":min(c),"native_cutoff":cutoff,"exact_overlap":len(old),
                    "appended":len(tail),"first_release_PIT_certified":False,"no_interpolation":True}
            staged.append((row,q,{"id":ident,"status":"READY" if tail else "NO_CHANGE","before":max(old),"after":q["last_date"],"appended":len(tail),"overlap":len(old)}))
        need(all(r[2]["after"]==cutoff for r in staged),"secondary tenor endpoint mismatch")
        for row,q,r in staged:row.update(q);receipts.append(r)
    except (ValueError,TypeError,KeyError,IndexError,RuntimeError) as e:
        receipts=[{"id":f"JPY_RATES_2016_2026_{t}Y","status":"WITHHELD","reason":str(e)} for t in (5,30)]
    return out,{"schema":"GMFQ_JPY_SECONDARY_OFFICIAL_HISTORY_V1","series":receipts,"status":"READY" if any(r["status"]=="READY" for r in receipts) else "NO_CHANGE_OR_WITHHELD","first_release_PIT_certified":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--receipt",type=Path,required=True);a=p.parse_args()
    need(all(x.resolve().is_relative_to(Path("/tmp")) for x in (a.candidate,a.receipt)),"temporary outputs only")
    m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text());n=json.loads((ROOT/"live_data/sections/NATIVE_RATES_DATA.json").read_text())
    try:
        archive,current=fetch(MOF_HISTORY_URL),fetch(MOF_URL)
        need(0<len(archive)<20_000_000 and 0<len(current)<20_000_000,"invalid official file size")
        out,r=prepare(m,n,archive,current)
    except (OSError,ValueError,RuntimeError) as e:
        out=m;r={"schema":"GMFQ_JPY_SECONDARY_OFFICIAL_HISTORY_V1","status":"NO_CHANGE_OR_WITHHELD","series":[{"id":f"JPY_RATES_2016_2026_{t}Y","status":"WITHHELD","reason":str(e)} for t in (5,30)]}
    a.candidate.parent.mkdir(parents=True,exist_ok=True)
    a.candidate.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n");a.receipt.write_text(json.dumps(r,sort_keys=True)+"\n");print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
