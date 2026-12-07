import io,unittest
from unittest.mock import patch
from hashlib import sha256
from datetime import datetime
from openpyxl import Workbook
from validation.macro.prepare_aud_abs_activity_revised_v1 import parse_book,locate,reviewed_spending,SPENDING_TRANSITION
def fixture(duplicate=False):
    w=Workbook();s=w.active;s.title="Data1"
    s.append(["","Employed ; Persons ;","Employed ; Persons ;"])
    s.append(["Unit","'000","'000"])
    s.append(["Series Type","Seasonally Adjusted","Seasonally Adjusted" if duplicate else "Trend"])
    s.append(["Series ID","A123","A456"])
    for n in range(30):s.append([datetime(2024+n//12,n%12+1,1),14000+n,14000+n])
    f=io.BytesIO();w.save(f);return f.getvalue()
class Tests(unittest.TestCase):
    def test_exact_column(self):
        old={f"{2024+n//12}-{n%12+1:02d}":14000+n for n in range(27)}
        ident,title,unit,ds,vs,med,mx=parse_book(fixture(),"employment",old,"2026-06")
        self.assertEqual(ident,"A123");self.assertEqual(vs[-1],14029);self.assertEqual(mx,0)
        with self.assertRaises(ValueError):parse_book(fixture(True),"employment",old,"2026-06")
    def test_reviewed_spending_only_with_exact_prior_vintage(self):
        t=dict(SPENDING_TRANSITION)
        def book(mult,last):
            w=Workbook();s=w.active;s.title="Data1"
            s.append(["",t["title"]]);s.append(["Unit","$ millions"])
            s.append(["Series Type","Seasonally Adjusted"]);s.append(["Series ID",t["id"]])
            for n in range(last):s.append([datetime(2024+n//12,n%12+1,1),(80000+n*10)*mult])
            f=io.BytesIO();w.save(f);return f.getvalue()
        previous=book(1,33);latest=book(1.02,34)
        t.update(previous_sha256=sha256(previous).hexdigest(),sha256=sha256(latest).hexdigest())
        old={f"{2024+n//12}-{n%12+1:02d}":80000+n*10 for n in range(33)}
        row={"current_vintage_provenance":{"source_series_id":t["id"],"source_url":t["previous_url"],"source_xlsx_sha256":t["previous_sha256"]}}
        with patch("validation.macro.prepare_aud_abs_activity_revised_v1.SPENDING_TRANSITION",t):
            self.assertTrue(reviewed_spending(row,old,t["period"],t["url"],latest,lambda _:previous))
            self.assertFalse(reviewed_spending(row,old,t["period"],t["url"],b"bad",lambda _:previous))
            with self.assertRaises(ValueError):reviewed_spending(row,old,t["period"],t["url"],latest,lambda _:b"bad")
            with self.assertRaises(ValueError):parse_book(latest,"spending",old,t["period"])
            self.assertEqual(parse_book(latest,"spending",old,t["period"],True)[0],t["id"])
    def test_locate(self):
        html='<h4>Table 1</h4><a href="/file.xlsx">Download xlsx</a><h4>Next</h4><a href="/other.xlsx">Download</a>'
        self.assertEqual(locate(html,"https://www.abs.gov.au/statistics/","Table 1"),"https://www.abs.gov.au/file.xlsx")
        with self.assertRaises(ValueError):locate(html.replace("/file.xlsx","https://example.com/file.xlsx"),"https://www.abs.gov.au/","Table 1")
    def test_unemployment_revision_and_identity(self):
        w=Workbook();s=w.active;s.title="Data1"
        s.append(["","Unemployment rate ; Persons ;","Unemployment rate ; Males ;","Unemployment rate ; Persons ;"])
        s.append(["Unit","%","%","%"])
        s.append(["Series Type","Seasonally Adjusted","Seasonally Adjusted","Trend"])
        s.append(["Series ID","A100","A200","A300"])
        for n in range(30):
            s.append([datetime(2024+n//12,n%12+1,1),4+n/100,4+n/100,4+n/100])
        def serialize():
            f=io.BytesIO();w.save(f);return f.getvalue()
        old={f"{2024+n//12}-{n%12+1:02d}":4+n/100 for n in range(27)}
        old["2025-12"]+=.1
        ident,title,unit,ds,vs,med,mx=parse_book(serialize(),"unemployment",old,"2026-06")
        self.assertEqual(ident,"A100");self.assertEqual(vs[-1],4.29)
        s.cell(3,4,"Seasonally Adjusted")
        with self.assertRaises(ValueError):parse_book(serialize(),"unemployment",old,"2026-06")
        s.cell(3,4,"Trend");s.cell(10,2).value=None
        with self.assertRaises(ValueError):parse_book(serialize(),"unemployment",old,"2026-06")
if __name__=="__main__":unittest.main()
