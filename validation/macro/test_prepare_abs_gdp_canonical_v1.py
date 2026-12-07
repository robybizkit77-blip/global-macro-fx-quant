import copy, unittest
from datetime import datetime, timezone
from validation.macro.prepare_abs_gdp_canonical_v1 import ID, UNIT, prepare

NOW=datetime(2026,12,7,18,tzinfo=timezone.utc)
EDITION=dict(quarter="2026Q3",reported_value=.3,prior_qoq=.5,
             publisher_release_day="2026-12-02",first_observed_at_utc="2026-12-07T17:35:25+00:00",
             source_url="https://www.abs.gov.au/example",source_html_sha256="a"*64)
def fixture():
    ds=[f"{y}-{m:02d}" for y in range(2018,2027) for m in (3,6,9,12) if (y,m)<=(2026,6)]
    return {"AUD":[dict(id=ID,unit=UNIT,frequency="Q",source_file="ABS Australian National Accounts · June 2026",
                       dates=ds,values=[.4]*len(ds),last_date=ds[-1],last_value=.4),{"id":"other"}],
            "EUR":[{"id":"untouched"}]}
class Bridge(unittest.TestCase):
    def test_revision_and_append_are_scoped_and_idempotent(self):
        old=fixture(); baseline=copy.deepcopy(old)
        new,r=prepare(old,[EDITION],NOW)
        self.assertEqual(old,baseline)
        self.assertEqual(new["EUR"],old["EUR"])
        self.assertEqual(new["AUD"][1],old["AUD"][1])
        a,b=old["AUD"][0],new["AUD"][0]
        self.assertEqual(b["dates"][:-1],a["dates"])
        self.assertEqual(b["values"][:-2],a["values"][:-1])
        self.assertEqual(b["values"][-2:],[.5,.3])
        self.assertEqual(b["last_date"],"2026-09")
        self.assertEqual(r["revisions"][0]["previous_canonical_value"],.4)
        self.assertFalse(r["first_release_PIT_certified"])
        again,receipt=prepare(new,[EDITION],NOW)
        self.assertEqual(again,new)
        self.assertEqual(receipt["status"],"NO_CHANGE")
    def test_gap_future_wrong_identity_and_duplicate_fail(self):
        for bad in [dict(EDITION,quarter="2026Q4"),dict(EDITION,first_observed_at_utc="2027-01-01T00:00:00+00:00")]:
            with self.assertRaises(ValueError): prepare(fixture(),[bad],NOW)
        wrong=fixture();wrong["AUD"][0]["unit"]="YoY"
        with self.assertRaises(ValueError): prepare(wrong,[EDITION],NOW)
        duplicate=fixture();duplicate["AUD"].append(copy.deepcopy(duplicate["AUD"][0]))
        with self.assertRaises(ValueError): prepare(duplicate,[EDITION],NOW)
