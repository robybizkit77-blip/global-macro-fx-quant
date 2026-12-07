#!/usr/bin/env python3
"""Adversarial validation of research-only same-listed-futures 1D/1W moves."""
from __future__ import annotations

import copy
import json
import unittest
from datetime import date
from pathlib import Path

from build_fxv2_same_contract_repricing_v1 import TARGET, build, SCHEMA
from ois_same_contract_history_v1 import HISTORY, SOURCE, load_history
from reconcile_ois_secondary_conflicts_v1 import CONFLICTS, read_conflicts


class SameContractResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.feed = json.loads(SOURCE.read_text(encoding="utf-8"))
        cls.archive = load_history(HISTORY)
        cls.conflicts = read_conflicts(CONFLICTS)
        cls.result = build(cls.feed, cls.archive, cls.conflicts)

    def test_strict_source_and_live_asset_parity(self):
        a = self.result
        self.assertEqual(a["schema"], SCHEMA)
        self.assertEqual(set(a["currencies"]), {"USD", "EUR", "CHF"})
        self.assertEqual(a["summary"]["horizons"], 9)
        self.assertEqual(a["summary"]["generated_ois_signals"], 0)
        self.assertEqual(a["summary"]["generated_fx_signals"], 0)
        self.assertFalse(a["eligible_for_fx_engine"])
        self.assertFalse(a["eligible_for_policy_repricing_signals"])
        self.assertTrue(a["unknown_is_null_not_zero"])
        self.assertEqual(json.loads(TARGET.read_text(encoding="utf-8")), a)

    def test_no_fake_source_update_from_rechecking_same_market_bars(self):
        refreshed = copy.deepcopy(self.feed)
        # A later collector run with the exact same dated bars must NOT
        # manufacture a newer observation or republish a timestamp-only file.
        from datetime import datetime, timedelta, timezone
        previous = datetime.fromisoformat(
            self.feed["generated_at_utc"].replace("Z", "+00:00"))
        refreshed["generated_at_utc"] = (
            previous + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        result = build(refreshed, self.archive, self.conflicts)
        self.assertEqual(result, self.result)
        self.assertNotEqual(result["source_capture_at_utc"],
                            refreshed["generated_at_utc"])

    def test_exact_previous_weekday_and_seven_day_identity(self):
        for ccy, tenors in self.result["currencies"].items():
            for tenor, row in tenors.items():
                for key in ("one_day", "one_week"):
                    p = row[key]
                    if not p:
                        self.assertIsNone(row["change_1d_bp" if key == "one_day" else "change_1w_bp"])
                        continue
                    self.assertTrue(p["same_contract"])
                    self.assertTrue(p["same_expiration"])
                    self.assertTrue(p["not_policy_rate"])
                    diff = (date.fromisoformat(p["to_date"]) -
                            date.fromisoformat(p["from_date"])).days
                    if key == "one_week":
                        self.assertEqual(diff, 7, (ccy, tenor, p))
                    else:
                        self.assertIn(diff, (1, 3), (ccy, tenor, p))
                    self.assertAlmostEqual(p["change_bp"],
                        (p["current_rate_pct"] - p["reference_rate_pct"]) * 100, places=3)

    def test_live_research_move_not_ois_and_not_cross_contract_roll(self):
        # These values are read dynamically from signed daily bars; never
        # fix a *future* daily market print as a permanent test expectation.
        for code, tenor in (("USD", "12m"), ("EUR", "12m"), ("CHF", "6m")):
            row = self.result["currencies"][code][tenor]
            self.assertIs(row["official_ois"], False)
            self.assertIs(row["policy_repricing_signal"], False)
            self.assertIsNone(row["fx_signal"])
            if row["one_day"]:
                self.assertNotEqual(row["one_day"]["from_date"], row["one_day"]["to_date"])

    def archived_clean_fixture(self):
        # Fixed, previously signed REAL archive observations, never today's
        # feed availability. The production archive and conflict journal are
        # not altered. The replay cannot generate live data or signals.
        code, tenor, contract = "EUR", "6m", "FST3G2027"
        day, prior = "2026-10-19", "2026-10-16"
        r = next(x for x in self.archive if
                 (x["currency"], x["contract"], x["observation_date"]) ==
                 (code, contract, day))
        self.assertTrue(any((x["currency"], x["contract"], x["observation_date"]) ==
                            (code, contract, prior) for x in self.archive))
        disputed = {tuple(e["key"]) for e in self.conflicts}
        self.assertNotIn((code, contract, day), disputed)
        self.assertNotIn((code, contract, prior), disputed)
        fed = copy.deepcopy(self.feed)
        for entry in fed["currencies"].values():
            entry["horizons"] = {}
            entry["status"] = "LIVE_SECONDARY_INDICATIVE_ONLY"
            entry.pop("source_conflict_keys", None)
            entry.pop("source_conflict_status", None)
        fed["generated_at_utc"] = r["first_seen_at_utc"]
        fed["currencies"][code]["horizons"][tenor] = {
            "contract": r["contract"], "symbol": r["symbol"],
            "expiration": r["expiration"], "quote_as_of": r["observation_date"],
            "futures_price": r["futures_price"], "rate": r["implied_rate"],
            "quote_timestamp_source": r["source_timestamp_evidence"],
            "quote_timestamp_verified": True,
            "mapping": "nearest dated listed contract expiry to today+180d; no interpolation",
        }
        row = build(fed, self.archive, self.conflicts)["currencies"][code][tenor]
        self.assertEqual(row["status"], "VERIFIED_SAME_CONTRACT_PRICE_CHANGE")
        self.assertEqual(row["one_day"]["from_date"], prior)
        return code, tenor, row, fed

    def test_missing_previous_session_is_null_not_older_rate(self):
        ccy, tenor, source, fed = self.archived_clean_fixture()
        reference = source["one_day"]["from_date"]
        data = [r for r in self.archive if not (r["currency"] == ccy and
                r["contract"] == source["contract"] and
                r["observation_date"] == reference)]
        row = build(fed, data, self.conflicts)["currencies"][ccy][tenor]
        self.assertIsNone(row["one_day"])
        self.assertIsNone(row["change_1d_bp"])

    def test_missing_current_archive_never_becomes_verified(self):
        ccy, tenor, source, fed = self.archived_clean_fixture()
        data = [r for r in self.archive if not (r["currency"] == ccy and
                r["contract"] == source["contract"] and
                r["observation_date"] == source["as_of"])]
        row = build(fed, data, self.conflicts)["currencies"][ccy][tenor]
        self.assertEqual(row["status"], "CURRENT_NOT_YET_ARCHIVED")
        self.assertIsNone(row["one_day"])
        self.assertIsNone(row["one_week"])

    def test_current_source_mutation_is_rejected(self):
        ccy, tenor, _, fed = self.archived_clean_fixture()
        q = fed["currencies"][ccy]["horizons"][tenor]
        q["rate"] += 0.01
        q["futures_price"] -= 0.01
        with self.assertRaisesRegex(ValueError, "immutable current quote changed"):
            build(fed, self.archive, self.conflicts)

    def test_no_live_verified_quotes_is_valid_fail_closed(self):
        fed = copy.deepcopy(self.feed)
        for entry in fed["currencies"].values():
            entry["horizons"] = {}
            entry["status"] = "LIVE_SECONDARY_INDICATIVE_ONLY"
            entry.pop("source_conflict_keys", None)
            entry.pop("source_conflict_status", None)
        result = build(fed, self.archive, self.conflicts)
        self.assertEqual(result["summary"]["with_verified_1d"], 0)
        self.assertEqual(result["summary"]["with_verified_1w"], 0)
        self.assertEqual(result["summary"]["withheld_or_unmatched"], 9)
        self.assertFalse(result["eligible_for_fx_engine"])
        for rows in result["currencies"].values():
            for row in rows.values():
                self.assertIsNone(row["rate_pct"])
                self.assertIsNone(row["change_1d_bp"])
                self.assertIsNone(row["change_1w_bp"])
                self.assertFalse(row["official_ois"])

    def test_disputed_previous_day_never_used_as_reference(self):
        # The signed EUR FST3U2027 30 Oct 2026 quote is disputed. Build a
        # synthetic current-feed recheck of its clean 2 Nov bar, for which
        # 30 Oct would otherwise be the previous calendar weekday.
        fed = copy.deepcopy(self.feed)
        r = next(x for x in self.archive if x["currency"] == "EUR"
                 and x["contract"] == "FST3U2027"
                 and x["observation_date"] == "2026-11-02")
        for entry in fed["currencies"].values():
            entry["horizons"] = {}
            entry["status"] = "LIVE_SECONDARY_INDICATIVE_ONLY"
            entry.pop("source_conflict_keys", None)
            entry.pop("source_conflict_status", None)
        fed["generated_at_utc"] = r["first_seen_at_utc"]
        fed["currencies"]["EUR"]["horizons"]["12m"] = {
            "contract": r["contract"],
            "symbol": r["symbol"],
            "expiration": r["expiration"],
            "quote_as_of": r["observation_date"],
            "futures_price": r["futures_price"],
            "rate": r["implied_rate"],
            "quote_timestamp_source": r["source_timestamp_evidence"],
            "quote_timestamp_verified": True,
            "mapping": "nearest dated listed contract expiry to today+365d; no interpolation",
        }
        disputed = ["EUR", r["contract"], "2026-10-30"]
        self.assertTrue(any(event["key"] == disputed for event in self.conflicts))
        without_dispute = [event for event in self.conflicts if event["key"] != disputed]
        control = build(fed, self.archive, without_dispute)["currencies"]["EUR"]["12m"]
        self.assertEqual(control["one_day"]["from_date"], "2026-10-30")
        result = build(fed, self.archive, self.conflicts)
        row = result["currencies"]["EUR"]["12m"]
        self.assertEqual(row["as_of"], "2026-11-02")
        self.assertEqual(row["rate_pct"], r["implied_rate"])
        self.assertIsNone(row["change_1d_bp"])
        self.assertIsNone(row["one_day"])
        self.assertIsNone(row["change_1w_bp"])

    def test_quarantine_is_a_hard_guard_against_original_revision(self):
        # Removing a conflict event should FAIL its chain check when the
        # current feed's quarantine metadata still points to that event.
        e = copy.deepcopy(self.conflicts)
        bad = copy.deepcopy(e[0])
        bad["event_id"] = "0" * 64
        e[0] = bad
        with self.assertRaises(ValueError):
            build(self.feed, self.archive, e)


if __name__ == "__main__":
    unittest.main(verbosity=2)
