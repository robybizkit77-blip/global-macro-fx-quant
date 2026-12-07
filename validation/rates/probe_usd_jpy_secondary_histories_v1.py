"""Read-only exact issuer history reconciliation for Treasury and JGB 5Y/30Y."""
import csv,io,json,math,statistics
from datetime import date
from hashlib import sha256
from pathlib import Path
from validation.fetch_rates_usd_jpy import fetch,decode_csv,norm,parse_date,locate_jgb_header,TREASURY_URL,MOF_URL
ROOT=Path(__file__).resolve().parents[2]
MOF_HISTORY_URL="https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv"
def extract(raw,c):
    rows=list(csv.reader(io.StringIO(decode_csv(raw))))
    hi=0 if c=="USD" else locate_jgb_header(rows)[0]
    h=[norm(x) for x in rows[hi]]
    def unique(keys):
        hits=[i for i,v in enumerate(h) if v in keys]
        if len(hits)!=1:raise ValueError("ambiguous official column: "+str(keys))
        return hits[0]
    di=unique({"date","recorddate"})
    cols={t:unique({f"{t}yr",f"{t}yrs",f"{t}year",f"{t}years",f"bc{t}year",f"{t}y"}) for t in (2,5,10,30)}
    out={t:{} for t in cols}
    for r in rows[hi+1:]:
        if not r or not r[di].strip():continue
        try:d=parse_date(r[di]).isoformat()
        except ValueError:continue
        if d>date.today().isoformat():raise ValueError("future source observation")
        for t,i in cols.items():
            if i>=len(r) or r[i].strip().lower() in ("","n/a","na","-"):continue
            v=float(r[i])
            if not math.isfinite(v) or not -5<=v<=25 or d in out[t]:raise ValueError("invalid or duplicate source observation")
            out[t][d]=v
    return out
def main():
    m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text())
    n=json.loads((ROOT/"live_data/sections/NATIVE_RATES_DATA.json").read_text())
    results=[]
    for c,url in (("USD",TREASURY_URL),("JPY",MOF_URL)):
        try:
            raw=fetch(url);assert 0<len(raw)<20_000_000
            src=extract(raw,c)
            history_sha=None
            if c=="JPY":
                archive=fetch(MOF_HISTORY_URL);assert 0<len(archive)<20_000_000
                history_sha=sha256(archive).hexdigest()
                hist=extract(archive,c)
                for t in src:
                    shared=set(hist[t])&set(src[t])
                    print("MOF_ARCHIVE_BOUNDARY",json.dumps({"tenor":t,"archive_start":min(hist[t]),"archive_end":max(hist[t]),"current_start":min(src[t]),"current_end":max(src[t]),"overlap":len(shared),"archive_last":hist[t][max(hist[t])],"current_first":src[t][min(src[t])]}))
                    assert all(abs(hist[t][d]-src[t][d])<=1e-8 for d in shared),"MOF edition overlap conflict"
                    if not shared:
                        # Diagnostic only: a consecutive monthly rollover can have no
                        # overlapping dates. Report the boundary, never promote here.
                        assert max(hist[t])<min(src[t]),"disordered MOF archive/current editions"
                    src[t]={**hist[t],**src[t]}
            for t in (2,5,10,30):
                ident=f"US_DGS{t}_history_DGS{t}" if c=="USD" else f"JPY_RATES_2016_2026_{t}Y"
                row=next(x for x in m[c] if x["id"]==ident)
                old=dict(zip(row["dates"],row["values"]))
                h=src[t];overlap=sorted(set(old)&set(h));errs=[abs(old[d]-h[d]) for d in overlap]
                native=next((x for x in n[c]["tenors"] if x["tenor"]==f"{t}Y"),None)
                results.append({"currency":c,"id":ident,"source_url":url,"sha256":sha256(raw).hexdigest(),
                    "archive_url":MOF_HISTORY_URL if c=="JPY" else None,"archive_sha256":history_sha,"interior_missing":sum(min(old)<=d<=max(old) and d not in old for d in h),"source_start":min(h),"source_end":max(h),"source_latest":h[max(h)],
                    "canonical_count":len(old),"overlap":len(overlap),"exact":sum(e<=1e-8 for e in errs),
                    "max_error":max(errs,default=None),"median_error":statistics.median(errs) if errs else None,
                    "missing_old_dates":sorted(set(old)-set(h)),"conflicts":[[d,old[d],h[d]] for d in overlap if abs(old[d]-h[d])>1e-8],
                    "new_observations":sum(d>row["last_date"] for d in h),"native_snapshot":native,
                    "native_snapshot_matches":bool(native and native["date"] in h and abs(h[native["date"]]-native["value"])<=1e-8)})
        except Exception as e:results.append({"currency":c,"status":"WITHHELD","reason":str(e)})
    print(json.dumps({"schema":"GMFQ_USD_JPY_SECONDARY_HISTORY_DIAGNOSTIC_V1","production_authorized":False,"series":results},sort_keys=True))
if __name__=="__main__":main()
