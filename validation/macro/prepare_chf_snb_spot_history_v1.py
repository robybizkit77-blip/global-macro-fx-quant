"""Append exact-overlap official SNB spot histories to descriptive Macro only."""
import argparse,copy,json,math
from datetime import date
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from validation.rates.check_snb_same_basis_candidate_v1 import SOURCE,EXPECTED_UNIT
ROOT=Path(__file__).resolve().parents[2]
IDS={t:f"CH_CONFED_SPOT_{t}Y_history_value_pct" for t in (2,5,10,30)}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def prepare(macro,payload,asof,source_url,digest):
    out=copy.deepcopy(macro);receipts=[]
    for t,ident in IDS.items():
        try:
            hits=[r for r in out["CHF"] if r["id"]==ident]
            need(len(hits)==1,"unique legacy tenor required");row=hits[0]
            need(row["category"]=="Rates" and row["source_file"]==f"CH_CONFED_SPOT_{t}Y_history.csv","legacy identity mismatch")
            ds,vs=row["dates"],row["values"];old=dict(zip(ds,vs))
            need(len(old)==len(ds)==len(vs) and ds==sorted(ds) and row["last_date"]==ds[-1] and row["last_value"]==vs[-1],"legacy integrity")
            key=f"EPB@SNB.rendeiduebd{{CHF,{t}J}}"
            ss=[s for s in payload["timeseries"] if s["metadata"]["key"]==key]
            need(len(ss)==1,"official key not unique")
            meta=ss[0]["metadata"]
            need(any(u in str(meta.get("unit","")).lower() for u in EXPECTED_UNIT) and meta.get("frequency") in ("P1D","P1D_L","P1BD"),"source unit or frequency")
            obs={};seen=set()
            for item in ss[0]["values"]:
                d=item["date"];v=item["value"]
                need(date.fromisoformat(d).isoformat()==d and d<=asof and d not in seen,"invalid source date");seen.add(d)
                if v is None:continue
                need(type(v) in (float,int) and math.isfinite(v) and -5<=v<=25,"invalid source value")
                obs[d]=v
            need(len(old)>=82 and set(old)<=set(obs) and all(abs(v-obs[d])<=1e-8 for d,v in old.items()),"full exact SNB overlap required")
            need(not any(min(old)<=d<=max(old) and d not in old for d in obs),"interior legacy gap")
            tail=sorted(d for d in obs if d>max(old))
            if tail:
                row["dates"]+=tail;row["values"] += [obs[d] for d in tail];row["last_date"]=tail[-1];row["last_value"]=obs[tail[-1]]
                row["snb_official_history_bridge"]={"source_url":source_url,"source_key":key,"source_sha256":digest,"source_as_of":max(obs),"exact_overlap":len(old),"appended":len(tail),"first_release_PIT_certified":False,"no_interpolation":True,"current_market_quote":False}
            receipts.append({"id":ident,"status":"READY" if tail else "NO_CHANGE","before":max(old),"after":row["last_date"],"appended":len(tail),"overlap":len(old)})
        except (ValueError,TypeError,KeyError,IndexError) as e:
            receipts.append({"id":ident,"status":"WITHHELD","reason":str(e)})
    return out,{"schema":"GMFQ_CHF_SNB_SPOT_HISTORY_V1","series":receipts,"status":"READY" if any(r["status"]=="READY" for r in receipts) else "NO_CHANGE_OR_WITHHELD","first_release_PIT_certified":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--receipt",type=Path,required=True);a=p.parse_args()
    need(all(x.resolve().is_relative_to(Path("/tmp")) for x in (a.candidate,a.receipt)),"temporary outputs only")
    m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text())
    today=date.today().isoformat()
    start=min(r["dates"][0] for r in m["CHF"] if r["id"] in IDS.values())
    url=SOURCE+"?"+urlencode({"dimSel":"D0(CHF),D1(2J,5J,10J,30J)","fromDate":start,"toDate":today})
    try:
        req=Request(url,headers={"Accept":"application/json","User-Agent":"GMFQ-SNB-Official-History-Review/1.0"})
        with urlopen(req,timeout=25) as res:
            need(res.status==200 and "json" in res.headers.get("Content-Type","").lower(),"invalid official response")
            raw=res.read(4_000_001)
        need(0<len(raw)<=4_000_000,"invalid source length")
        out,r=prepare(m,json.loads(raw),today,url,sha256(raw).hexdigest())
    except (OSError,ValueError,RuntimeError) as e:
        out=m;r={"schema":"GMFQ_CHF_SNB_SPOT_HISTORY_V1","status":"NO_CHANGE_OR_WITHHELD","series":[{"id":i,"status":"WITHHELD","reason":str(e)} for i in IDS.values()]}
    a.candidate.parent.mkdir(parents=True,exist_ok=True)
    a.candidate.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n");a.receipt.write_text(json.dumps(r,sort_keys=True)+"\n");print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
