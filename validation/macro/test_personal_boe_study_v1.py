import unittest,tempfile
from pathlib import Path
from validation.macro.personal_boe_study_v1 import private_path,check_scope,ROOT
class PrivateStudy(unittest.TestCase):
    def test_outside_repo(self):
        with self.assertRaises(ValueError):private_path(ROOT/"private.json")
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.assertEqual(private_path(p/"private.json"),p/"private.json")
            (p/".git").mkdir()
            with self.assertRaises(ValueError):private_path(p/"private.json")
    def test_scope_and_history(self):
        import copy
        row={"id":"GBP_RATES_2016_2026_5Y","dates":["2026-09-22"],"values":[4.5]}
        old={"GBP":[row],"USD":[{"id":"other","dates":[],"values":[]}]};new=copy.deepcopy(old)
        new["GBP"][0]["dates"].append("2026-12-04");new["GBP"][0]["values"].append(4.7)
        self.assertEqual(check_scope(old,new),{row["id"]})
        new["GBP"][0]["values"][0]=9
        with self.assertRaises(ValueError):check_scope(old,new)
if __name__=="__main__":unittest.main()
