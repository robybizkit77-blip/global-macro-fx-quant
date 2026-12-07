"""Current revised EUR/GBP research histories: exact publisher series, no PIT or FX promotion."""
from __future__ import annotations
import argparse,copy,json,math,statistics
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,urlopen
from validation.sources.eur_eurostat_core import API_BASE as EUROSTAT,extract_series,category_positions,get_value
from validation.sources.gbp_ons_core import API_BASE as ONS,extract_months,month_shift

SOURCE=Path(__file__).resolve().parents[2]/"live_data/sections/MACRO_SERIES.json"
CONFIG={
 ("EUR","EA_UNEMP_history_value"):("EA_UNEMP_history.csv","%","UNEMP_EA21"),
 ("EUR","EA_EMPLOYMENT_history_value"):("EA_EMPLOYMENT_history.csv","Thousands of persons","EMP_DC_EA21"),
 ("EUR","EA_HICP_HEADLINE_YOY_history_value"):("EA_HICP_HEADLINE_YOY_history.csv","% YoY","TOTAL"),
 ("EUR","EA_HICP_CORE_YOY_history_value"):("EA_HICP_CORE_YOY_history.csv","Percent YoY","TOT_X_NRG_FOOD"),
 ("EUR","EA_HICP_SERVICES_YOY_history_value"):("EA_HICP_SERVICES_YOY_history.csv","Percent YoY","SERV"),
 ("GBP","UK_UNEMP_RATE_history_value"):("UK_UNEMP_RATE_history.csv","%","/employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms"),
 ("GBP","UK_CPI_CORE_YOY_history_value"):("UK_CPI_CORE_YOY_history.csv","Percent","/economy/inflationandpriceindices/timeseries/dko8/mm23"),
 ("GBP","UK_PRODUCTION_history_value"):("UK_PRODUCTION_history.csv","Index","/economy/economicoutputandproductivity/output/timeseries/k222/diop"),
 ("GBP","UK_EMPLOYMENT_RATE_history_value"):("UK_EMPLOYMENT_RATE_history.csv","Percent","/employmentandlabourmarket/peopleinwork/employmentandemployeetypes/timeseries/lf24/lms"),
 ("GBP","UK_RETAIL_VOL_history_value"):("UK_RETAIL_VOL_history.csv","Index","/businessindustryandtrade/retailindustry/timeseries/j5ek/drsi"),
}
SCHEMA="GMFQ_EUR_GBP_REVISED_RESEARCH_HISTORIES_V1"
def require(ok,why):
    if not ok:raise ValueError(why)
def fetch(url):
    with urlopen(Request(url,headers={"User-Agent":"GMFQ-official-research/1.0","Accept":"application/json"}),timeout=30) as res:
        final=urlsplit(res.geturl())
        require(res.status==200 and final.scheme=="https" and final.hostname==urlsplit(url).hostname,"unexpected publisher response")
        raw=res.read(6_000_001)
    require(0<len(raw)<=6_000_000,"invalid source response size")
    return raw
def prepare_ea_labour(ident,row,now,fetcher):
    source_file,unit,code=CONFIG[("EUR",ident)]
    quarterly=code=="EMP_DC_EA21"
    freq="Q" if quarterly else "M"
    require(row["source_file"]==source_file and row["unit"]==unit and row["frequency"]==freq,"EA labour definition mismatch")
    require(len(row["dates"])==len(row["values"]) and row["dates"][-1]==row["last_date"] and row["values"][-1]==row["last_value"],"inconsistent local row")
    dataset="namq_10_pe" if quarterly else "une_rt_m"
    filters={"freq":"Q","unit":"THS_PER","na_item":"EMP_DC","s_adj":"SCA","geo":"EA21"} if quarterly else {"freq":"M","s_adj":"SA","age":"TOTAL","unit":"PC_ACT","sex":"T","geo":"EA21"}
    normalize=lambda d: str(d).replace("Q","-Q") if quarterly and "-Q" not in str(d) else str(d) if quarterly else str(d)[:7]
    start=normalize(row["dates"][0]); before=normalize(row["last_date"])
    url=EUROSTAT+"/"+dataset+"?"+urlencode({"lang":"EN",**filters,"sinceTimePeriod":start})
    raw=fetcher(url); payload=json.loads(raw)
    require(set(payload["id"])==set(filters)|{"time"},"Eurostat dimensions not fully constrained")
    if quarterly:
        # Every non-time dimension is singleton and has the exact identity.
        ids=payload["id"]; sizes=payload["size"]; dims=payload["dimension"]
        require(len(ids)==len(sizes) and len(set(ids))==len(ids),"invalid quarterly dimensions")
        for dim,expected in filters.items():
            positions=category_positions(dims[dim]["category"])
            require(positions=={expected:0} and sizes[ids.index(dim)]==1,"quarterly dimension mismatch: "+dim)
        times=category_positions(dims["time"]["category"])
        require(len(times)==sizes[ids.index("time")],"quarterly time size mismatch")
        observations=[(normalize(d),float(v)) for d,pos in times.items() if (v:=get_value(payload["value"],pos)) is not None]
    else:
        observations=[(d[:7],v) for d,v in extract_series(payload,filters)]
    pairs=sorted((d,v) for d,v in observations if d>=start)
    require(len(pairs)>=2,"insufficient revised EA labour history")
    ds,vs=map(list,zip(*pairs))
    def ordinal(d):
        import re
        require(bool(re.fullmatch(r"\d{4}-Q[1-4]" if quarterly else r"\d{4}-(0[1-9]|1[0-2])",d)),"invalid EA labour period")
        return int(d[:4])*(4 if quarterly else 12)+int(d[-1] if quarterly else d[-2:])
    current=str(now.year)+"-Q"+str((now.month-1)//3+1) if quarterly else now.date().isoformat()[:7]
    require(ds[0]==start and ds[-1]>=before and ordinal(ds[-1])<ordinal(current),"EA labour source coverage or future period")
    require(all(ordinal(b)-ordinal(a)==1 for a,b in zip(ds,ds[1:])),"nonconsecutive EA labour history")
    require(set(map(normalize,row["dates"]))<=set(ds),"historical coverage regression")
    require(all(math.isfinite(v) and (100000<v<250000 if quarterly else 0<v<100) for v in vs),"EA labour values out of range")
    if quarterly:
        # Confirm the archived definition against the full overlap before replacing
        # the fixed-composition series; do not splice the flash growth rate into levels.
        lookup=dict(zip(ds,vs))
        overlap=[abs(float(v)/lookup[normalize(d)]-1) for d,v in zip(row["dates"],row["values"])]
        require(len(overlap)>=12 and statistics.median(overlap)<=.025 and max(overlap)<=.05,"employment level definition not reconciled")
    definition={"dataset":dataset,"filters":filters,"geography":"EA21 fixed composition"}
    old=row.get("current_vintage_provenance",{})
    changed=row["dates"]!=ds or row["values"]!=vs or old.get("definition")!=definition
    if changed:
        row.update(dates=ds,values=vs,last_date=ds[-1],last_value=vs[-1],
            current_vintage_provenance={"status":"OFFICIAL_CURRENT_REVISED_HISTORY_NOT_PIT","source_url":url,"definition":definition,
             "source_json_sha256":sha256(raw).hexdigest(),"runner_first_seen_utc":now.isoformat(),
             "source_series_first_release_PIT_certified":False,"historical_levels_may_be_revised_again":True})
    return {"currency":"EUR","id":ident,"status":"READY" if changed else "NO_CHANGE","before":before,"after":ds[-1],"latest":vs[-1],"source_url":url}

def prepare_row(currency,ident,row,now,fetcher):
    if currency=="EUR" and ident in ("EA_UNEMP_history_value","EA_EMPLOYMENT_history_value"):
        return prepare_ea_labour(ident,row,now,fetcher)
    source_file,old_unit,code=CONFIG[(currency,ident)]
    require(row["source_file"]==source_file and row["frequency"]=="M" and row["unit"]==old_unit,"local series identity mismatch")
    require(len(row["dates"])==len(row["values"]) and row["dates"][-1]==row["last_date"] and row["values"][-1]==row["last_value"],"inconsistent local row")
    if currency=="EUR":
        filters={"freq":"M","unit":"RCH_A","coicop18":code,"geo":"EA"}
        url=EUROSTAT+"/prc_hicp_minr?"+urlencode({"lang":"EN",**filters,"sinceTimePeriod":"2019-10"})
        raw=fetcher(url);payload=json.loads(raw)
        require(set(payload["id"])==set(filters)|{"time"},"Eurostat dimensions not fully constrained")
        observations=extract_series(payload,filters)
        definition={"dataset":"prc_hicp_minr","filters":filters,"geography":"EA changing composition"}
    else:
        url=ONS+"?"+urlencode({"uri":code})
        raw=fetcher(url);payload=json.loads(raw)
        desc=payload.get("description",{})
        expected_id=code.split("/")[-2].upper()
        require(str(desc.get("cdid","")).upper()==expected_id,"ONS CDID mismatch")
        title=str(desc.get("title","")).casefold()
        if expected_id=="DKO8":
            require("12mth" in title and all(x in title for x in ("excluding","energy","food","alcohol","tobacco")),"ONS core CPI title mismatch")
        elif expected_id=="K222":
            require(all(x in title for x in ("iop","b-e","production","cvmsa")) and "index" in str(desc.get("unit","")).casefold(),"ONS production identity mismatch")
        elif expected_id=="MGSX":
            require(title.startswith("unemployment rate") and all(x in title for x in ("aged 16 and over","seasonally adjusted")),"ONS unemployment identity mismatch")
        elif expected_id=="LF24":
            require(all(x in title for x in ("employment rate","16 to 64","seasonally adjusted")),"ONS employment identity mismatch")
        else:
            require(all(x in title for x in ("volume","seasonally adjusted","all retailers","inc fuel","index")),"ONS retail identity mismatch")
        observations=extract_months(payload)
        definition={"cdid":expected_id,"dataset":code.split("/")[-1].upper(),"official_uri":code,"title":desc.get("title"),"publisher_unit":desc.get("unit")}
    if ident=="UK_UNEMP_RATE_history_value":
        # MGSX is reported by centre month. Core release replay uses window end.
        # Rebuild from ONS, never shift a mixed legacy archive in place.
        centre={d[:7]:v for d,v in observations}
        end={month_shift(d,1)[:7]:v for d,v in observations}
        errors=[min(abs(float(v)-lookup[str(d)[:7]]) for lookup in (centre,end) if str(d)[:7] in lookup) for d,v in zip(row["dates"],row["values"]) if str(d)[:7] in centre or str(d)[:7] in end]
        require(len(errors)>=36 and statistics.median(errors)<=0.15 and max(errors)<=0.5,"MGSX legacy history incompatible")
        observations=[(month_shift(d,1),v) for d,v in observations]
        definition.update(legacy_period_shift_months=1,period_semantics="ROLLING_3_MONTH_END")
    lf24_migration=None
    if ident=="UK_EMPLOYMENT_RATE_history_value":
        # LF24 publisher labels are centre months; align with MGSX window-end
        # only after proving the complete previous canonical centre-month history.
        old_definition=row.get("current_vintage_provenance",{}).get("definition",{})
        centre={d[:7]:v for d,v in observations}
        end_lookup={month_shift(d,1)[:7]:v for d,v in observations}
        old={str(d)[:7]:float(v) for d,v in zip(row["dates"],row["values"])}
        require(len(old)==len(row["dates"]) and len(old)>=36,"invalid LF24 legacy coverage")
        if old_definition.get("cdid")=="LF24":
            shift=old_definition.get("legacy_period_shift_months")
            require(shift in (0,1),"invalid certified period convention")
        else:
            errors={}
            for shift,lookup in ((0,centre),(1,end_lookup)):
                require(set(old)<=set(lookup),"incomplete LF24 overlap")
                errors[shift]=statistics.mean(abs(v-lookup[d]) for d,v in old.items())
            shift=min(errors,key=errors.get)
            require(errors[shift]<=.35 and errors[1-shift]-errors[shift]>=.025,"ambiguous LF24 legacy convention")
        lookup=centre if shift==0 else end_lookup
        require(set(old)<=set(lookup),"LF24 history coverage regression")
        errs=[abs(v-lookup[d]) for d,v in old.items()]
        require(statistics.median(errs)<=.15 and max(errs)<=.5,"LF24 historical identity mismatch")
        if shift==0:
            # One-time re-dating of all observations, not a new economic release.
            # Preserve every old date/value and provenance in a reversible receipt.
            require(all(e<=1e-8 for e in errs),"LF24 centre-month migration requires exact prior history")
            lf24_migration={"status":"CENTRE_TO_WINDOW_END_REDATE_NOT_NEW_OBSERVATION",
                "old_dates":list(row["dates"]),"old_values":list(row["values"]),
                "old_provenance":copy.deepcopy(row.get("current_vintage_provenance",{})),
                "exact_overlap":len(old),"month_shift":1,"official_json_sha256":sha256(raw).hexdigest()}
        observations=[(month_shift(d,1),v) for d,v in observations]
        definition.update(legacy_period_shift_months=1,period_semantics="ROLLING_3_MONTH_END")
    start=str(row["dates"][0])[:7]
    if lf24_migration is not None:start=month_shift(start+"-01",1)[:7]
    pairs=[(d[:7],v) for d,v in observations if d[:7]>=start]
    require(bool(pairs),"empty history")
    ds,vs=map(list,zip(*pairs))
    def ordinal(d):return int(d[:4])*12+int(d[5:7])
    require(ds[0]==start and ds[-1]>=str(row["last_date"])[:7] and ds[-1]<now.date().isoformat()[:7],"source does not cover canonical period or is future")
    require(all(ordinal(b)-ordinal(a)==1 for a,b in zip(ds,ds[1:])) and all(math.isfinite(v) for v in vs),"incomplete revised source history")
    expected_periods={month_shift(str(x)[:7]+"-01",1)[:7] if lf24_migration is not None else str(x)[:7] for x in row["dates"]}
    require(expected_periods<=set(ds),"historical coverage regression")
    if ident=="UK_RETAIL_VOL_history_value":require(all(v>0 for v in vs),"nonpositive retail volume index")
    if ident=="UK_PRODUCTION_history_value":
        require(all(v>0 for v in vs),"nonpositive production index")
        lookup=dict(zip(ds,vs))
        ratios=[float(v)/lookup[str(d)[:7]] for d,v in zip(row["dates"],row["values"])]
        require(len(ratios)>=36,"insufficient production overlap")
        scale=statistics.median(ratios)
        require(0.8<=scale<=1.2 and max(abs(r/scale-1) for r in ratios)<=0.08,"production source overlap incompatible")
    if ident in ("UK_EMPLOYMENT_RATE_history_value","UK_UNEMP_RATE_history_value"):
        require(all(0<v<100 for v in vs),"invalid labour percentage")
    before=str(row["last_date"])[:7]
    if lf24_migration is not None:
        require(len(ds)>=len(row["dates"]) and vs[:len(row["values"])]==row["values"],"LF24 migration loses original values")
        row["lf24_period_migration"]=lf24_migration
    old=row.get("current_vintage_provenance",{})
    changed=row["dates"]!=ds or row["values"]!=vs or old.get("definition")!=definition
    if changed:
        row.update(dates=ds,values=vs,last_date=ds[-1],last_value=vs[-1],
            current_vintage_provenance={"status":"OFFICIAL_CURRENT_REVISED_HISTORY_NOT_PIT","source_url":url,"definition":definition,
            "source_json_sha256":sha256(raw).hexdigest(),"runner_first_seen_utc":now.isoformat(),
            "source_series_first_release_PIT_certified":False,"historical_levels_may_be_revised_again":True})
    return {"currency":currency,"id":ident,"status":"READY" if changed else "NO_CHANGE","before":before,"after":ds[-1],"latest":vs[-1],"source_url":url}
def prepare(current,*,now,fetcher=fetch):
    require(now.utcoffset() is not None,"aware clock required")
    out=copy.deepcopy(current);receipts=[]
    for currency,ident in CONFIG:
        try:
            hits=[r for r in out[currency] if r["id"]==ident];require(len(hits)==1,"unique series required")
            row=copy.deepcopy(hits[0])
            result=prepare_row(currency,ident,row,now,fetcher)
            hits[0].update(row);receipts.append(result)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            receipts.append({"currency":currency,"id":ident,"status":"WITHHELD","reason":str(exc)})
    return out,{"schema":SCHEMA,"observed_at_utc":now.isoformat(),"series":receipts,"status":"READY" if any(r["status"]=="READY" for r in receipts) else "NO_CHANGE_OR_WITHHELD","first_release_PIT_certified":False,"affects_fx_core":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",required=True,type=Path);p.add_argument("--receipt",required=True,type=Path);a=p.parse_args()
    require(all(x.resolve().is_relative_to(Path("/tmp")) for x in (a.candidate,a.receipt)),"temporary outputs only")
    out,receipt=prepare(json.loads(SOURCE.read_text()),now=datetime.now(timezone.utc))
    a.candidate.parent.mkdir(parents=True,exist_ok=True)
    a.candidate.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n");a.receipt.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(receipt,sort_keys=True))
if __name__=="__main__":main()
