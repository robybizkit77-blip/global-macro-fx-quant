"""Read-only FSO headline CPI identity and overlap proof; never mutates core signals."""
from __future__ import annotations
import io,json,math,re,statistics
from datetime import datetime,timezone
from hashlib import sha256
from openpyxl import load_workbook
from validation.macro.prepare_core_jpy_chf_canonical_v1 import SOURCE,discover_fso_core
from validation.macro.collect_g8_semaphore_gaps_v1 import period_end

def main():
    current=json.loads(SOURCE.read_text())
    hits=[r for r in current["CHF"] if r["id"]=="CH_CPI_HEADLINE_YOY_history_value"]
    assert len(hits)==1
    row=hits[0];assert row["unit"]=="Percent YoY" and row["frequency"]=="M"
    old={str(d)[:7]:float(v) for d,v in zip(row["dates"],row["values"])}
    assert len(old)==len(row["dates"]) and len(old)>=84
    url,raw=discover_fso_core()
    now=datetime.now(timezone.utc).date()
    book=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
    candidates=[]
    try:
        for ws in book.worksheets:
            top=list(ws.iter_rows(min_row=1,max_row=4,values_only=True))
            if len(top)!=4 or str(top[1][0]).strip()!="Warenkorbstruktur 2025":continue
            title=" ".join(str(v) for r in top[:3] for v in r if v is not None).casefold()
            if not any(x in title for x in ("vorjahresmonat","même mois de l'année précédente","même mois de l’année précédente","stesso mese dell'anno precedente","stesso mese dell’anno precedente")):continue
            assert tuple(top[3][:2])==("Code","PosNo")
            cols=[]
            for i,v in enumerate(top[3]):
                if i<13:continue
                if hasattr(v,"year") and hasattr(v,"month"):p=f"{v.year:04d}-{v.month:02d}"
                else:
                    m=re.fullmatch(r"(\d{4})[-./ ]?(0?[1-9]|1[0-2])(?:-01)?",str(v).strip().lstrip("'"))
                    if not m:continue
                    p=f"{int(m[1]):04d}-{int(m[2]):02d}"
                if period_end(p)<=now:cols.append((i,p))
            assert len(cols)==len({p for _,p in cols})
            for r in ws.iter_rows(min_row=5,values_only=True):
                obs={}
                for i,p in cols:
                    v=r[i] if i<len(r) else None
                    if type(v) in (float,int) and math.isfinite(v):obs[p]=float(v)
                if not set(old)<=set(obs):continue
                err=[abs(obs[d]-v) for d,v in old.items()]
                candidates.append({"sheet":ws.title,"identity":[str(x) for x in r[:13]],
                    "overlap":len(old),"exact_overlap":sum(e<=1e-8 for e in err),
                    "max_error":max(err),"median_error":statistics.median(err),
                    "latest_period":max(obs),"latest_value":obs[max(obs)],
                    "tail":{p:obs[p] for p in sorted(obs)[-3:]}})
        assert candidates,"no complete FSO overlap candidate"
        ranked=sorted(candidates,key=lambda x:(x["median_error"],x["max_error"],-x["exact_overlap"]))[:5]
        print(json.dumps({"schema":"GMFQ_FSO_HEADLINE_OVERLAP_DIAGNOSTIC_V1","source_url":url,
             "source_sha256":sha256(raw).hexdigest(),"canonical_last":max(old),"candidates":ranked,
             "production_authorized":False},ensure_ascii=False,sort_keys=True))
    finally:book.close()
if __name__=="__main__":
    main()
