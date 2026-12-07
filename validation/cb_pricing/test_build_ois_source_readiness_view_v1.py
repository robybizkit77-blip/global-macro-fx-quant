#!/usr/bin/env python3
"""Source-readiness: audited provenance and no hidden official rate promotion."""
from __future__ import annotations
import json
from copy import deepcopy
from datetime import date
from pathlib import Path
from build_ois_source_readiness_view_v1 import ACCESS, VIEW, OFFICIAL, RATES, CHF_SPOT, build

def main():
    plan,view,official,rates,chf10=[json.loads(Path(p).read_text(encoding="utf8"))
        for p in (ACCESS, VIEW, OFFICIAL, RATES, CHF_SPOT)]
    today=date.today().isoformat()
    report=build(plan,view,official,rates,chf10,today=today)
    assert report['status']=='READ_ONLY_SOURCE_READINESS'
    pending={c for c,row in view['currencies'].items()
             if row['operational_status']!='GREEN_OFFICIAL'}
    assert set(report['currencies'])==pending
    assert report['blocked_currency_count']==sum(
        row['operational_status']=='WITHHELD'
        for c,row in view['currencies'].items() if c in pending)
    assert 'EUR' in report['currencies'] and 'NZD' in report['currencies']
    eur=report['currencies']['EUR']['research_context']
    assert eur['kind']=='DATED_ESTR_FUTURES_QUOTES_NOT_OIS'
    assert eur['quote_dates']=={
      h:q['quote_as_of'] for h,q in
      (view['currencies']['EUR'].get('secondary_quote_context') or {}).get('horizons',{}).items()}
    assert eur['rates_embedded'] is False and eur['policy_delta_allowed'] is False
    assert eur['cross_date_join_allowed'] is False and eur['eligible_as_ois'] is False
    nzd=report['currencies']['NZD']['research_context']
    assert nzd['kind']=='ASX_NZD_BANK_BILL_DIRECTION_NOT_OIS'
    assert nzd['rates_embedded'] is False and nzd['policy_delta_allowed'] is False
    assert nzd['eligible_as_ois'] is False and nzd['substitutes_for_ois_level'] is False
    assert nzd['proxy_as_of']==view['currencies']['NZD']['market_direction_proxy']['as_of']
    assert report['prices_omitted'] is True
    assert all(report[k] is True for k in (
        'no_core_score_effect','no_bias_effect','no_sizing_effect',
        'no_backtest_effect','no_automatic_promotions'))
    for k,row in report['currencies'].items():
        assert row['status']==view['currencies'][k]['operational_status']
        assert row['dates_joinable'] is False and row['price_or_curve_embedded'] is False
        assert row['source_url'].startswith('https://')
        assert not row['usable_for_policy_pricing'] and not row['backtest_eligible_as_official']
        assert row['source_reviewed_as_of']==plan['reviewed_as_of']
        assert row['activation_requirement'] and row['obstacle']
        assert set(row['indicative_quote_dates']).issubset({'3m','6m','12m'})
    swiss=report['currencies']['CHF']['government_rates']
    assert swiss['has_new_verified_2y'] is False and swiss['cross_date_spread_allowed'] is False
    assert swiss['last_paired_2y10y_as_of']==rates['CHF']['date']
    assert swiss['separate_10y_snb_as_of'] in (chf10['as_of'],None)
    if '2026-10-19'==today:
        assert swiss['separate_10y_snb_as_of']=='2026-10-19'
    # Adversarial: a missing EUR official quote must not be forged. If the
    # actual runtime uses informational estimated futures, the non-null
    # indicative rate is allowed, but official backtest promotion is not.
    changed=deepcopy(view)
    if changed['currencies']['EUR']['operational_status']=='WITHHELD':
        changed['currencies']['EUR']['horizons']['3m']['rate']=3.5
        expected='withheld OIS level leak'
    elif changed['currencies']['EUR']['operational_status']=='GREEN_ESTIMATED':
        changed['currencies']['EUR']['backtest_eligible_as_official']=True
        expected='estimated source must not be official backtest'
    else:
        raise AssertionError('Unexpected EUR official promotion in source-access audit')
    try:build(plan,changed,official,rates,chf10,today=today)
    except ValueError as e:assert expected in str(e),(expected,str(e))
    else:raise AssertionError('False EUR official OIS approval admitted')
    changed=deepcopy(plan)
    changed['governance']['no_automatic_promotions']=False
    try:build(changed,view,official,rates,chf10,today=today)
    except ValueError as e:assert 'may not change runtime' in str(e)
    else:raise AssertionError('Source promotion bypass admitted')
    future=deepcopy(rates)
    future['CHF']['date']='2099-01-01'
    try:build(plan,view,official,future,chf10,today=today)
    except ValueError as e:assert 'future-dated' in str(e)
    else:raise AssertionError('Future official CHF snapshot accepted')
    ignored=deepcopy(chf10)
    ignored['has_current_2y']=True
    sample=build(plan,view,official,rates,ignored,today=today)
    assert sample['currencies']['CHF']['government_rates']['separate_10y_snb_as_of'] is None
    # Simulate a future official approval that happens OUTSIDE this builder.
    # Historical access-plan candidate remains in the registry, but is no
    # longer reported as an unresolved operational obstacle.
    def activate(*codes):
        future_view=deepcopy(view)
        future_official=deepcopy(official)
        for c in codes:
            future_official['currencies'][c]=deepcopy(official['currencies']['GBP'])
            future_view['currencies'][c]=deepcopy(view['currencies']['GBP'])
        # Recompute the simulated source states, rather than presuming that
        # every newly certified currency was previously WITHHELD. Some can
        # already be GREEN_ESTIMATED, which must not count as an OIS promotion.
        states=[row['operational_status'] for row in future_view['currencies'].values()]
        v=future_view['summary']
        v.update(
            g8_total=8,
            green_official=states.count('GREEN_OFFICIAL'),
            green_estimated=states.count('GREEN_ESTIMATED'),
            operational_green=sum(x.startswith('GREEN_') for x in states),
            operational_withheld=states.count('WITHHELD'),
        )
        result=build(plan,future_view,future_official,rates,chf10,today=today)
        assert not (set(codes)&set(result['currencies'])),codes
        assert set(result['currencies'])==set(report['currencies'])-set(codes)
        assert result['blocked_currency_count']==sum(
            future_view['currencies'][c]['operational_status']=='WITHHELD'
            for c in result['currencies'])
        assert result['no_automatic_promotions'] and result['prices_omitted']
        return result,future_view
    us_approved,us_view=activate('USD')
    assert len(us_approved['currencies'])==len(report['currencies'])-1
    assert 'CHF' in us_approved['currencies']
    ch_approved,_=activate('CHF')
    assert 'government_rates' not in ch_approved['currencies'].get('CHF',{})
    two_approved,_=activate('USD','CHF')
    assert set(two_approved['currencies'])==set(report['currencies'])-{'USD','CHF'}
    # Never accept a forged official flag in the derived operational view
    # without the separately active, certified canonical OIS runtime.
    forged=deepcopy(view)
    forged['currencies']['USD']=deepcopy(us_view['currencies']['USD'])
    # Preserve a coherent derived summary so the negative test reaches the
    # actual official-runtime gate, not an unrelated summary mismatch.
    forged_states=[r['operational_status'] for r in forged['currencies'].values()]
    forged['summary'].update(
        green_official=forged_states.count('GREEN_OFFICIAL'),
        green_estimated=forged_states.count('GREEN_ESTIMATED'),
        operational_green=sum(x.startswith('GREEN_') for x in forged_states),
        operational_withheld=forged_states.count('WITHHELD'),
    )
    try:build(plan,forged,official,rates,chf10,today=today)
    except ValueError as e:assert 'promotion bypassed official runtime' in str(e)
    else:raise AssertionError('Forged USD official source accepted')
    print('OIS_SOURCE_READINESS_DYNAMIC_PENDING_FIFTH_SOURCE_PASS')
    print('OIS_SOURCE_READINESS_FAIL_CLOSED_TEST_GREEN')

if __name__=="__main__":
    main()
