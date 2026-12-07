"""Read-only official RBA F2 and BoC benchmark history reconciliation."""
import csv,io,json,math
from datetime import datetime,date
from hashlib import sha256
from pathlib import Path
from urllib.request import Request,urlopen
from validation.fetch_rates_aud import URL as RBA_URL,XLSX_URL,fetch_xlsx,_xlsx_date
from validation.fetch_rates_cad import URL as BOC_URL
ROOT=Path(__file__).resolve().parents[2]
def fetch(url):
    with urlopen(Request(url,headers={"User-Agent":"GMFQ-official-rates-research/1.0"}),timeout=45) as r:
        raw=r.read(15_000_001)
        assert r.status==200 and 0<len(raw)<=15_000_000
    return raw
def report(row,obs,identity):
    old=dict(zip(row["dates"],row["values"]));common=sorted(set(old)&set(obs))
    conflicts=[[d,old[d],obs[d]] for d in common if abs(old[d]-obs[d])>1e-8]
    return {"id":row["id"],"identity":identity,"old_count":len(old),"overlap":len(common),"exact":len(common)-len(conflicts),"conflicts":conflicts,"missing_old":sorted(set(old)-set(obs)),"source_start":min(obs),"source_end":max(obs),"source_latest":obs[max(obs)],"new_observations":sum(d>row["last_date"] for d in obs),"interior_missing":sum(min(old)<=d<=max(old) and d not in old for d in obs)}
def aud(m):
    from openpyxl import load_workbook
    raw=fetch_xlsx();wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
    results=[]
    try:
        for row in m:
            if not row["id"].startswith("AU_FCMYGBAG"):continue
            key=row["id"].split("_")[-1];hits=[]
            for sheet in wb:
                rs=list(sheet.iter_rows(values_only=True))
                for i,rr in enumerate(rs[:30]):
                    if not rr or str(rr[0]).strip().lower()!="series id":continue
                    for j,v in enumerate(rr):
                        if str(v).strip().upper()!=key:continue
                        meta={str(x[0]).strip().lower():str(x[j]).strip() for x in rs[:i] if len(x)>j and x[0] is not None}
                        assert meta["frequency"].lower()=="daily" and meta["source"]=="RBA"
                        assert any(u in meta["units"].lower() for u in ("per cent","percent","%"))
                        obs={}
                        for x in rs[i+1:]:
                            if len(x)<=j or x[j] is None:continue
                            try:d=_xlsx_date(x[0]).isoformat();v=float(x[j])
                            except (ValueError,TypeError):continue
                            assert d not in obs and d<=date.today().isoformat() and math.isfinite(v)
                            obs[d]=v
                        hits.append((obs,meta))
            assert len(hits)==1,(key,len(hits))
            results.append(report(row,hits[0][0],{"key":key,"meta":hits[0][1]}))
    finally:wb.close()
    csvraw=fetch(RBA_URL)
    table=list(csv.reader(io.StringIO(csvraw.decode("utf-8-sig"))))
    assert table[10][0].strip()=="Series ID"
    csv_checks=[]
    for row in m:
        if not row["id"].startswith("AU_FCMYGBAG"):continue
        key=row["id"].split("_")[-1]
        cols=[i for i,v in enumerate(table[10]) if v.strip().upper()==key]
        assert len(cols)==1
        j=cols[0]
        assert table[3][j].strip()=="Daily" and table[8][j].strip()=="RBA"
        obs={}
        for rr in table[11:]:
            if len(rr)<=j or not rr[j].strip():continue
            try:d=_xlsx_date(rr[0]).isoformat();v=float(rr[j])
            except (ValueError,TypeError):continue
            assert d not in obs and math.isfinite(v)
            obs[d]=v
        csv_checks.append(report(row,obs,{"key":key,"source":"RBA CSV"}))
    return {"source_url":XLSX_URL,"sha256":sha256(raw).hexdigest(),"series":results,"csv_url":RBA_URL,"csv_sha256":sha256(csvraw).hexdigest(),"csv_series":csv_checks}
def cad(m):
    raw=fetch(BOC_URL);p=json.loads(raw);detail=p["seriesDetail"]
    candidates={}
    for key,meta in detail.items():
        obs={}
        for r in p["observations"]:
            v=(r.get(key) or {}).get("v")
            if v in (None,""):continue
            d=r["d"];assert d not in obs and date.fromisoformat(d).isoformat()==d and d<=date.today().isoformat()
            v=float(v);assert math.isfinite(v);obs[d]=v
        if obs:candidates[key]=(meta,obs)
    results=[]
    for row in m:
        if not row["id"].startswith("CAD_RATES_2016_2026_"):continue
        reports=[report(row,obs,{"key":key,"meta":meta}) for key,(meta,obs) in candidates.items()]
        reports.sort(key=lambda r:(r["exact"],r["overlap"]),reverse=True)
        results.append({"id":row["id"],"best_candidates":reports[:2]})
    return {"source_url":BOC_URL,"sha256":sha256(raw).hexdigest(),"available_series":detail,"series":results}
def main():
    m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text());out={}
    # The BoC benchmark feed explicitly restricts redistribution/commercial use.
    # Do not retrieve or print additional proprietary observations.
    out["CAD"]={"status":"WITHHELD_LICENSE_REVIEW","source_url":BOC_URL,"reason":"CanDeal source_notes require necessary permissions for redistribution or commercial use."}
    for c,fn in (("AUD",aud),):
        try:out[c]=fn(m[c])
        except Exception as e:out[c]={"status":"WITHHELD","reason":repr(e)}
    print(json.dumps({"schema":"GMFQ_AUD_CAD_SECONDARY_HISTORIES_DIAGNOSTIC_V1","production_authorized":False,"results":out},sort_keys=True))
if __name__=="__main__":main()
