"""Reviewed ECB AAA secondary spot tenors; exact-overlap subsequent updates."""
import argparse,copy,json
from datetime import date
from hashlib import sha256
from pathlib import Path
from validation.macro.probe_ecb_secondary_tenors_v1 import parse
from validation.fetch_rates_eur_gbp import ECB_TMPL,get
ROOT=Path(__file__).resolve().parents[2]
ANCHORS={5:(3.4961334944,"2ad6f58029009d328b8d152293bb7faef153cb7aa8f8ea6c0a7969ab8115e6e1"),30:(4.3401621821,"a02245a241a49394da72cc9d8c785d93fb824f05ecc62428a6ce44670723a308")}
def need(ok,msg):
    if not ok: raise ValueError(msg)
def prepare(macro,native,fetcher=get):
    out=copy.deepcopy(macro); receipts=[]
    try:
        n=native["EUR"]; cutoff=n["date"]
        need(n["quality"]=="FULL_CURRENT_OFFICIAL" and n["history_status"]=="FULL_ECB_SAME_BASIS_2Y_10Y_OFFICIAL_PUBLISHED","native identity")
        calendar={d for d in n["history2"]["dates"] if d>="2026-01-01"}
        need(calendar=={d for d in n["history10"]["dates"] if d>="2026-01-01"} and max(calendar)==cutoff,"native calendar")
        official_calendar=None
        for t in (2,10):
            raw=fetcher(ECB_TMPL.format(series=f"SR_{t}Y")); obs=parse(raw,t,date.today().isoformat())
            need(all(d in obs and abs(obs[d]-v)<=1e-8 for d,v in zip(n[f"history{t}"]["dates"],n[f"history{t}"]["values"]) if d in calendar),"native source basis")
            source_calendar={d for d in obs if d<=cutoff}
            need(calendar<=source_calendar,"native dates missing in official source")
            if official_calendar is None: official_calendar=source_calendar
            else: need(source_calendar==official_calendar,"official 2Y/10Y calendars differ")
        for t,(anchor,digest) in ANCHORS.items():
            ident=f"EA_ZC_{t}Y_history_EA_ZC_{t}Y"
            row=next(x for x in out["EUR"] if x["id"]==ident)
            ds,vs=row["dates"],row["values"];old=dict(zip(ds,vs))
            need(row["category"]=="Rates" and row["source_file"]==f"EA_ZC_{t}Y_history.csv" and len(old)==len(ds)==len(vs) and ds==sorted(ds) and row["last_date"]==ds[-1] and row["last_value"]==vs[-1],"legacy integrity")
            raw=fetcher(ECB_TMPL.format(series=f"SR_{t}Y")); h=parse(raw,t,date.today().isoformat()); fingerprint=sha256(raw).hexdigest()
            h={d:v for d,v in h.items() if d<=cutoff}
            need(set(h)==official_calendar and set(old)<=set(h),f"secondary calendar mismatch {t}Y: missing={sorted(official_calendar-set(h))}, extra={sorted(set(h)-official_calendar)}, legacy_missing={sorted(set(old)-set(h))}")
            if not row.get("approved_ecb_secondary_rebase"):
                need(fingerprint==digest and cutoff=="2026-12-04" and len(old)==82 and ds[0]=="2026-06-01" and ds[-1]=="2026-09-22" and vs[-1]==anchor and sum(abs(v-h[d])>1e-8 for d,v in old.items())==82,"unreviewed initial source vintage")
                row["approved_ecb_secondary_rebase"]={"previous_dates":ds[:],"previous_values":vs[:],"previous_source_file":row["source_file"],"reviewed_csv_sha256":digest,"source_rebase_not_market_move":True,"first_release_PIT_certified":False}
            else:
                need(row["approved_ecb_secondary_rebase"]["reviewed_csv_sha256"]==digest and all(abs(v-h[d])<=1e-8 for d,v in old.items()),"unreviewed historical revision")
            dates=sorted(h); values=[h[d] for d in dates]
            changed=ds!=dates or vs!=values
            if changed:
                row.update(dates=dates,values=values,last_date=dates[-1],last_value=values[-1],ecb_secondary_history_bridge={"source":"ECB AAA Svensson spot curve","source_key":f"YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_{t}Y","source_csv_sha256":fingerprint,"source_as_of":cutoff,"no_interpolation":True,"first_release_PIT_certified":False})
            receipts.append({"id":ident,"status":"READY" if changed else "NO_CHANGE","before":len(ds),"after":len(dates),"last_date":dates[-1]})
    except (OSError,ValueError,TypeError,KeyError,StopIteration,IndexError) as e:
        out=macro;receipts=[{"id":f"EA_ZC_{t}Y_history_EA_ZC_{t}Y","status":"WITHHELD","reason":str(e)} for t in ANCHORS]
    return out,{"schema":"GMFQ_ECB_SECONDARY_REBASE_V1","series":receipts,"status":"READY" if any(r["status"]=="READY" for r in receipts) else "NO_CHANGE_OR_WITHHELD"}
def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--receipt",type=Path,required=True);a=p.parse_args()
    need(all(x.resolve().is_relative_to(Path("/tmp")) for x in (a.candidate,a.receipt)),"temporary outputs only")
    m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text());n=json.loads((ROOT/"live_data/sections/NATIVE_RATES_DATA.json").read_text())
    out,r=prepare(m,n);a.candidate.parent.mkdir(parents=True,exist_ok=True)
    a.candidate.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n");a.receipt.write_text(json.dumps(r,sort_keys=True)+"\n");print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
