"""Regression using the actual nested handoff schema from failed run 47838655970."""
import copy
import unittest
from validation.macro.aud_unemployment_precision_guard_v1 import rounded_match


class PrecisionGuardTest(unittest.TestCase):
    def setUp(self):
        target = dict(currency='AUD', dimension='labour',
                      macro_series_id='AU_UNEMP_RATE_history_value',
                      series_id='AU_UNEMP_RATE', frequency='M', transformation='level')
        audit = dict(mode='live', candidate_only=True, live_data_written=False,
                     observation_date='2026-10-01', value=4.9,
                     seasonal_adjustment='seasonally adjusted')
        provenance = dict(authority='Australian Bureau of Statistics',
                          source='Australian Bureau of Statistics',
                          adapter='validation/sources/aud_abs_core.py',
                          transport='OFFICIAL_DIRECT', adapter_mode='live',
                          adapter_audit=audit)
        self.receipt = dict(schema='GMFQ_MACRO_ADAPTER_PIT_HANDOFF_V1',
                            status='PASS', mode='live', target=target,
                            candidate_only=True, live_data_written=False,
                            provenance=provenance)
        self.candidate = dict(**target, observation_date='2026-10-01', value=4.9,
                              source='Australian Bureau of Statistics', unit='%',
                              candidate_only=True, live_data_written=False,
                              provenance=copy.deepcopy(provenance))
        self.row = dict(id=target['macro_series_id'], dates=['2026-10-01'],
                        values=[4.8648326], unit='%',
                        current_vintage_provenance=dict(source_series_id='A84423050A',
                           status='ABS_CURRENT_REVISED_HISTORY_NOT_PIT'))
        self.heat = dict(as_of='2026-10-01', latest_value=4.9)

    def check(self):
        return rounded_match(self.candidate, self.row, self.heat, self.receipt)

    def test_exact_replay_and_no_mutation(self):
        before = copy.deepcopy((self.candidate, self.row, self.heat, self.receipt))
        self.assertTrue(self.check())
        self.assertEqual(before, (self.candidate, self.row, self.heat, self.receipt))

    def test_candidate_negative_cases(self):
        for patch in (dict(value=5.0), dict(observation_date='2026-11-01'),
                      dict(observation_date='2026-09-01'), dict(series_value=4.85),
                      dict(source='UNVERIFIED'), dict(currency='CAD'),
                      dict(unit='index'), dict(dimension='inflation')):
            with self.subTest(patch=patch):
                self.setUp()
                self.candidate.update(patch)
                self.assertFalse(self.check())

    def test_wrong_or_missing_audit(self):
        for patch in (dict(seasonal_adjustment='unadjusted'), dict(mode='fixture'),
                      dict(value=4.8), dict(observation_date='2026-09-01')):
            with self.subTest(patch=patch):
                self.setUp()
                for obj in (self.candidate, self.receipt):
                    obj['provenance']['adapter_audit'].update(patch)
                self.assertFalse(self.check())
        self.setUp()
        del self.receipt['provenance']
        self.assertFalse(self.check())

    def test_wrong_canonical_identity_and_heat(self):
        for field, value in (('source_series_id', 'OTHER'), ('status', 'UNKNOWN')):
            with self.subTest(field=field):
                self.setUp()
                self.row['current_vintage_provenance'][field] = value
                self.assertFalse(self.check())
        self.setUp()
        self.heat['latest_value'] = 4.8
        self.assertFalse(self.check())
        self.setUp()
        self.row['values'][-1] = 4.74
        self.assertFalse(self.check())

    def test_missing_or_unverified_receipt(self):
        for patch in (dict(status='FAIL'), dict(mode='fixture'), dict(live_data_written=True)):
            with self.subTest(patch=patch):
                self.setUp()
                self.receipt.update(patch)
                self.assertFalse(self.check())
