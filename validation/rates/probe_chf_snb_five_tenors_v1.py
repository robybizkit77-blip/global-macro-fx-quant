"""Read-only SNB five-tenor exact historical overlap audit."""
import json,math
from datetime import date
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from validation.rates.check_snb_same_basis_candidate_v1 import SOURCE,EXPECTED_UNIT
ROOT=Path(__file__).resolve().parents[2]
IDS={2:"CH_CONFED_SPOT_2Y_history_value_pct",5:"CH_CONFED_SPOT_5Y_history_value_pct",10:"CH_CONFED_SPOT_10Y_history_value_pct",20:"CH_CONFED_SPOT_20Y_history_CH_CONFED_SPOT_20Y",30:"CH_CONFED_SPOT_30Y_history_value_pct"}
def main():
    m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text())["CHF"]
    rows={t:next(r for r in m if r["id"]==i) for t,i in IDS.items()}
    start=min(r["dates"][0] for r in rows.values());today=date.today().isoformat()
    print("CHF_20Y_UNMATCHED_LEGACY",json.dumps([{"date":d,"value":v,"weekday":date.fromisoformat(d).weekday()} for d,v in zip(rows[20]["dates"],rows[20]["values"]) if d in ("2026-05-14","2026-05-25")]))
    query=urlencode({"dimSel":"D0(CHF),D1(2J,5J,10J,20J,30J)","fromDate":start,"toDate":today})
    url=SOURCE+"?"+query
    try:
        req=Request(url,headers={"Accept":"application/json","User-Agent":"GMFQ-SNB-Official-History-Review/1.0"})
        with urlopen(req,timeout=25) as res:
            assert res.status==200 and "json" in res.headers.get("Content-Type","").lower()
            raw=res.read(4_000_001)
        assert 0<len(raw)<=4_000_000
        payload=json.loads(raw);series=payload["timeseries"];results=[]
        for t,row in rows.items():
            key=f"EPB@SNB.rendeiduebd{{CHF,{t}J}}"
            hits=[x for x in series if x["metadata"]["key"]==key]
            if len(hits)!=1:
                results.append({"tenor":t,"status":"WITHHELD","reason":"missing/duplicate official key"});continue
            s=hits[0];meta=s["metadata"];unit=str(meta.get("unit","")).lower();freq=meta.get("frequency")
            assert any(u in unit for u in EXPECTED_UNIT) and freq in ("P1D","P1D_L","P1BD")
            obs={}
            for x in s["values"]:
                d=x["date"];v=x["value"]
                assert date.fromisoformat(d).isoformat()==d and d<=today and d not in obs
                if v is None:continue
                assert type(v) in (float,int) and math.isfinite(v) and -5<=v<=25
                obs[d]=v
            old=dict(zip(row["dates"],row["values"]));shared=sorted(set(old)&set(obs))
            conflicts=[[d,old[d],obs[d]] for d in shared if abs(old[d]-obs[d])>1e-8]
            results.append({"tenor":t,"id":row["id"],"frequency":freq,"unit":unit,"old_count":len(old),"overlap":len(shared),"exact":len(shared)-len(conflicts),"conflicts":conflicts,"missing_old":sorted(set(old)-set(obs)),"source_start":min(obs),"source_end":max(obs),"source_latest":obs[max(obs)],"new_observations":sum(d>row["last_date"] for d in obs),"interior_missing":sum(min(old)<=d<=max(old) and d not in old for d in obs)})
        print(json.dumps({"schema":"GMFQ_SNB_FIVE_TENOR_HISTORY_DIAGNOSTIC_V1","source_url":url,"sha256":sha256(raw).hexdigest(),"series":results,"production_authorized":False},sort_keys=True))
    except Exception as e:
        print(json.dumps({"schema":"GMFQ_SNB_FIVE_TENOR_HISTORY_DIAGNOSTIC_V1","status":"WITHHELD","reason":str(e),"production_authorized":False}))
        raise
if __name__=="__main__":main()
