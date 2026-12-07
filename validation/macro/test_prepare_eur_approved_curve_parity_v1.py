import unittest,json,copy
from pathlib import Path
from validation.macro.prepare_eur_approved_curve_parity_v1 import prepare
ROOT=Path(__file__).resolve().parents[2]
class Tests(unittest.TestCase):
    def test_real_native_approved_baseline(self):
        m=json.loads((ROOT/"live_data/sections/MACRO_SERIES.json").read_text());n=json.loads((ROOT/"live_data/sections/NATIVE_RATES_DATA.json").read_text())
        out,r=prepare(m,n)
        self.assertTrue(all(x["status"] in ("READY","NO_CHANGE") for x in r["series"]),r)
        self.assertEqual(prepare(out,n)[0],out)
        bad=copy.deepcopy(n);bad["EUR"]["history2"]["values"][0]+=.001
        self.assertEqual(prepare(m,bad)[0],m)
        self.assertTrue(all(x["status"]=="WITHHELD" for x in prepare(m,bad)[1]["series"]))
if __name__=="__main__":unittest.main()
