import copy
import unittest
from validation.fetch_rates_usd_jpy import parse_treasury
from validation.rates.secondary_tenors_v1 import apply_secondary,secondary_only_change
from validation.rates.verify_weekly_rate_change_contract_v1 import validate,LIVE
import json

class TestSecondary(unittest.TestCase):
    def test_exact_row(self):
        src=parse_treasury(b'Date,2 Yr,5 Yr,10 Yr,30 Yr\n12/03/2026,4.0,4.2,4.3,4.8\n12/04/2026,4.1,4.4,4.5,4.9\n')
        self.assertEqual((src['date'],src['5Y'],src['30Y']),('2026-12-04',4.4,4.9))
    def test_missing_and_ambiguous_never_filled(self):
        src=parse_treasury(b'Date,2 Yr,5 Yr,5 Year,10 Yr,30 Yr\n12/03/2026,4,4.2,4.2,4.3,4.8\n12/04/2026,4.1,4.4,4.5,4.5,nan\n')
        self.assertNotIn('5Y',src);self.assertNotIn('30Y',src)
    def test_duplicate_day_no_secondary(self):
        src=parse_treasury(b'Date,2 Yr,5 Yr,10 Yr,30 Yr\n12/04/2026,4.1,4.4,4.5,4.9\n12/04/2026,4.1,4.4,4.5,4.9\n')
        self.assertNotIn('5Y',src)
    def test_current_date_secondary_only(self):
        current=json.loads(LIVE.read_text())
        previous=copy.deepcopy(current)
        row=previous['USD']
        for t in row['tenors']:
            if t['tenor'] in ('5Y','30Y'): t['date']='2026-09-01'
        candidate=copy.deepcopy(previous)
        src={'date':row['date'],'5Y':4.45,'30Y':4.95}
        self.assertEqual(len(apply_secondary('USD',candidate['USD'],src)),2)
        self.assertTrue(secondary_only_change('USD',row,candidate['USD']))
        self.assertEqual(validate(candidate,reference=previous)['summary']['changed_currencies'],['USD'])
        self.assertEqual(apply_secondary('USD',candidate['USD'],src),[])
        candidate['USD']['freshness_note']='unrelated change'
        with self.assertRaises(ValueError): validate(candidate,reference=previous)
    def test_wrong_currency_or_old_source(self):
        row={'date':'2026-12-04','tenors':[{'tenor':'5Y','value':4.0,'date':'2026-09-01'}]}
        before=copy.deepcopy(row)
        self.assertEqual(apply_secondary('CHF',row,{'date':'2026-12-04','5Y':4.5}),[])
        self.assertEqual(apply_secondary('USD',row,{'date':'2026-12-03','5Y':4.5}),[])
        self.assertEqual(row,before)
