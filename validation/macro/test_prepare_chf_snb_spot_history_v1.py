import unittest,copy
from datetime import date,timedelta
from validation.macro.prepare_chf_snb_spot_history_v1 import prepare,IDS
class Tests(unittest.TestCase):
    def test_exact_append_and_conflicts(self):
        ds=[(date(2026,1,1)+timedelta(days=i)).isoformat() for i in range(84)]
        m={"CHF":[{"id":i,"source_file":f"CH_CONFED_SPOT_{t}Y_history.csv","category":"Rates","dates":ds[:82],"values":[t/100]*82,"last_date":ds[81],"last_value":t/100} for t,i in IDS.items()]}
        p={"timeseries":[{"metadata":{"key":f"EPB@SNB.rendeiduebd{{CHF,{t}J}}","unit":"in percent","frequency":"P1D_L"},"values":[{"date":d,"value":t/100} for d in ds]} for t in IDS]}
        out,r=prepare(m,p,ds[-1],"official","hash")
        self.assertEqual([x["appended"] for x in r["series"]],[2]*4)
        self.assertEqual(prepare(out,p,ds[-1],"official","hash")[0],out)
        p["timeseries"][0]["values"][0]["value"]+=.01
        held,r=prepare(m,p,ds[-1],"official","hash")
        self.assertEqual(held["CHF"][0],m["CHF"][0]);self.assertEqual(r["series"][0]["status"],"WITHHELD")
        self.assertEqual(r["series"][1]["status"],"READY")
if __name__=="__main__":unittest.main()
