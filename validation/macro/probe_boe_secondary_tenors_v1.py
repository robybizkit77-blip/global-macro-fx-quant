"""Read-only comparison of Bank of England nominal spot 5Y and 25Y histories."""
import io,json,math,zipfile
from datetime import date,datetime
from hashlib import sha256
from pathlib import Path
from openpyxl import load_workbook
from validation.fetch_rates_eur_gbp import get,BOE_ZIP
ARCHIVE="https://www.bankofengland.co.uk/-/media/boe/files/statistics/yield-curves/glcnominalddata.zip"
ROOT=Path(__file__).resolve().parents[2]
TENORS=(2,5,10,25)
def need(ok,msg):
    if not ok: raise ValueError(msg)
def stamp(x):
    if isinstance(x,datetime):return x.date().isoformat()
    if isinstance(x,date):return x.isoformat()
    if isinstance(x,str):
        for fmt in ("%Y-%m-%d","%d/%m/%Y","%d-%b-%Y","%d-%b-%y","%d %b %Y"):
            try:return datetime.strptime(x.strip(),fmt).date().isoformat()
            except ValueError:pass
    return None
def number(x):
    try:return float(x)
    except (ValueError,TypeError):return None
def extract(raw,start,end):
    result={t:{} for t in TENORS}; origins={t:{} for t in TENORS}; names=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name in z.namelist():
            if not name.lower().endswith(".xlsx") or "nominal" not in name.lower():continue
            if z.getinfo(name).file_size>100_000_000:continue
            wb=load_workbook(io.BytesIO(z.read(name)),read_only=True,data_only=True)
            try:
                for ws in wb:
                    title=ws.title.lower()
                    print(json.dumps({"workbook":name,"sheet":ws.title},sort_keys=True),flush=True)
                    if "spot curve" not in title or "short end" in title or "forward" in title:continue
                    rows=iter(ws.iter_rows(values_only=True)); cols=None
                    for i,row in enumerate(rows):
                        if i>=25:break
                        idx={t:[j for j,x in enumerate(row) if number(x)==t] for t in TENORS}
                        if all(len(v)==1 for v in idx.values()):
                            cols={t:v[0] for t,v in idx.items()};break
                    if cols is None:continue
                    seen=0
                    for row in rows:
                        d=stamp(row[0]) if row else None
                        if not d or not start<=d<=end:continue
                        for t,j in cols.items():
                            v=number(row[j]) if j<len(row) else None
                            if v is None:continue
                            need(math.isfinite(v) and -5<=v<=25,"invalid yield")
                            need(d not in result[t] or abs(result[t][d]-v)<=1e-8,f"conflicting workbook values: {t}Y {d}: {result[t].get(d)} from {origins[t].get(d)} vs {v} from {(name,ws.title)}")
                            result[t][d]=v; origins[t][d]=(name,ws.title)
                        seen+=1
                    if seen:names.append((name,ws.title,seen))
            finally:wb.close()
    need(bool(names),"no nominal spot workbook with required maturities")
    return result,names
def main():
    m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text())
    n=json.loads((ROOT/"live_data/sections/NATIVE_RATES_DATA.json").read_text())["GBP"]
    start="2026-05-29";end=n["date"]
    a,b=get(ARCHIVE),get(BOE_ZIP)
    hist,an=extract(a,start,end);latest,bn=extract(b,start,end)
    for t in TENORS:
        for d,v in latest[t].items():
            need(d not in hist[t] or abs(hist[t][d]-v)<=1e-8,"archive/latest conflict")
            hist[t][d]=v
    out={}
    for t in TENORS:
        row=next(x for x in m["GBP"] if x["id"]==f"GBP_RATES_2016_2026_{t}Y")
        old=dict(zip(row["dates"],row["values"])); h=hist[t]
        overlap=sorted(set(old)&set(h));conflicts=[[d,old[d],h[d]] for d in overlap if abs(old[d]-h[d])>1e-8]
        out[str(t)]={"id":row["id"],"old_count":len(old),"overlap":len(overlap),"missing_old":sorted(set(old)-set(h)),"conflicts":conflicts,"new_dates":sum(d>row["last_date"] for d in h),"source_start":min(h),"source_end":max(h),"source_latest":h[max(h)],"native_dates_match":all(d in h and abs(h[d]-v)<=1e-8 for d,v in zip(n[f"history{t}"]["dates"],n[f"history{t}"]["values"]) if start<=d<=end) if t in (2,10) else None}
    print(json.dumps({"schema":"GMFQ_BOE_SECONDARY_TENOR_AUDIT_V1","production_authorized":False,"archive_sha256":sha256(a).hexdigest(),"latest_sha256":sha256(b).hexdigest(),"archive_workbooks":an,"latest_workbooks":bn,"results":out},sort_keys=True))
    need(all(abs(hist[t][end]-n[f"{t}Y"])<=1e-8 for t in (2,10)),"native terminal source basis mismatch")
    need(all(len(out[str(t)]["missing_old"])==0 and all(abs(a-b)<=0.00005+1e-10 for _,a,b in out[str(t)]["conflicts"]) for t in (5,25)),"secondary historical difference exceeds four-decimal rounding")
    need(all(not out[str(t)]["missing_old"] and out[str(t)]["source_end"]==end for t in (5,25)),"secondary history gap")
if __name__=="__main__":main()
