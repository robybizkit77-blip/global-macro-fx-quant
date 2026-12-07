"""Read-only comparison of current BoE DMP and the preceding official edition."""
from __future__ import annotations
import json, statistics
from datetime import datetime, timezone
from validation.macro.prepare_gbp_boe_dmp_v1 import CONFIG, SOURCE, discover, observations
from validation.macro.probe_gbp_dmp_monthly_v1 import month

def compare(left,right):
    common=sorted(set(left)&set(right))
    changes=[{"month":d,"before":left[d],"after":right[d],"delta":round(right[d]-left[d],8)} for d in common if abs(right[d]-left[d])>.00051]
    errors=[abs(right[d]-left[d]) for d in common]
    return {"overlap":len(common),"missing_from_right":sorted(set(left)-set(right)),
            "new_periods":{d:right[d] for d in sorted(set(right)-set(left))},
            "median_abs":statistics.median(errors) if errors else None,
            "max_abs":max(errors) if errors else None,"changes":changes}

def main():
    current=json.loads(SOURCE.read_text())
    now=datetime.now(timezone.utc)
    latest,url,period,digest=discover(now, __import__("validation.macro.probe_gbp_dmp_monthly_v1",fromlist=["fetch"]).fetch)
    # Discovery searches from the month preceding its as-of date.
    previous_asof=datetime.strptime(period+"-01","%Y-%m-%d").replace(tzinfo=timezone.utc)
    prior,purl,pperiod,pdigest=discover(previous_asof, __import__("validation.macro.probe_gbp_dmp_monthly_v1",fromlist=["fetch"]).fetch)
    try:
        assert pperiod<period and purl!=url and pdigest!=digest
        reports=[]
        for ident in CONFIG:
            hits=[r for r in current["GBP"] if r["id"]==ident]
            assert len(hits)==1
            r=hits[0];old={month(d):float(v) for d,v in zip(r["dates"],r["values"])}
            assert len(old)==len(r["dates"]) and None not in old
            before=observations(prior,ident,pperiod);after=observations(latest,ident,period)
            assert set(old)<=set(before) and set(old)<=set(after)
            reports.append({"id":ident,"canonical_to_previous":compare(old,before),
                            "canonical_to_latest":compare(old,after),
                            "publisher_revision":compare(before,after)})
        print(json.dumps({"schema":"GMFQ_DMP_VINTAGE_DRIFT_V1","mode":"READ_ONLY_NO_ADMISSION",
                          "previous":{"url":purl,"period":pperiod,"sha256":pdigest},
                          "latest":{"url":url,"period":period,"sha256":digest},"series":reports},sort_keys=True))
    finally:
        prior.close();latest.close()
if __name__=="__main__":
    main()
