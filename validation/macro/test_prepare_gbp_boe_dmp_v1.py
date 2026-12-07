import unittest,io
from datetime import datetime,timezone
from openpyxl import Workbook
from validation.macro.prepare_gbp_boe_dmp_v1 import CONFIG,observations,prepare_row,discover,REVIEWED_TRANSITION
NOW=datetime(2026,11,26,tzinfo=timezone.utc)
def fixture():
    w=Workbook();w.remove(w.active)
    for key,(tab,*cols) in CONFIG.items():
        if tab not in w:w.create_sheet(tab)
        s=w[tab]
        for c in cols:
            s.cell(1,c,"High" if c==5 and len(cols)==2 else "Very high" if len(cols)==2 else "Expected" if key.endswith("Expected") else "Realised")
            if len(cols)==1:s.cell(2,c,"Single month")
        for i in range(46):
            d=datetime(2023+i//12,i%12+1,1)
            s.cell(3+i,1,d)
            for c in cols:s.cell(3+i,c,20 if len(cols)==2 else i/10)
    return w
class Tests(unittest.TestCase):
    def test_all_seven_and_idempotence(self):
        w=fixture()
        for key in CONFIG:
            obs=observations(w,key,"2026-10")
            ds=sorted(obs)[:-3];dates=[datetime.strptime(d,"%Y-%m").strftime("%b-%y") for d in ds];vs=[obs[d] for d in ds]
            row=dict(id=key,source_file="UK_BOE_DMP_LEAD_INDICATORS_history.csv",dates=dates,values=vs,last_date=dates[-1],last_value=vs[-1])
            self.assertEqual(prepare_row(row,key,obs,"2026-10","url","hash",NOW)["status"],"READY")
            self.assertEqual(prepare_row(row,key,obs,"2026-10","url","hash",NOW)["status"],"NO_CHANGE")
            broken=obs.copy();broken[ds[0]]+=5
            with self.assertRaises(ValueError):prepare_row(row,key,broken,"2026-10","url","hash",NOW)
    def test_reviewed_revision_requires_exact_two_vintage_evidence(self):
        t=REVIEWED_TRANSITION
        key=next(k for k in CONFIG if k.endswith("EmploymentExpected"))
        old=observations(fixture(),key,"2026-10")
        ds=sorted(old);dates=[datetime.strptime(d,"%Y-%m").strftime("%b-%y") for d in ds];vs=[old[d] for d in ds]
        row=dict(id=key,source_file="UK_BOE_DMP_LEAD_INDICATORS_history.csv",dates=dates,values=vs,last_date=dates[-1],last_value=vs[-1],
                 current_vintage_provenance={"source_workbook_sha256":t["previous_sha256"],"source_url":t["previous_url"]})
        from copy import deepcopy
        new={d:v+.2 for d,v in old.items()};new["2026-11"]=-.139
        evidence=(t["previous_period"],t["previous_url"],t["previous_sha256"],old)
        now=datetime(2026,12,7,tzinfo=timezone.utc)
        for bad in (None,(*evidence[:3],dict(old,**{ds[0]:99})),(evidence[0],evidence[1],"bad",old)):
            with self.assertRaises(ValueError):prepare_row(deepcopy(row),key,new,t["period"],t["url"],t["sha256"],now,bad)
        with self.assertRaises(ValueError):prepare_row(deepcopy(row),key,new,t["period"],t["url"],"bad",now,evidence)
        out=deepcopy(row);r=prepare_row(out,key,new,t["period"],t["url"],t["sha256"],now,evidence)
        self.assertEqual(r["status"],"READY")
        self.assertEqual(out["last_value"],-.139)
        self.assertEqual(len(out["reviewed_dmp_vintage_transitions"][0]["revisions"]),len(old))
        self.assertEqual(prepare_row(out,key,new,t["period"],t["url"],t["sha256"],now,evidence)["status"],"NO_CHANGE")
        self.assertEqual(len(out["reviewed_dmp_vintage_transitions"]),1)
    def test_discovery(self):
        b=io.BytesIO();fixture().save(b)
        def fetch(url):
            if url.endswith(".xlsx"):return b.getvalue(),url
            return b'<a href="/oct.xlsx">Monthly aggregate-level data October 2026</a>',url
        w,url,period,digest=discover(NOW,fetch);self.assertEqual(period,"2026-10");w.close()
if __name__=="__main__":unittest.main()
