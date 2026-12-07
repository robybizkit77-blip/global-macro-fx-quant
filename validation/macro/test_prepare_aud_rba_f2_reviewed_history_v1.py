import unittest
from validation.macro.prepare_aud_rba_f2_reviewed_history_v1 import prepare,ANCHORS
class Tests(unittest.TestCase):
    def test_exact_append_and_unreviewed_conflict(self):
        m={"AUD":[{"id":i,"source_file":a[0],"category":"Rates","dates":["2026-01-02","2026-01-05"],"values":[4.,4.1],"last_date":"2026-01-05","last_value":4.1} for i,a in ANCHORS.items()]}
        data={i.split("_")[-1]:("2026-01-09",{"2026-01-02":4.,"2026-01-05":4.1,"2026-01-06":4.2}) for i in ANCHORS}
        out,r=prepare(m,data,"other","other")
        self.assertTrue(all(x["appended"]==1 for x in r["series"]))
        self.assertEqual(prepare(out,data,"other","other")[0],out)
        k=next(iter(data));data[k][1]["2026-01-02"]=4.3
        held,r=prepare(m,data,"other","other")
        self.assertEqual(held["AUD"][0],m["AUD"][0]);self.assertEqual(r["series"][0]["status"],"WITHHELD")
if __name__=="__main__":unittest.main()
