'use strict';
/* RBA official growth, source-dated, research-only. */
(function(root){
 const data={
 "schema": "GMFQ_NEXT_AUD_RBA_BUSINESS_CREDIT_GROWTH_V1",
 "status": "VERIFIED_RBA_FIN_AGG_BUSINESS_GROWTH_RESEARCH_ONLY",
 "country": "AUD",
 "publisher": "Reserve Bank of Australia",
 "source_archive": "https://www.rba.gov.au/statistics/frequency/fin-agg/2026/",
 "source_url": "https://www.rba.gov.au/statistics/frequency/fin-agg/2026/fin-agg-1026.html",
 "label": "Business credit growth (non-financial businesses), break-adjusted",
 "category": "business_credit_growth_adjusted",
 "frequency": "M",
 "unit": "percent",
 "source_table": "RBA Financial Aggregates — Business",
 "breaks_adjusted": true,
 "seasonally_adjusted": true,
 "is_credit_stock": false,
 "observation_is_not_publication_date": true,
 "first_release_pit_verified": false,
 "eligible_for_fx_core": false,
 "eligible_for_backtest": false,
 "last_checked_rome": "2026-12-07",
 "observation_period": "2026-10",
 "release_date": "2026-11-30",
 "monthly_growth_pct": 0.6,
 "prior_month_growth_pct": 0.8,
 "annual_growth_pct": 10.9,
 "prior_year_growth_pct": 9.3,
 "inference": "Official adjusted monthly and year-ended business credit growth (D1 economic meaning); never infer this from D2 stocks, and no causal FX claim.",
 "lending_rate_proxy": {
  "series_id": "RBA_F7_BUSINESS_LENDING_RATES_SUMMARY",
  "source_url": "https://www.rba.gov.au/statistics/interest-rates/",
  "frequency": "M",
  "unit": "percent_per_annum",
  "proxy_kind": "loan_price_not_lending_standards",
  "latest_observation": "2026-10",
  "history": {
   "2026-09": {
    "small": {
     "outstanding": 7.48,
     "new": 7.38
    },
    "medium": {
     "outstanding": 6.3,
     "new": 6.27
    },
    "large": {
     "outstanding": 5.85,
     "new": 5.71
    }
   },
   "2026-10": {
    "small": {
     "outstanding": 7.63,
     "new": 7.47
    },
    "medium": {
     "outstanding": 6.43,
     "new": 6.5
    },
    "large": {
     "outstanding": 5.98,
     "new": 5.85
    }
   }
  },
  "first_release_pit_verified": false,
  "eligible_for_fx_core": false,
  "eligible_for_backtest": false
 }
};
 root.FXQuantAUDBusinessCreditGrowthResearch=Object.freeze(data);
 if(typeof module!=='undefined'&&module.exports)module.exports=data;
})(typeof window!=='undefined'?window:globalThis);
