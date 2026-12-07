import copy,unittest
from datetime import date,timedelta
from validation.macro.prepare_native_rates_history_parity_v1 import prepare,SOURCES
def fixture():
    m={};n={};ds=[(date(2026,1,1)+timedelta(days=i)).isoformat() for i in range(85)]
    for c,s in SOURCES.items():
        m[c]=[];n[c]={"date":ds[-1],"source":s+ds[-1],"quality":"FULL_CURRENT_OFFICIAL"}
        for t in (2,10):
            vs=[t/10+i/100 for i in range(85)]
            def h(d,v):return {"dates":d,"values":v,"last_date":d[-1],"last_value":v[-1]}
            m[c].append({**h(ds[:82],vs[:82]),"id":f"{c}_RATES_2016_2026_{t}Y","source_file":f"{c}_RATES_2016_2026.csv","category":"Rates"})
            n[c][f"history{t}"]=h(ds,vs);n[c][f"{t}Y"]=vs[-1]
    return m,n
class Tests(unittest.TestCase):
    def test_append_and_idempotence(self):
        m,n=fixture();out,r=prepare(m,n,"2026-12-07")
        self.assertEqual(sum(x["appended"] for x in r["series"]),18)
        for c in m:
            for a,b in zip(m[c],out[c]):
                self.assertEqual(a["dates"],b["dates"][:82]);self.assertEqual(a["values"],b["values"][:82])
        self.assertEqual(prepare(out,n,"2026-12-07")[0],out)
    def test_overlap_conflict_holds_pair(self):
        m,n=fixture();n["GBP"]["history2"]["values"][0]+=.01
        out,r=prepare(m,n,"2026-12-07")
        self.assertEqual(out["GBP"],m["GBP"]);self.assertEqual([x["status"] for x in r["series"][:2]],["WITHHELD"]*2)
        self.assertNotEqual(out["JPY"],m["JPY"])
    def test_wrong_basis(self):
        m,n=fixture();n["CAD"]["source"]="other"
        self.assertEqual(prepare(m,n,"2026-12-07")[0]["CAD"],m["CAD"])
if __name__=="__main__":unittest.main()
