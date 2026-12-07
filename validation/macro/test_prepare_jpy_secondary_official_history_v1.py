import unittest
from unittest.mock import patch
from datetime import date,timedelta
from validation.macro.prepare_jpy_secondary_official_history_v1 import prepare
class Tests(unittest.TestCase):
    def test_exact_append_and_conflict_isolation(self):
        ds=[(date(2026,1,1)+timedelta(days=i)).isoformat() for i in range(84)]
        h={t:{d:float(t) for d in ds[:83]} for t in (5,30)}
        c={t:{d:float(t) for d in ds[82:]} for t in (5,30)}
        m={"JPY":[{"id":f"JPY_RATES_2016_2026_{t}Y","source_file":"JPY_RATES_2016_2026.csv","category":"Rates","dates":ds[:82],"values":[float(t)]*82,"last_date":ds[81],"last_value":float(t)} for t in (5,30)]}
        n={"JPY":{"date":ds[-1],"quality":"FULL_CURRENT_OFFICIAL","source":"Japan Ministry of Finance · JGB Interest Rate · "+ds[-1],"tenors":[{"tenor":f"{t}Y","date":ds[-1],"value":float(t)} for t in (5,30)]}}
        with patch("validation.macro.prepare_jpy_secondary_official_history_v1.extract",side_effect=[h,c]):
            out,r=prepare(m,n,b"a",b"b")
        self.assertEqual([x["appended"] for x in r["series"]],[2,2])
        with patch("validation.macro.prepare_jpy_secondary_official_history_v1.extract",side_effect=[h,c]):
            self.assertEqual(prepare(out,n,b"a",b"b")[0],out)
        h[5][ds[0]]+=.1
        with patch("validation.macro.prepare_jpy_secondary_official_history_v1.extract",side_effect=[h,c]):
            self.assertEqual(prepare(m,n,b"a",b"b")[0],m)
if __name__=="__main__":unittest.main()
