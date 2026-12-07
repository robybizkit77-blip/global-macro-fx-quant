import unittest,copy
from datetime import date,timedelta
from validation.macro.prepare_chf_snb_spot_history_v1 import prepare,IDS
class Tests(unittest.TestCase):
    def test_exact_append_and_conflicts(self):
        ds=[(date(2026,1,1)+timedelta(days=i)).isoformat() for i in range(84)]
        m={"CHF":[{"id":i,"source_file":f"CH_CONFED_SPOT_{t}Y_history.csv","category":"Rates","dates":ds[:82],"values":[t/100]*82,"last_date":ds[81],"last_value":t/100} for t,i in IDS.items()]}
        p={"timeseries":[{"metadata":{"key":f"EPB@SNB.rendeiduebd{{CHF,{t}J}}","unit":"in percent","frequency":"P1D_L"},"values":[{"date":d,"value":t/100} for d in ds]} for t in IDS]}
        out,r=prepare(m,p,ds[-1],"official","hash")
        self.assertEqual([x["appended"] for x in r["series"]],[2]*len(IDS))
        self.assertEqual(prepare(out,p,ds[-1],"official","hash")[0],out)
        p["timeseries"][0]["values"][0]["value"]+=.01
        held,r=prepare(m,p,ds[-1],"official","hash")
        self.assertEqual(held["CHF"][0],m["CHF"][0]);self.assertEqual(r["series"][0]["status"],"WITHHELD")
        self.assertEqual(r["series"][1]["status"],"READY")
    def test_reviewed_holidays_and_archive(self):
        ds=[(date(2026,5,8)+timedelta(days=i)).isoformat() for i in range(116) if (date(2026,5,8)+timedelta(days=i)).weekday()<5]
        self.assertEqual(len(ds),82)
        vs=[0.6]*len(ds)
        for d,v in (("2026-05-14",0.632),("2026-05-25",0.763)):
            i=ds.index(d);vs[i-1]=vs[i]=v
        vs[-1]=0.611
        row={"id":IDS[20],"source_file":"CH_CONFED_SPOT_20Y_history.csv","category":"Rates","dates":ds,"values":vs,"last_date":ds[-1],"last_value":vs[-1]}
        m={"CHF":[row]}
        source=[{"date":d,"value":v} for d,v in zip(ds,vs) if d not in ("2026-05-14","2026-05-25")]+[{"date":"2026-09-01","value":0.62}]
        p={"timeseries":[{"metadata":{"key":"EPB@SNB.rendeiduebd{CHF,20J}","unit":"in percent","frequency":"P1D_L"},"values":source}]}
        out,r=prepare(m,p,"2026-09-01","official","hash")
        self.assertEqual(out["CHF"][0]["last_date"],"2026-09-01")
        self.assertEqual(out["CHF"][0]["reviewed_snb_20y_legacy_archive"]["previous_dates"],ds)
        self.assertEqual(prepare(out,p,"2026-09-01","official","hash")[0],out)
        p["timeseries"][0]["values"].pop(0)
        self.assertEqual(prepare(m,p,"2026-09-01","official","hash")[0],m)
if __name__=="__main__":unittest.main()
