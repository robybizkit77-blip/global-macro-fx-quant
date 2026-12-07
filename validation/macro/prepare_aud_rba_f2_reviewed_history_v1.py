"""Reviewed RBA F2 edition reconciliation; subsequent releases exact-overlap only."""
import argparse,copy,csv,io,json,math
from datetime import date
from hashlib import sha256
from pathlib import Path
from validation.fetch_rates_aud import URL,XLSX_URL,fetch_xlsx,_xlsx_date
from validation.rates.probe_aud_cad_secondary_histories_v1 import fetch
ROOT=Path(__file__).resolve().parents[2]
ANCHORS={"AU_FCMYGBAG10D_history_FCMYGBAG10D":["AU_FCMYGBAG10D_history.csv","2026-09-16",82,5.348],"AU_FCMYGBAG2D_history_FCMYGBAG2D":["RBA F-series · Fcmygbag2D · synced to canonical rates snapshot","2026-09-25",82,5.008],"AU_FCMYGBAG5D_history_FCMYGBAG5D":["AU_FCMYGBAG5D_history.csv","2026-09-16",82,5.041],"AU_FCMYGBAGID_history_FCMYGBAGID":["AU_FCMYGBAGID_history.csv","2026-09-16",82,2.951]}
REVIEWED_CSV="0b920a35eb9edb11da85193e3d128971e18067e641d42f663ab8acb4a82b9da4"
REVIEWED_XLSX="ea4e48e6b9c0b35e932716168a87f962a06c205fd818ef7fc46ce82516bb5e22"
EXPECTED={"FCMYGBAG2D":(20,6,47),"FCMYGBAG5D":(14,0,54),"FCMYGBAG10D":(8,0,54),"FCMYGBAGID":(6,0,54)}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def parse_rows(rows,asof):
    results={}
    for i,rr in enumerate(rows[:30]):
        if not rr or str(rr[0]).strip().lower()!="series id":continue
        for j,key in enumerate(rr):
            key=str(key).strip().upper()
            if key not in EXPECTED:continue
            need(key not in results,"duplicate official series")
            meta={str(x[0]).strip().lower():x[j] for x in rows[:i] if len(x)>j and x[0] is not None}
            need(str(meta["frequency"]).strip().lower()=="daily" and str(meta["source"]).strip()=="RBA" and any(u in str(meta["units"]).lower() for u in ("per cent","percent","%")),"official source metadata")
            title=str(meta["title"]).lower();desc=str(meta["description"]).lower()
            if key=="FCMYGBAGID":need("indexed" in title and "10 years" in desc,"indexed 10Y identity")
            else:
                t=key.removeprefix("FCMYGBAG").removesuffix("D")
                need(f"{t} year bond" in title and f"{t} years maturity" in desc,"nominal tenor identity")
            pub=_xlsx_date(meta["publication date"]).isoformat()
            need(pub<=asof,"future release")
            obs={}
            for r in rows[i+1:]:
                if len(r)<=j or r[j] is None or str(r[j]).strip()=="":continue
                try:d=_xlsx_date(r[0]).isoformat();v=float(r[j])
                except (ValueError,TypeError):continue
                need(d not in obs and d<=pub and math.isfinite(v) and -5<=v<=25,"invalid source observation")
                obs[d]=v
            need(bool(obs),"no official history")
            results[key]=(pub,obs)
    return results
def parse_sources(rawcsv,rawxlsx,asof):
    from openpyxl import load_workbook
    c=parse_rows(list(csv.reader(io.StringIO(rawcsv.decode("utf-8-sig")))),asof)
    w=load_workbook(io.BytesIO(rawxlsx),read_only=True,data_only=True)
    x={}
    try:
        for sheet in w:
            found=parse_rows(list(sheet.iter_rows(values_only=True)),asof)
            need(not(set(x)&set(found)),"duplicate workbook series")
            x.update(found)
    finally:w.close()
    need(set(c)==set(x)==set(EXPECTED),"missing official tenor")
    # Both official representations must reconcile over the entire published overlap.
    for k in c:
        p,a=c[k];q,b=x[k]
        need(p==q and set(a)==set(b) and all(abs(v-b[d])<=1e-8 for d,v in a.items()),"CSV/XLSX source edition mismatch "+k)
    return c
def prepare(macro,data,csvhash,xlsxhash):
    out=copy.deepcopy(macro);receipts=[]
    for ident,anchor in ANCHORS.items():
        try:
            row=next(r for r in out["AUD"] if r["id"]==ident);key=ident.split("_")[-1]
            ds,vs=row["dates"],row["values"];old=dict(zip(ds,vs));pub,obs=data[key]
            need(row["category"]=="Rates" and row["source_file"]==anchor[0] and len(old)==len(ds)==len(vs) and ds==sorted(ds) and row["last_date"]==ds[-1] and row["last_value"]==vs[-1],"legacy identity/integrity")
            need(set(old)<=set(obs),"missing canonical date")
            revised=[{"date":d,"previous":old[d],"official":obs[d]} for d in ds if abs(old[d]-obs[d])>1e-8]
            missing=sorted(d for d in obs if min(old)<=d<=max(old) and d not in old)
            tail=sorted(d for d in obs if d>max(old))
            if revised or missing:
                need(csvhash==REVIEWED_CSV and xlsxhash==REVIEWED_XLSX and pub=="2026-12-04","unreviewed historical revision")
                need([row["source_file"],row["last_date"],len(ds),row["last_value"]]==anchor and (len(revised),len(missing),len(tail))==EXPECTED[key],"reviewed anchor mismatch")
                row["reviewed_rba_f2_transitions"]=[{"previous_source_file":anchor[0],"previous_dates":ds[:],"previous_values":vs[:],"csv_sha256":csvhash,"xlsx_sha256":xlsxhash,"publication_date":pub,"revisions":revised,"backfilled_observed_dates":missing,"first_release_PIT_certified":False}]
            if revised or missing or tail:
                dates=sorted(set(ds)|set(missing)|set(tail));row["dates"]=dates;row["values"]=[obs[d] for d in dates]
                row["last_date"]=dates[-1];row["last_value"]=obs[dates[-1]]
                row["rba_f2_official_history_bridge"]={"csv_url":URL,"xlsx_url":XLSX_URL,"csv_sha256":csvhash,"xlsx_sha256":xlsxhash,"series_id":key,"publication_date":pub,"observation_date":dates[-1],"no_interpolation":True,"first_release_PIT_certified":False,"current_market_quote":False}
            receipts.append({"id":ident,"status":"READY" if revised or missing or tail else "NO_CHANGE","before":max(old),"after":row["last_date"],"revised":len(revised),"backfilled":len(missing),"appended":len(tail)})
        except (ValueError,TypeError,KeyError,StopIteration) as e:
            receipts.append({"id":ident,"status":"WITHHELD","reason":str(e)})
    return out,{"schema":"GMFQ_AUD_RBA_F2_REVIEWED_HISTORY_V1","series":receipts,"status":"READY" if any(r["status"]=="READY" for r in receipts) else "NO_CHANGE_OR_WITHHELD"}
def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--receipt",type=Path,required=True);a=p.parse_args()
    need(all(x.resolve().is_relative_to(Path("/tmp")) for x in (a.candidate,a.receipt)),"temporary outputs only")
    m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text())
    try:
        c,x=fetch(URL),fetch_xlsx()
        data=parse_sources(c,x,date.today().isoformat());out,r=prepare(m,data,sha256(c).hexdigest(),sha256(x).hexdigest())
    except (OSError,ValueError,RuntimeError,KeyError,TypeError) as e:
        out=m;r={"schema":"GMFQ_AUD_RBA_F2_REVIEWED_HISTORY_V1","status":"NO_CHANGE_OR_WITHHELD","series":[{"id":i,"status":"WITHHELD","reason":str(e)} for i in ANCHORS]}
    a.candidate.parent.mkdir(parents=True,exist_ok=True)
    a.candidate.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n");a.receipt.write_text(json.dumps(r,sort_keys=True)+"\n");print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
