"""Narrow no-change recognition for the official ABS monthly unemployment release.
This does not certify that the full-precision vintage is unrevised.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def rounded_match(candidate, row, heat, receipt):
    try:
        provenance = receipt['provenance']
        audit = provenance['adapter_audit']
        p = row['current_vintage_provenance']
        date = candidate['observation_date']
        value = Decimal(str(candidate['value']))
        canonical = Decimal(str(row['values'][-1]))
        heat_value = Decimal(str(heat['latest_value']))
        tenth = Decimal('0.1')
        target = {
            'currency': 'AUD', 'dimension': 'labour',
            'macro_series_id': 'AU_UNEMP_RATE_history_value',
            'series_id': 'AU_UNEMP_RATE', 'frequency': 'M',
            'transformation': 'level',
        }
        return (
            all(candidate.get(k) == v for k, v in target.items())
            and receipt.get('target') == target
            and receipt.get('schema') == 'GMFQ_MACRO_ADAPTER_PIT_HANDOFF_V1'
            and receipt.get('status') == 'PASS'
            and receipt.get('mode') == 'live'
            and receipt.get('candidate_only') is True
            and receipt.get('live_data_written') is False
            and candidate.get('provenance') == provenance
            and candidate.get('candidate_only') is True
            and candidate.get('live_data_written') is False
            and provenance.get('authority') == 'Australian Bureau of Statistics'
            and provenance.get('source') == 'Australian Bureau of Statistics'
            and provenance.get('adapter') == 'validation/sources/aud_abs_core.py'
            and provenance.get('transport') == 'OFFICIAL_DIRECT'
            and provenance.get('adapter_mode') == 'live'
            and candidate.get('source') == 'Australian Bureau of Statistics'
            and audit.get('mode') == 'live'
            and audit.get('candidate_only') is True
            and audit.get('live_data_written') is False
            and audit.get('seasonal_adjustment') == 'seasonally adjusted'
            and audit.get('observation_date') == date
            and Decimal(str(audit.get('value'))) == value
            and row.get('id') == target['macro_series_id']
            and p.get('source_series_id') == 'A84423050A'
            and p.get('status') == 'ABS_CURRENT_REVISED_HISTORY_NOT_PIT'
            and candidate.get('unit') == row.get('unit') == '%'
            and 'series_value' not in candidate
            and date[:7] == str(row['dates'][-1])[:7] == str(heat.get('as_of', ''))[:7]
            and value.is_finite() and canonical.is_finite() and heat_value.is_finite()
            and value == heat_value
            and value == value.quantize(tenth)
            and canonical.quantize(tenth, rounding=ROUND_HALF_UP) == value
        )
    except (KeyError, IndexError, TypeError, ValueError, InvalidOperation):
        return False
