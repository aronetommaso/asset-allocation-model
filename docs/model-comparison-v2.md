# Model comparison v2: walk-forward backtest

*Educational modelling research. Not personalised financial advice and not a
recommendation to buy or sell any security. Data and assumptions as in the
[v1 report](ticker-universe-and-backtest-v1.md); results computed 9 December
2026.*

## Summary

Nine models are compared on identical footing: the same 8-block universe
(SWDA, EIMI, AGGH, AAA13, IBCI, SGLD, CMOD, XEON, with the declared v1 proxy
series), the same weekly total-return index data, the same out-of-sample period
(29 March 2019 - 9 December 2026), the same normalised flows (initial capital of twenty monthly-contribution units plus one unit per month), the same trading rule (one quarterly purchase of the most
underweight block, exceptional sales only) and the same hypothesised order
cost, `variable 0.24% of trade value plus fixed components equal to 4.33% of one monthly contribution at the minimum`.

Headline findings:

- **No dynamic model beat the static moderate allocation on return or final
  value index in this period.** The static 50%-equity portfolio returned 6.96%
  per year with 8.43% volatility and a -16.9% maximum drawdown. Every
  risk-reducing model gave up return; the question is whether the risk
  reduction was bought at a good price.
- **HRP had the best risk-adjusted profile** (Sharpe 0.78, Sortino 1.07,
  volatility 6.15%, maximum drawdown -13.6%, return 6.07%), with very stable
  target weights. But it sits permanently at the 30% equity floor and the
  30% money-market cap after constraint projection, so part of its behaviour
  is imposed by the bounds, not discovered by the algorithm.
- **Risk parity was similar but weaker** (5.74%, Sharpe 0.68, drawdown
  -12.2%), also pinned at the equity floor. An equal-risk-budget sensitivity
  did better (6.46%, Sharpe 0.75), which shows the result depends materially
  on the chosen budgets.
- **Target volatility (7.5%) failed at its main job:** realised volatility
  was 7.93% and the maximum drawdown (-17.5%) was worse than static, because
  quarterly rebalancing reacts too slowly when volatility spikes between
  rebalance dates.
- **Black-Litterman without views exactly replicates the static portfolio**,
  as it should: it is a control, confirming the implementation.
- **Black-Litterman with momentum views underperformed** (6.14%, Sharpe
  0.72) and produced unstable, corner-seeking weights (mean absolute weight
  change 0.24 per quarter, 43 orders, costs equal to 1.65% of contributed capital). The views pulled
  average equity down to 35% and the mean-variance step amplified small
  posterior-return differences into bound-hitting weights.
- **The ML regime overlay was close to plain BL views** (5.97%, Sharpe 0.69,
  fewer orders) but remained behind static and HRP, and a 2-regime
  sensitivity did better still (6.17%, Sharpe 0.73). With only a handful of
  stress quarters, that gap is fragility evidence, not a reliable edge.
- **An anchored BL sensitivity** (quadratic penalty on deviation from the
  strategic weights) recovered most of the static return (6.78%, Sharpe
  0.69, drawdown -16.5%) with far more stable weights and normal costs.
  This is the most promising direction for a dashboard: strategic anchor
  first, bounded tactical tilts second.

## Common setup

- Estimation at each quarterly rebalance date uses weekly returns up to and
  including that date's close; trades are assumed to execute at that close
  (the v1 convention). No future data enter any weight. Signals are trailing
  only. This idealisation flatters fast-reacting models slightly; an
  execution-lag check is listed under limitations.
- Covariance models use a 5-year (260-week) rolling window, EWMA with
  52-week half-life and 20% shrinkage toward the diagonal, exactly as in v1,
  unless stated otherwise.
- All models respect the same constraints: long-only, per-block bounds from
  v1, equity 30-60%, defensive block (AGGH+AAA13+XEON) at least 25%,
  gold plus commodities at most 20%.
- Parameters were fixed a priori. Sensitivity variants are reported in full
  and were **not** used to select the headline models; picking the best
  sensitivity ex post would invalidate the out-of-sample claim.
- Contribution schedule is identical for every strategy and reported only in normalised units; final values are indices with contributed capital = 100.

## Models

### 1. Static moderate (benchmark)

Fixed weights: SWDA 42%, EIMI 8%, AGGH 30%, AAA13 5%, IBCI 5%, SGLD 5%,
CMOD 0%, XEON 5% (50% equity). New money is directed to the most
underweight block each quarter, so realised weights drift around the target.

### 2. Constrained minimum variance (3y and 5y)

As in v1: minimise `w' Sigma w + turnover penalty`, no expected returns.
Included to anchor the comparison; the v1 conclusion stands (defensive
corner solution, equity at the 30% floor).

### 3. Risk parity / risk budgeting

Weights minimise the squared deviation between each block's share of
portfolio variance, `w_i (Sigma w)_i / (w' Sigma w)`, and a risk budget
chosen a priori to reflect a moderate profile: SWDA 30%, EIMI 7%, AGGH 20%,
AAA13 5%, IBCI 8%, SGLD 12%, CMOD 8%, XEON 10% of total variance. The same
bounds and group constraints apply, so exact budget matching is generally
infeasible; the optimiser gets as close as the constraints allow.

### 4. Hierarchical Risk Parity (HRP)

Lopez de Prado HRP: correlation-distance clustering (single linkage),
quasi-diagonalisation, recursive bisection with inverse-variance weights
inside clusters. Raw HRP ignores the mandate constraints, so the raw
weights are then projected onto the bounds and group constraints by
Euclidean projection (minimise `||w - w_HRP||^2` subject to constraints).
The projection is not cosmetic: raw HRP wants more money market and less
equity than allowed, so projected HRP sits at the equity floor and the XEON
cap for most of the sample. Any dashboard use must show raw and projected
weights separately.

### 5. Target volatility

The risky sleeve is the static portfolio excluding XEON, renormalised
(52.6% equity). Each quarter its forecast volatility is computed from the
5y covariance; the sleeve is scaled by `min(1, 7.5% / forecast)` and the
remainder goes to XEON. No leverage. The XEON cap of 30% imposes a minimum
scale of 0.70, so the target cannot always be met in high-volatility
regimes. Equity therefore ranges roughly between 37% and 53%.

### 6. Black-Litterman without views (control)

The strategic static weights are treated as the equilibrium reference
portfolio (there is no natural market-cap weight for asset classes such as
gold, commodities or overnight cash, so the policy portfolio is the honest
anchor). Implied equilibrium excess returns are `Pi = delta * Sigma * w_m`
with risk aversion `delta = 5`. With no views the posterior equals the
prior and the utility optimiser returns the strategic weights: the backtest
replicates the static strategy exactly, which validates the plumbing.

### 7. Black-Litterman with quantitative views

Five relative momentum views, each comparing trailing 26-week log returns
of two baskets:

| View | Long basket | Short basket |
|---|---|---|
| Equity vs defensive | SWDA 84% + EIMI 16% | AGGH 55% + AAA13 20% + XEON 25% |
| Emerging vs developed | EIMI | SWDA |
| Real assets vs bonds/cash | SGLD 60% + CMOD 40% | AGGH 70% + XEON 30% |
| Duration vs short/cash | AGGH 60% + IBCI 40% | AAA13 60% + XEON 40% |
| Inflation-linked vs nominal | IBCI | AGGH |

For view `k` with picking row `p_k`, the expected relative return is
`Q_k = clip(0.25 * annualised trailing relative return, -3%, +3%)` per year,
converted to weekly units. The shrinkage factor 0.25 and the 3% cap are
deliberately conservative: these are tilts, not forecasts. View uncertainty
is `Omega = diag(P (tau Sigma) P')` with `tau = 0.05`. The posterior mean
combines prior and views in the standard way, and final weights maximise
`mu'w - (delta/2) w' Sigma w - turnover penalty` under the common
constraints. No macro or yield data are used, because no additional data
source with clear terms is in place yet; duration and inflation views are
therefore momentum proxies, not yield-based signals.

### 8. ML regime overlay on Black-Litterman

An interpretable regime model, implemented with numpy only (scikit-learn is
not available in the environment): a diagonal-covariance Gaussian mixture
with 3 components, fitted by EM at each rebalance date on weekly trailing
features computed up to that date only:

- 13-week equity volatility (annualised),
- 26-week developed-equity log trend,
- 26-week stock-bond return correlation (SWDA vs AGGH),
- 26-week global-aggregate bond log return.

Features are standardised on the training window; initialisation is
deterministic (quantiles of equity volatility), so the fit is reproducible.
The stress regime is the component with the highest equity-volatility mean.
Its posterior probability `p` at the rebalance date (a) blends the 5y
covariance with the covariance of past stress weeks inside the window,
`Sigma = (1-p) Sigma_5y + p Sigma_stress`, and (b) inflates view
uncertainty, `Omega *= (1 + 2p)`, so momentum views are trusted less in
stress. Everything else is identical to model 7. No deep learning or
reinforcement learning is used: with weekly data and few independent stress
episodes, end-to-end learned allocations would be an overfitting machine.

## Results

Out-of-sample, 29 March 2019 - 9 December 2026. Sharpe and Sortino are
versus XEON. Weight change is mean quarterly L1 distance between successive
target weight vectors.

| Strategy | Return p.a. | Vol | Sharpe | Sortino | Max DD | Final value index | Costs (% contributed) | Orders | Equity (avg) | Weight change |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Static moderate | 6.96% | 8.43% | 0.69 | 0.96 | -16.9% | 137.5 | 1.46% | 38 | 50% | 0.00 |
| Min variance 3y | 4.18% | 4.85% | 0.61 | 0.85 | -9.6% | 122.6 | 1.42% | 37 | 30% | 0.01 |
| Min variance 5y | 3.93% | 4.80% | 0.57 | 0.79 | -9.6% | 120.9 | 1.38% | 36 | 30% | 0.00 |
| Risk parity | 5.74% | 6.71% | 0.68 | 0.95 | -12.2% | 129.8 | 1.50% | 39 | 30% | 0.03 |
| HRP (projected) | 6.07% | 6.15% | 0.78 | 1.07 | -13.6% | 132.5 | 1.50% | 39 | 30% | 0.00 |
| Target vol 7.5% | 6.05% | 7.93% | 0.62 | 0.85 | -17.5% | 132.6 | 1.47% | 38 | 47% | 0.06 |
| BL no views | 6.96% | 8.43% | 0.69 | 0.96 | -16.9% | 137.5 | 1.46% | 38 | 50% | 0.00 |
| BL views | 6.14% | 6.90% | 0.72 | 0.96 | -15.1% | 132.4 | 1.65% | 43 | 35% | 0.24 |
| ML regime BL | 5.97% | 6.92% | 0.69 | 0.92 | -15.1% | 131.5 | 1.79% | 45 | 35% | 0.25 |

Average target allocations (selected blocks):

| Strategy | SWDA | EIMI | AGGH | AAA13 | IBCI | SGLD | CMOD | XEON |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Static / BL no views | 42% | 8% | 30% | 5% | 5% | 5% | 0% | 5% |
| Risk parity | 20% | 10% | 38% | 0% | 12% | 13% | 7% | 0% |
| HRP | 20% | 10% | 8% | 9% | 8% | 8% | 8% | 30% |
| Target vol 7.5% | 40% | 8% | 28% | 5% | 5% | 5% | 0% | 10% |
| BL views | 27% | 8% | 11% | 18% | 8% | 9% | 3% | 16% |
| ML regime BL | 28% | 7% | 12% | 17% | 8% | 9% | 3% | 16% |

Stress windows (time-weighted return):

| Strategy | COVID crash Feb-Mar 2020 | Calendar 2022 | Rate shock Jan-Oct 2022 |
|---|---:|---:|---:|
| Static / BL no views | -16.9% | -11.3% | -9.9% |
| Min variance 5y | -9.6% | -7.0% | -6.5% |
| Risk parity | -11.9% | -9.2% | -9.4% |
| HRP | -13.6% | -3.8% | -4.2% |
| Target vol 7.5% | -17.5% | -9.7% | -8.6% |
| BL views | -14.9% | -7.2% | -6.7% |
| ML regime BL | -14.9% | -6.6% | -6.2% |

Full per-year returns, allocation minima/maxima and turnover are in
`results/model_comparison_results.json`; headline metrics in
`results/model_comparison_metrics.csv`; quarterly target weights in
`results/model_comparison_targets_*.csv`.

## Sensitivity and fragility

Variants run with identical machinery; none was used to choose the headline
parameters.

| Variant | Return p.a. | Vol | Sharpe | Max DD | Orders | Costs (% contributed) |
|---|---:|---:|---:|---:|---:|---:|
| BL views, Omega x0.5 (stronger views) | 5.99% | 6.85% | 0.70 | -15.0% | 49 | 2.05% |
| BL views, Omega x2 (weaker views) | 5.98% | 7.00% | 0.69 | -15.3% | 41 | 1.58% |
| BL views, momentum 13w | 6.17% | 6.84% | 0.73 | -17.1% | 53 | 2.22% |
| BL views, momentum 52w | 6.13% | 6.68% | 0.74 | -14.0% | 43 | 1.67% |
| BL views, covariance 3y | 5.82% | 7.02% | 0.66 | -15.4% | 46 | 1.97% |
| BL views + anchor penalty | 6.78% | 8.18% | 0.69 | -16.5% | 39 | 1.50% |
| Target vol 6% | 5.78% | 7.12% | 0.65 | -16.6% | 38 | 1.46% |
| Target vol 9% | 6.67% | 8.34% | 0.66 | -17.5% | 37 | 1.42% |
| Risk parity, equal budgets | 6.46% | 6.96% | 0.75 | -12.9% | 39 | 1.50% |
| ML regime BL, 2 regimes | 6.17% | 6.82% | 0.73 | -15.5% | 42 | 1.61% |
| ML regime BL, no covariance blend | 6.08% | 6.90% | 0.71 | -15.1% | 44 | 1.74% |

Reading: rankings move a lot with defensible parameter changes. Momentum
lookback alone swings BL Sharpe between 0.68 and 0.74 and drawdown between
-11.5% and -17.1%; the number of GMM regimes swings ML-BL return by half a
point per year. That is the signature of a sample with too few independent
episodes to certify these models. The robust patterns are structural, not
parametric: risk-based models (min variance, risk parity, HRP) all end up
at the equity floor; unconstrained BL views are unstable; anchoring to the
strategic portfolio stabilises weights, orders and costs.

## Critical assessment

- **The equity floor is doing heavy lifting.** Every purely risk-based
  model wants less than 30% equity given these bounds. Their lower
  volatility is therefore partly a mandate artefact. If the true risk
  tolerance allows 50% equity, these models mostly answer a different
  question than the one asked.
- **HRP's edge is real but narrow.** It diversified across diversifiers
  (gold, commodities, inflation-linked each near 8%) and lost only -3.8% in
  2022, the best of the set. But it also holds 30% in overnight cash for
  years, which will drag badly if cash yields fall back toward zero, and
  its weights barely move, so it is close to a second static portfolio
  discovered ex post.
- **Momentum views as specified are not good enough.** They reduced equity
  exposure on average during a bull market, churned weights, triggered
  exceptional sales and extra costs, and still drew down -15%. Better views
  would need valuation/yield anchors and slower, bounded tilts, not more
  momentum.
- **The ML overlay is directionally sensible, evidentially weak.** Stress
  probability was near 1 at the March and June 2020 and September 2022
  rebalance dates and near 0 elsewhere, so the overlay only acted a few
  times. It improved on BL views mainly by distrusting them in stress.
  That is a reasonable design prior, not a validated forecasting edge.
- **Costs are dominated by order count, not size.** Models that keep
  weights stable cost about 1.5% of contributed capital over 7.7 years; BL variants cost about 1.7-1.8% because weight churn triggers exceptional sales. With this
  broker cost schedule, weight stability is a first-order design goal.

## Recommendation for the dashboard architecture

Build the dashboard around a **strategic anchor with bounded, explainable
tilts**, not around any single optimiser:

1. **Core:** the static moderate allocation, equivalently BL without views.
   It is the default target and the fallback whenever signals are weak.
2. **Tactical layer:** Black-Litterman views with an explicit deviation
   budget from the anchor (anchor penalty or tracking-error cap), slow
   signals (26-52 week), capped view magnitudes, and a hard limit on
   quarterly weight change. The anchored sensitivity is the template.
3. **Risk overlay:** the ML regime probability as a displayed risk gauge
   that scales view confidence and can cap equity exposure in stress,
   rather than as a return forecaster. Show the regime features so the
   signal is auditable.
4. **Challenger panel:** HRP and risk-parity weights shown alongside, with
   raw vs projected HRP distinguished, as a diversification diagnostic.
   Do not trade on them directly while they sit at mandate bounds.
5. **Discard:** pure minimum variance as the production model, target
   volatility as a standalone rule at quarterly frequency, and unconstrained
   BL/momentum optimisation.

Before any real-money use: verify broker conditions, add execution lag,
whole-unit rounding, spreads and taxes to the simulation, extend history
with longer proxy series, and paper-trade the anchored variant for several
quarters.

## Limitations

- Single out-of-sample regime (2019-2026): equity bull market, one bond
  shock, one pandemic crash. Rankings can reverse in a weak equity decade.
- Execution at the estimation close is idealised; a one-week execution lag
  would hurt fast models (target vol, BL views) most.
- Proxy series for EIMI, AGGH and CMOD differ from the current instruments
  (see v1 report); correlations are approximate.
- Costs exclude bid-ask spreads, slippage, capital-gains tax, stamp duty,
  custody fees and whole-unit rounding. Fractional units are assumed.
- Universe, bounds, budgets, view definitions and the static anchor were
  chosen with knowledge of recent history. Walk-forward weights remove
  lookahead, not researcher design bias or survivorship bias.
- The GMM regime model is refit each quarter on overlapping feature history;
  regime labels are identified only by volatility ordering and can switch
  meaning across fits. Posterior probabilities saturate near 0 and 1.
- Data source terms are unclear (see v1); a production dashboard needs a
  sustainable weekly data source.

## Reproducibility

```bash
pip install -r requirements.txt
python3 src/model_comparison.py
```

The script reads the committed weekly proxy prices in
`results/weekly_prices_proxy.csv`, needs no network access, and writes
`results/model_comparison_metrics.csv`,
`results/model_comparison_sensitivity.csv`,
`results/model_comparison_results.json` and
`results/model_comparison_targets_*.csv`. It reuses the simulation, cost
model and covariance estimator from `src/backtest.py` unchanged.
