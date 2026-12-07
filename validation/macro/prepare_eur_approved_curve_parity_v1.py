"""Descriptive Macro parity with the already published reviewed ECB AAA curve."""
import argparse,copy,json,math
from datetime import date
from hashlib import sha256
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ANCHORS={"EA_ZC_10Y_history_EA_ZC_10Y":["EA_ZC_10Y_history.csv",82,"2026-09-22",3.91686336],"EA_ZC_2Y_history_EA_ZC_2Y":["EA_ZC_2Y_history.csv",82,"2026-09-22",3.2487042718]}
REBASE_HASH="18adc3f39f99e3bcc3653125a580d848ea740146cf908854db31e0763a2448e6"
def need(ok,msg):
    if not ok:raise ValueError(msg)
def prepare(macro,native):
    out=copy.deepcopy(macro);receipts=[]
    try:
        n=native["EUR"];r=n["historical_curve_rebase"];cutoff=n["date"]
        need(n["quality"]=="FULL_CURRENT_OFFICIAL" and n["source"]=="European Central Bank · AAA Svensson spot curve · "+cutoff and n["history_status"]=="FULL_ECB_SAME_BASIS_2Y_10Y_OFFICIAL_PUBLISHED","approved native identity")
        need(r["status"]=="PUBLISHED_AFTER_SOURCE_AND_BROWSER_QA" and r["requires_explicit_release"] is False and r["original_paired_values_sha256"]==REBASE_HASH and r["original_point_count"]==282 and r["original_history_start"]=="2025-09-16" and r["original_history_end"]=="2026-10-22","reviewed rebase certificate")
        histories={}
        for t in (2,10):
            h=n[f"history{t}"];ds=h["dates"];vs=h["values"]
            need(len(ds)==len(vs)==len(set(ds)) and len(ds)>=282 and ds==sorted(ds) and ds[-1]==cutoff and h["last_date"]==cutoff and abs(vs[-1]-n[f"{t}Y"])<=1e-8,"native history integrity")
            need(all(date.fromisoformat(d).isoformat()==d and d<=date.today().isoformat() and type(v) in (float,int) and math.isfinite(v) and -5<=v<=25 for d,v in zip(ds,vs)),"native invalid observation")
            histories[t]=dict(zip(ds,vs))
        need(set(histories[2])==set(histories[10]),"paired date calendar")
        paired=[[d,histories[2][d],histories[10][d]] for d in histories[2] if d<=r["original_history_end"]]
        need(len(paired)==282 and sha256(json.dumps(paired,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()==REBASE_HASH,"reviewed baseline fingerprint mismatch")
        staged=[]
        for t in (2,10):
            ident=f"EA_ZC_{t}Y_history_EA_ZC_{t}Y";a=ANCHORS[ident];row=next(x for x in out["EUR"] if x["id"]==ident)
            ds,vs=row["dates"],row["values"];old=dict(zip(ds,vs));h=histories[t]
            need(row["category"]=="Rates" and row["source_file"]==a[0] and len(old)==len(ds)==len(vs) and ds==sorted(ds) and row["last_date"]==ds[-1] and row["last_value"]==vs[-1],"legacy integrity")
            need(set(old)<=set(h),"legacy dates missing in approved curve")
            q=copy.deepcopy(row)
            if not row.get("approved_ecb_macro_rebase"):
                need([row["source_file"],len(ds),row["last_date"],row["last_value"]]==a,"legacy anchor changed")
                q["approved_ecb_macro_rebase"]={"previous_dates":ds[:],"previous_values":vs[:],"previous_source_file":a[0],"approved_native_certificate":copy.deepcopy(r),"source_rebase_not_market_move":True,"first_release_PIT_certified":False}
            else:
                need(row["approved_ecb_macro_rebase"]["approved_native_certificate"]["original_paired_values_sha256"]==REBASE_HASH and all(abs(v-h[d])<=1e-8 for d,v in old.items()),"unreviewed later revision")
            dates=sorted(h);changed=ds!=dates or vs!=[h[d] for d in dates]
            if changed:
                q["dates"]=dates;q["values"]=[h[d] for d in dates];q["last_date"]=dates[-1];q["last_value"]=h[dates[-1]]
                q["ecb_native_history_bridge"]={"source":"ECB AAA Svensson spot curve","source_section":"NATIVE_RATES_DATA","source_key":f"YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_{t}Y","source_as_of":cutoff,"no_interpolation":True,"first_release_PIT_certified":False}
            staged.append((row,q,{"id":ident,"status":"READY" if changed else "NO_CHANGE","before":len(ds),"after":len(dates),"new_dates":len(set(h)-set(old)),"reconciled":sum(abs(v-h[d])>1e-8 for d,v in old.items()),"last_date":cutoff}))
        for row,q,receipt in staged:row.update(q);receipts.append(receipt)
    except (ValueError,TypeError,KeyError,StopIteration,IndexError) as e:
        out=macro;receipts=[{"id":i,"status":"WITHHELD","reason":str(e)} for i in ANCHORS]
    return out,{"schema":"GMFQ_EUR_APPROVED_CURVE_MACRO_PARITY_V1","series":receipts,"status":"READY" if any(s["status"]=="READY" for s in receipts) else "NO_CHANGE_OR_WITHHELD"}
def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--receipt",type=Path,required=True);a=p.parse_args()
    need(all(x.resolve().is_relative_to(Path("/tmp")) for x in (a.candidate,a.receipt)),"temporary outputs only")
    m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text());n=json.loads((ROOT/"live_data/sections/NATIVE_RATES_DATA.json").read_text());out,r=prepare(m,n)
    a.candidate.parent.mkdir(parents=True,exist_ok=True)
    a.candidate.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n");a.receipt.write_text(json.dumps(r,sort_keys=True)+"\n");print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
