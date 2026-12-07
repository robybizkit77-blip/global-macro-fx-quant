"""Read-only ABS household spending vintage comparison with exact certified series ID."""
import io,json,math,statistics
from datetime import datetime
from hashlib import sha256
from openpyxl import load_workbook
from validation.macro.prepare_aud_abs_activity_revised_v1 import SOURCE,CONFIG,locate,text,fetch_text,fetch_bytes,parse_reference_period,text_from_html
KEY="AU_HOUSEHOLD_SPENDING_history_value"
ID="A130200584T"
TITLE="Household spending ;  Total (Household Spending Categories) ;  Australia ;  Current Price ;"
def extract(raw):
    book=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
    matches=[]
    try:
        for sheet in book:
            if not sheet.title.lower().startswith("data"):continue
            rows=list(sheet.iter_rows(values_only=True))
            first=next((i for i,r in enumerate(rows) if r and isinstance(r[0],datetime)),None)
            if first is None or not 3<=first<=30:continue
            for c in range(1,max(len(r) for r in rows[:first])):
                fields=[(text(r[0]),text(r[c]) if c<len(r) else "") for r in rows[:first]]
                ident=next((v for k,v in fields if k.lower()=="series id"),"")
                if ident!=ID:continue
                unit=next((v.lower() for k,v in fields if k.lower() in ("unit","units")),"")
                assert fields[0][1]==TITLE and unit=="$ millions"
                assert "seasonally adjusted" in " ".join(v for _,v in fields).lower()
                obs={}
                for r in rows[first:]:
                    if not r or not isinstance(r[0],datetime) or c>=len(r) or r[c] is None:continue
                    p=r[0].strftime("%Y-%m");v=r[c]
                    assert p not in obs and type(v) in (int,float) and math.isfinite(v) and v>0
                    obs[p]=float(v)
                matches.append(obs)
        assert len(matches)==1
        return matches[0]
    finally:book.close()
def compare(a,b):
    assert set(a)<=set(b)
    errors=[abs(b[d]-v)/v for d,v in a.items()]
    return {"overlap":len(a),"median_relative_error":statistics.median(errors),"max_relative_error":max(errors),
            "revisions":[{"period":d,"old":v,"new":b[d]} for d,v in sorted(a.items()) if v!=b[d]],
            "new_tail":{d:v for d,v in sorted(b.items()) if d>max(a)}}
def main():
    row=next(r for r in json.loads(SOURCE.read_text())["AUD"] if r["id"]==KEY)
    provenance=row["current_vintage_provenance"];assert provenance["source_series_id"]==ID
    old=dict(zip(row["dates"],row["values"]));assert len(old)==len(row["dates"])
    prior_url=provenance["source_url"];prior_raw=fetch_bytes(prior_url)
    prior_digest=sha256(prior_raw).hexdigest();assert prior_digest==provenance["source_xlsx_sha256"]
    prior=extract(prior_raw);assert set(old)<=set(prior)
    url,heading,*_=CONFIG[KEY];html=fetch_text(url);y,m=parse_reference_period(text_from_html(html))
    latest_url=locate(html,url,heading);raw=fetch_bytes(latest_url);latest=extract(raw)
    assert max(latest)==f"{y:04d}-{m:02d}" and max(prior)<max(latest)
    print(json.dumps({"schema":"GMFQ_ABS_SPENDING_VINTAGE_DIAGNOSTIC_V1","source_id":ID,
        "previous_url":prior_url,"previous_sha256":prior_digest,
        "latest_url":latest_url,"latest_sha256":sha256(raw).hexdigest(),
        "canonical_to_previous":compare(old,prior),"canonical_to_latest":compare(old,latest),
        "publisher_revision":compare({d:v for d,v in prior.items() if d>=min(old)},latest),
        "production_authorized":False},sort_keys=True))
if __name__=="__main__":main()
