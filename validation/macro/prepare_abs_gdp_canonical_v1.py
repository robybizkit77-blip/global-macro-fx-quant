"""Bridge verified ABS editions into the display history, not the PIT training ledger."""
from __future__ import annotations
import argparse, copy, json, math
from datetime import datetime, timezone
from pathlib import Path
from validation.macro.abs_quarterly_gdp_v1 import ARCHIVE, ROOT, archive_for, previous_quarter, quarter_parts

ID = "AU_REAL_GDP_QOQ_ABS_history_value"
UNIT = "% QoQ, seasonally adjusted chain volume"
SOURCE = ROOT / "live_data/sections/MACRO_SERIES.json"

def need(ok, message):
    if not ok:
        raise ValueError(message)

def month(q):
    y, n = quarter_parts(q)
    return f"{y:04d}-{3*n:02d}"

def ordinal(d):
    need(len(d)==7 and d[4]=="-" and d[5:] in ("03","06","09","12"), "invalid quarter month")
    return int(d[:4])*4 + int(d[5:])//3

def prepare(current, editions, now):
    need(now.utcoffset() is not None, "aware clock required")
    out = copy.deepcopy(current)
    hits = [r for r in out["AUD"] if r["id"]==ID]
    need(len(hits)==1, "unique ABS GDP series required")
    row = hits[0]
    need(row["unit"]==UNIT and row["frequency"]=="Q" and row["source_file"].startswith("ABS Australian National Accounts"), "series identity mismatch")
    ds, vs = row["dates"], row["values"]
    need(len(ds)==len(vs)>=30 and row["last_date"]==ds[-1] and row["last_value"]==vs[-1], "invalid canonical series")
    need(all(ordinal(b)==ordinal(a)+1 for a,b in zip(ds,ds[1:])), "quarter gap or duplicate")
    need(all(type(v) in (float,int) and math.isfinite(v) and -30<v<30 for v in vs), "invalid history values")
    before = ds[-1]
    revisions = copy.deepcopy(row.get("abs_edition_bridge",{}).get("revisions",[]))
    applied = []
    for e in editions:
        target = month(e["quarter"])
        if target <= ds[-1]:
            continue
        need(datetime.fromisoformat(e["first_observed_at_utc"])<=now, "future archive")
        prior = month(previous_quarter(e["quarter"]))
        need(ds[-1]==prior and ordinal(target)==ordinal(prior)+1, "unverified gap: no append")
        current_value, prior_value = e["reported_value"], e["prior_qoq"]
        need(all(type(v) in (float,int) and math.isfinite(v) and -30<v<30 for v in (current_value,prior_value)), "invalid edition values")
        old = vs[-1]
        # The only revised overlap admitted is the explicit same-edition preceding
        # quarter. Retain the former canonical value with source evidence; never
        # modify the archive or label this display history as a PIT vintage.
        if old != prior_value:
            revisions.append({"date":prior,"previous_canonical_value":old,"revised_value":prior_value,
                              "publisher_release_day":e["publisher_release_day"],"source_url":e["source_url"],
                              "source_html_sha256":e["source_html_sha256"],"first_observed_at_utc":e["first_observed_at_utc"]})
            vs[-1]=prior_value
        ds.append(target)
        vs.append(current_value)
        row.update(last_date=target,last_value=current_value)
        row["abs_edition_bridge"]={"status":"OFFICIAL_EDITION_TAIL_NOT_FULL_REVISED_HISTORY_NOT_PIT",
            "source_url":e["source_url"],"source_html_sha256":e["source_html_sha256"],
            "publisher_release_day":e["publisher_release_day"],"first_observed_at_utc":e["first_observed_at_utc"],
            "latest_quarter":e["quarter"],"same_edition_prior_qoq":prior_value,
            "source_series_first_release_PIT_certified":False,"revisions":revisions}
        applied.append(target)
    return out, {"schema":"GMFQ_ABS_GDP_CANONICAL_BRIDGE_V1","status":"READY" if applied else "NO_CHANGE",
                 "id":ID,"before":before,"after":row["last_date"],"latest":row["last_value"],
                 "appended":applied,"revisions":revisions,"first_release_PIT_certified":False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--receipt",type=Path,required=True)
    a=p.parse_args()
    need(all(x.resolve().is_relative_to(Path("/tmp")) for x in (a.candidate,a.receipt)), "temporary output only")
    old=json.loads(SOURCE.read_text())
    out,receipt=prepare(old,archive_for(ARCHIVE)["editions"],datetime.now(timezone.utc))
    changed=[(c,x["id"]) for c in old for x,y in zip(old[c],out[c]) if x!=y]
    need(changed==([("AUD",ID)] if receipt["status"]=="READY" else []), "unexpected scope")
    for path in (a.candidate,a.receipt):
        path.parent.mkdir(parents=True,exist_ok=True)
    a.candidate.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
    a.receipt.write_text(json.dumps(receipt,sort_keys=True)+"\n")
    print(json.dumps(receipt,sort_keys=True))
if __name__=="__main__":
    main()
