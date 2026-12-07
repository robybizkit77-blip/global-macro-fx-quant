"""Reuse official national core CPI sources for canonical revised monthly series."""
import argparse,copy,io,json,math
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
import re
from urllib.request import Request,urlopen
from urllib.parse import urljoin,urlsplit
from html.parser import HTMLParser
from validation.macro.prepare_chf_snb_revised_v1 import SOURCE,need
from validation.macro.collect_g8_semaphore_gaps_v1 import JP_CORE_URL,CH_CORE_URL,parse_jp_core,parse_ch_core,fetch_issuer,period_end
def parse_ch_headline(raw,now):
    from openpyxl import load_workbook
    book=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
    try:
        # Select the official annual-rate sheet by its semantic heading,
        # not by a guessed sheet position or by calculating rounded indices.
        matches=[]
        for ws in book.worksheets:
            top=list(ws.iter_rows(min_row=1,max_row=4,values_only=True))
            if len(top)!=4 or str(top[1][0]).strip()!="Warenkorbstruktur 2025":continue
            title=" ".join(str(v) for row in top[:3] for v in row if v is not None).casefold()
            if not any(x in title for x in ("vorjahresmonat","même mois de l'année précédente","même mois de l’année précédente","stesso mese dell'anno precedente","stesso mese dell’anno precedente")):continue
            matches.append((ws,top[3]))
        if len(matches)!=1:raise ValueError("Swiss CPI annual-rate sheet not uniquely identified")
        ws,header=matches[0]
        if tuple(header[:2])!=("Code","PosNo"):raise ValueError("Swiss CPI header changed")
        cols=[]
        for i,v in enumerate(header):
            if i<13:continue
            if hasattr(v,"year") and hasattr(v,"month"):p=f"{v.year:04d}-{v.month:02d}"
            else:
                s=str(v).strip().lstrip("'")
                m=re.fullmatch(r"(\d{4})[-./ ]?(0?[1-9]|1[0-2])(?:-01)?",s)
                if not m:continue
                p=f"{int(m[1]):04d}-{int(m[2]):02d}"
            if period_end(p)<=now:cols.append((i,p))
        if len(cols)<12 or len({p for _,p in cols})!=len(cols):raise ValueError("Swiss CPI date axis missing/ambiguous")
        rows=[row for row in ws.iter_rows(min_row=5,values_only=True)
              if str(row[0]).strip()=="100_100" and str(row[1]).strip()=="100" and str(row[12]).strip()=="Total" and str(row[4]).strip().lstrip("\'")=="00"]
        if len(rows)!=2:raise ValueError("Swiss CPI total identity changed")
        if any(rows[0][i]!=rows[1][i] for i,p in cols):raise ValueError("Swiss CPI total copies disagree")
        out={}
        for i,p in cols:
            v=rows[0][i] if i<len(rows[0]) else None
            if v is None or str(v).strip() in ("","..","-","..."):continue
            v=float(v)
            if not math.isfinite(v) or abs(v)>50:raise ValueError("Swiss CPI annual rate implausible")
            out[p]=v
        if len(out)<12:raise ValueError("Swiss CPI history missing")
        return sorted(out.items())
    finally:book.close()

CONFIG={
 "JP_CPI_CORE_YOY_history_value":("JPY",JP_CORE_URL,parse_jp_core,"ESTAT_JP_2025_CORE_0161_YOY"),
 "CH_CPI_CORE1_YOY_history_value":("CHF",CH_CORE_URL,parse_ch_core,"FSO_LIK25B25_CORE1_YOY"),
 "CH_CPI_HEADLINE_YOY_history_value":("CHF",CH_CORE_URL,parse_ch_headline,"FSO_LIK25B25_TOTAL_YOY"),
}
FSO_SEED="https://statistik.admin.ch/en/asset/36970583"
FSO_TITLE="CPI (december 2025=100), detailed results since 1982, structure of basket 2025, including additional classifications. [LIK25B25]"
class AssetPage(HTMLParser):
    def __init__(self):
        super().__init__();self.links=[];self.href=None;self.parts=[];self.text=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            self.href=dict(attrs).get("href");self.parts=[]
    def handle_data(self,data):
        self.text.append(data)
        if self.href:self.parts.append(data)
    def handle_endtag(self,tag):
        if tag=="a" and self.href:
            self.links.append((self.href," ".join(" ".join(self.parts).split())))
            self.href=None
def fso_fetch(url):
    u=urlsplit(url)
    need(u.scheme=="https" and ((u.hostname=="statistik.admin.ch" and re.fullmatch(r"/en/asset/\d+",u.path)) or
         (u.hostname=="dam-api.bfs.admin.ch" and re.fullmatch(r"/hub/api/dam/assets/\d+/master",u.path))) and not u.query and not u.fragment,
         "unregistered FSO URL")
    with urlopen(Request(url,headers={"User-Agent":"GMFQ-Economic-Research/1.0"}),timeout=40) as r:
        need(r.geturl()==url,"FSO redirect")
        raw=r.read(15_000_001)
    need(0<len(raw)<=15_000_000,"FSO size guard")
    return raw
def discover_fso_core(fetcher=fso_fetch):
    page=FSO_SEED;seen=set()
    for _ in range(24):
        need(page not in seen,"FSO asset cycle");seen.add(page)
        h=AssetPage();h.feed(fetcher(page).decode("utf-8","replace"))
        flat=" ".join(" ".join(h.text).split())
        need(FSO_TITLE in flat and "su-e-05.02.66" in flat,"FSO dataset identity changed")
        nexts=set()
        for href,label in h.links:
            target=urljoin(page,href)
            if label==FSO_TITLE and re.fullmatch(r"https://statistik\.admin\.ch/en/asset/\d+",target) and target!=page:
                nexts.add(target)
        need(len(nexts)<=1,"ambiguous FSO newer edition")
        if nexts:
            page=nexts.pop();continue
        need("newer version" not in flat.casefold(),"missing successor link")
        ident=page.rsplit("/",1)[1]
        url=f"https://dam-api.bfs.admin.ch/hub/api/dam/assets/{ident}/master"
        downloads={urljoin(page,h) for h,t in h.links if re.match(r"^XLSX\b",t,re.I)}
        need(downloads=={url},"FSO exact XLSX link not verified")
        raw=fetcher(url);need(raw.startswith(b"PK"),"FSO file not XLSX")
        return url,raw
    raise ValueError("FSO edition chain too long")
def prepare_row(row,ident,now,fetcher):
    ccy,url,parser,code=CONFIG[ident]
    need(row["id"]==ident and row["source_file"]==ident.removesuffix("_value")+".csv" and row["unit"]=="Percent YoY" and row["frequency"]=="M","wrong local identity")
    need(len(row["dates"])==len(row["values"])>=36 and row["last_date"]==row["dates"][-1] and row["last_value"]==row["values"][-1],"invalid local history")
    headline=ident=="CH_CPI_HEADLINE_YOY_history_value"
    old=dict(zip([str(d)[:7] if headline else d for d in row["dates"]],row["values"]));need(len(old)==len(row["dates"]),"duplicate legacy month")
    if ccy=="CHF" and fetcher is fetch_issuer:
        url,raw=discover_fso_core()
    else:
        raw=fetcher(url)
    obs=dict(parser(raw,now.date()));ds=sorted(d for d in obs if d>=min(old))
    need(set(old)<=set(ds) and ds[-1]>=max(old),"history coverage regression")
    ordinal=lambda d:int(d[:4])*12+int(d[5:7])
    need(all(ordinal(b)-ordinal(a)==1 for a,b in zip(ds,ds[1:])),"monthly gap")
    need(all(math.isfinite(obs[d]) and abs(obs[d])<=50 and d<now.strftime("%Y-%m") for d in ds),"invalid monthly value")
    errors=[abs(obs[d]-v) for d,v in old.items()];exact=sum(e<=1e-8 for e in errors)
    need(max(errors)<=(1e-8 if headline else .05),"historical identity mismatch")
    prior=row.get("current_vintage_provenance",{});need(not prior.get("source_series_id") or prior["source_series_id"]==code,"source identity changed")
    vs=[obs[d] for d in ds]
    previous_dates=dict(zip(old,row["dates"]))
    output_dates=[previous_dates.get(d,d+("-01" if headline and len(row["last_date"])==10 else "")) for d in ds]
    changed=output_dates!=row["dates"] or vs!=row["values"] or prior.get("source_series_id")!=code
    if changed:row.update(dates=output_dates,values=vs,last_date=output_dates[-1],last_value=vs[-1],current_vintage_provenance={"status":"OFFICIAL_CURRENT_REVISED_HISTORY_NOT_PIT","source_series_id":code,"source_url":url,"source_sha256":sha256(raw).hexdigest(),"historical_overlap":len(old),"exact_overlap":exact,"source_series_first_release_PIT_certified":False,"runner_first_seen_utc":now.isoformat()})
    return {"id":ident,"status":"READY" if changed else "NO_CHANGE","before":max(old),"after":ds[-1],"latest":vs[-1],"exact_overlap":exact}
def prepare(current,*,now,fetcher=fetch_issuer):
    need(now.utcoffset() is not None,"aware clock required");out=copy.deepcopy(current);receipts=[]
    for ident,(ccy,*_) in CONFIG.items():
        try:
            hits=[r for r in out[ccy] if r["id"]==ident];need(len(hits)==1,"unique row required")
            row=copy.deepcopy(hits[0]);receipt=prepare_row(row,ident,now,fetcher);hits[0].update(row);receipts.append(receipt)
        except (OSError,RuntimeError,ValueError,KeyError,TypeError,IndexError) as e:receipts.append({"id":ident,"status":"WITHHELD","reason":str(e)})
    return out,{"schema":"GMFQ_JPY_CHF_CORE_REVISED_V1","series":receipts,"status":"READY" if any(r["status"]=="READY" for r in receipts) else "NO_CHANGE_OR_WITHHELD","first_release_PIT_certified":False,"affects_fx_core":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--receipt",type=Path,required=True);a=p.parse_args()
    need(all(x.resolve().is_relative_to(Path("/tmp")) for x in (a.candidate,a.receipt)),"temporary output only")
    out,receipt=prepare(json.loads(SOURCE.read_text()),now=datetime.now(timezone.utc))
    a.candidate.parent.mkdir(parents=True,exist_ok=True);a.candidate.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n");a.receipt.write_text(json.dumps(receipt,sort_keys=True)+"\n");print(json.dumps(receipt,sort_keys=True))
if __name__=="__main__":main()
