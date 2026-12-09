# Ticker Universe and Walk-Forward Backtest v1

*Educational and modelling research for a rolling-window asset allocation
project. This is not personalised financial advice and not a recommendation
to buy any security. Data and checks as of 9 December 2026.*

## Summary

- A candidate universe of **9 blocks** tradable on Borsa Italiana was defined:
  developed-market, emerging-market and small-cap equity; currency-hedged global
  aggregate bonds, high-quality government bonds 1-3 years,
  inflation-linked bonds; physical gold; diversified commodities;
  overnight money market.
- The walk-forward backtest uses **8 blocks** (small cap excluded: the
  Milan-listed instrument was only launched in 2025), with declared proxy
  series where the current instrument is too young. Common data period:
  **7 March 2014 - 9 December 2026**; out-of-sample period compared across all
  strategies: **29 March 2019 - 9 December 2026** (about 7.7 years), with
  a normalised contribution scenario (initial capital equal to twenty monthly contributions, then regular monthly contributions; percentages and indices only).
- Central finding: **pure minimum variance**, even when constrained,
  collapses into a defensive corner solution: equity always at its 30% floor,
  money market and short government bonds at their caps, gold / commodities /
  inflation-linked almost always at zero. It reduces volatility and drawdown
  versus the static moderate allocation, but gives up a lot of expected
  return.
- **3-year vs 5-year window: small difference.** The 3-year window returned
  slightly more over the period examined (4.18% per year time-weighted versus
  3.93%), with almost identical volatility (4.85% versus 4.80%) and maximum
  drawdown (-9.6% for both). The 5-year window produces more stable target
  weights (average quarterly change roughly half). There is not enough
  evidence to declare either window superior.
- The **static moderate allocation** (50% equity) returned 6.96% per year
  with 8.43% volatility, a Sharpe ratio of 0.69 and a maximum drawdown of
  -16.9%: better return and Sharpe than the model, but temporary losses
  almost twice as deep. The comparison is therefore mainly a risk choice,
  not a victory for the model.
- Technical recommendation: **do not take pure minimum variance into a
  dashboard as it stands.** First redesign the objective with a strategic
  anchor (for example a higher and narrower equity band, a volatility
  target, risk budgets, or minimum weights for the diversifiers), then
  compare the variants out-of-sample.

## 1. Candidate universe

Web checks on 2026-12-09 across Borsa Italiana, justETF and issuer
pages/factsheets. Indicative AUM, mostly justETF as of December 2026.
Point-in-time spreads were not estimated from AUM: where no specific
statistic is available they are marked **NOT VERIFIED**.

| Block | Name | ISIN | Borsa Italiana ticker | Index / exposure | TER | Indicative AUM | Replication | Income | Currency hedge | Notes |
|---|---|---|---|---|---:|---:|---|---|---|---|
| Developed-market equity | iShares Core MSCI World UCITS ETF USD (Acc) | IE00B4L5Y983 | SWDA | MSCI World large/mid cap | 0.20% | 128,549m | Physical, optimised | Accumulating | No | Spread NOT VERIFIED |
| Emerging-market equity | iShares Core MSCI Emerging Markets IMI UCITS ETF (Acc) | IE00BKM4GZ66 | EIMI | MSCI EM IMI large/mid/small | 0.18% | 36,681m | Physical | Accumulating | No | Relative spread on Borsa Italiana about 0.06-0.08% in 2026 observations |
| Developed small-cap equity | Xtrackers MSCI World Small Cap UCITS ETF 1C | IE000F354Q61 | XSWC | MSCI World Small Cap | 0.25% | about 154-157m | Physical, sampling | Accumulating | No | Launched August 2025; excluded from the backtest; spread NOT VERIFIED |
| Global aggregate bonds | iShares Core Global Aggregate Bond UCITS ETF currency-hedged (Acc) | IE00BDBRDM35 | AGGH | Bloomberg Global Aggregate Bond currency-hedged | 0.10% | 2,797m | Physical, sampling | Accumulating | Yes | Duration about 6 years; spread NOT VERIFIED |
| High-quality government bonds 1-3 years | Amundi Highest Rated Macro-Weighted Government Bond 1-3Y UCITS ETF Acc | LU1829219556 | AAA13 | MTS Highest Rated Macro-Weighted 1-3 years | 0.16%* | 279m | Physical | Accumulating | Not needed | Avoids concentration in Italy/France/Spain; modest AUM; spread NOT VERIFIED |
| Euro inflation-linked bonds | iShares Inflation Linked Government Bond UCITS ETF | IE00B0M62X26 | IBCI | Bloomberg Government Inflation-Linked | 0.09% | 1,823m | Physical, sampling | Accumulating | Not needed | Duration about 7 years: not a low-volatility block; spread NOT VERIFIED |
| Physical gold | Invesco Physical Gold ETC | IE00B579F325 | SGLD | LBMA spot gold, ETC secured by bullion | 0.12% | 24,657m | Physical via ETC | Accumulating | No | ETC, not a UCITS fund; spread NOT VERIFIED |
| Diversified commodities | Invesco Bloomberg Commodity UCITS ETF Acc | IE00BD6FTQ80 | CMOD | Bloomberg Commodity futures | 0.19% | 3,393m | Synthetic, swap-based | Accumulating | No | Also includes gold; counterparty and roll risk; spread NOT VERIFIED |
| Overnight money market | Xtrackers II Overnight Rate Swap UCITS ETF 1C | LU0290358497 | XEON | overnight rate +8.5 bp | 0.10% | 24,086m | Synthetic, swap-based | Accumulating | Not needed | Not a bank deposit; spread NOT VERIFIED |

\* For AAA13 the sources consulted report a TER of 0.16-0.17%: to be
confirmed against the current KID/factsheet before any operational use.

Main sources: Borsa Italiana instrument pages for SWDA, EIMI and SGLD;
justETF profiles for the ISINs in the table; Amundi factsheet for AAA13.
Examples of verified URLs:
<https://www.borsaitaliana.it/borsa/etf/scheda/IE00B4L5Y983-ETFP.html?lang=it>,
<https://www.justetf.com/en-it/etf-profile.html?isin=IE00B4L5Y983>,
<https://www.justetf.com/it/etf-profile.html?isin=IE00BDBRDM35>,
<https://www.justetf.com/it/etf-profile.html?isin=LU1829219556>.

### Overlaps and redundancies

- **SWDA + EIMI** are complementary and together approximate global equity.
- **XSWC** is a small-cap tilt, not an independent asset class; young and
  small, it is currently a satellite candidate, not a model block.
- **AGGH + AAA13 + XEON**: AGGH already contains government bonds;
  AAA13 mainly serves to control duration and quality, XEON is overnight
  liquidity. Holding all three is defensible only with explicit roles.
- **IBCI** diversifies real returns but has long duration and concentration
  in a few regional issuers.
- **CMOD + SGLD**: CMOD includes precious metals, so holding both creates
  double exposure to gold.
- Listing in Milan does **not** remove the currency risk of SWDA,
  EIMI, XSWC, SGLD and CMOD. For AGGH, the economic cost of the currency hedge is
  embedded in performance, not in the TER.

## 2. Data and proxies

- Source: the justETF `performance-chart` endpoint, base-currency total-return values
  with dividends reinvested, rebased to index 100 in committed files (`includeDividends=true`), downloaded on
  2026-12-09. Daily calendar-filled series resampled to **weekly** (last
  observation of each week).
- The TER is already embedded in prices/NAV: it is not subtracted a second
  time.
- Common period for the 8 backtest blocks: **2014-03-07 - 2026-12-09**, 667
  weeks. The binding constraint is the global aggregate bond proxy, which
  starts in March 2014.
- Declared proxies in the long backtest:
  - EIMI -> iShares MSCI EM UCITS ETF (Acc), ISIN IE00B4L5YC18 (MSCI EM,
    without IMI small caps), from 2009.
  - AGGH -> Xtrackers II ESG Global Aggregate Bond 5C currency-hedged, ISIN
    LU0942970798, from 2014 (ESG/SRI index, not identical to the Bloomberg
    Global Aggregate).
  - CMOD -> UBS CMCI Composite hedged acc, ISIN IE00B58HMN42, from 2011
    (**currency-hedged**, whereas CMOD is unhedged: a material difference).
  - SWDA, AAA13, IBCI, SGLD and XEON use the current instruments' own series.
- The current investable universe is kept separate: its series are used only
  to compute the latest illustrative target weights.
- Source limitation: the justETF endpoint is not a documented public API with
  stability/licensing guarantees. It is acceptable for research and
  prototyping; a production dashboard needs a source with clear terms of use.

## 3. Methodology

### Model

At each quarter-end, using only weekly returns prior to the rebalance date:

- rolling window of **3 years (156 weeks)** or **5 years (260 weeks)**;
- EWMA covariance with a 52-week half-life and 20% shrinkage toward the
  diagonal;
- objective: minimise `w'Σw + turnover penalty × Σ|w − w_previous|`;
- constraints: long-only; **equity 30-60%**; defensive block
  (AGGH+AAA13+XEON) at least 25%; gold+commodities at most 20%;
- per-block limits: SWDA 20-45%, EIMI 0-15%, AGGH 0-40%, AAA13 0-30%,
  IBCI 0-20%, SGLD 0-15%, CMOD 0-10%, XEON 0-30%.

No expected return enters the objective: that is exactly what produces the
corner solution discussed below.

### Static benchmark

Fixed moderate allocation: **SWDA 42%, EIMI 8%, AGGH 30%, AAA13 5%, IBCI 5%,
SGLD 5%, CMOD 0%, XEON 5%** (50% equity).

### Simulated trading and costs

- Normalised initial capital (twenty monthly-contribution units) invested at the initial target weights; regular monthly contributions accumulated as cash.
- Each quarter **a single purchase**: all accumulated cash goes to the most
  underweight block versus target. Sales are exceptional only: if a block
  exceeds its target by more than 12 percentage points, it is trimmed back
  to +5 points.
- Hypothesised Intesa Sanpaolo order cost on Borsa Italiana:
  a 0.24% variable component plus fixed components equal to 4.33% of one monthly contribution at the minimum (about 1.44% of a quarterly order funded by three contributions). **An assumption to verify against the actual account terms**,
  not a confirmed official figure.
- Weekly time-weighted returns, net of simulated order costs; Sharpe ratio
  computed on excess returns over XEON.
- Not included: bid-ask spreads, slippage, capital-gains tax, stamp duty,
  any custody account fee, rounding to whole units (the simulation uses
  fractional units; with whole units the residuals will need handling,
  especially for instruments with a high unit price such as SGLD or IBCI).

Reproducible code and outputs are in this repository (`src/backtest.py`,
weekly price CSVs, target weights, simulations, `metrics.csv`,
`results.json` under `results/`).

## 4. Out-of-sample results

Period: 29 March 2019 - 9 December 2026. Contribution schedule is normalised; final values are indices with total contributed capital = 100.

| Strategy | Annual return (TWR) | Annual volatility | Sharpe vs XEON | Max drawdown | Final value index | Order costs (% contributed) | No. of orders | One-way turnover/year |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Model, 3-year window | 4.18% | 4.85% | 0.61 | -9.6% (Feb-Mar 2020) | 122.5 | 1.50% | 39 | 9.8% |
| Model, 5-year window | 3.93% | 4.80% | 0.57 | -9.6% (Feb-Mar 2020) | 120.7 | 1.50% | 39 | 9.9% |
| Static moderate, 50% equity | 6.96% | 8.43% | 0.69 | -16.9% (Feb-Mar 2020) | 137.5 | 1.46% | 38 | 9.1% |

Costs are almost identical across strategies because the one-order-per-
quarter design dominates: 39 orders at the minimum cost. As a share of contributions they are about 1.5% cumulatively over the period; with monthly
multi-instrument purchases they would have been much higher.

### Average target allocations (min-max)

| Block | Model, 3-year | Model, 5-year | Static |
|---|---:|---:|---:|
| SWDA | 20.0% (20.0-20.2) | 20.0% (20.0-20.0) | 42% |
| EIMI | 10.0% (9.8-10.0) | 10.0% (10.0-10.0) | 8% |
| AGGH | 9.1% (7.0-12.1) | 9.5% (8.5-11.4) | 30% |
| AAA13 | 29.9% (29.2-30.0) | 29.8% (28.8-30.0) | 5% |
| IBCI | 0.3% (0-1.5) | 0.2% (0-0.9) | 5% |
| SGLD | 0.8% (0-3.0) | 0.5% (0-1.5) | 5% |
| CMOD | 0.0% (0-0.9) | 0.0% (0-0) | 0% |
| XEON | 29.8% (28.6-30.0) | 30.0% (29.8-30.0) | 5% |

Reading: the model almost never uses the diversifiers that motivated the
broad universe. Gold, commodities and inflation-linked bonds have high
standalone volatility and correlations that are not negative enough to
compensate in a variance-only objective; the optimiser prefers the money
market and short government bonds at their caps.

### Stress tests (time-weighted return over the period)

| Period | Model, 3-year | Model, 5-year | Static |
|---|---:|---:|---:|
| COVID crash, 19 Feb - 23 Mar 2020 | -9.6% | -9.6% | -17.0% |
| Calendar year 2020 | +3.5% | +3.5% | +5.0% |
| Calendar year 2022 | -7.1% | -7.0% | -11.3% |
| Rate shock, Jan-Oct 2022 | -6.5% | -6.5% | -9.9% |
| Calendar year 2025 | +6.1% | +4.3% | +7.8% |

### Sensitivity to initial capital

| Initial-capital ratio | Model 3y: final index | Model 5y: final index | Static: final index |
|---:|---:|---:|---:|
| Low (one third of central) | 119.8 | 118.6 | 133.2 |
| Central | 122.5 | 120.7 | 137.5 |
| High (five thirds of central) | 123.6 | 123.9 | 139.7 |

Total cost shares are almost unchanged (about 1.5% of contributed capital): with fixed minima, a larger
initial capital dilutes the percentage impact of commissions but does not
change the strategy ranking over this period.

### Latest target weights (current universe, illustrative)

As of 9 December 2026, using the current instruments' series and no penalty
relative to a previous portfolio:

| Block | 3-year window | 5-year window |
|---|---:|---:|
| SWDA | 20.9% | 20.1% |
| EIMI | 9.2% | 9.9% |
| AGGH | 10.0% | 10.0% |
| AAA13 | 30.0% | 30.0% |
| IBCI | 0% | 0% |
| SGLD | 0% | 0% |
| CMOD | 0% | 0% |
| XEON | 30.0% | 30.0% |

Ex-ante annualised volatility is about 4.3% in both cases. These are the
mechanical output of the v1 model, not an operational instruction.

## 5. Limitations

- **Incomplete objective:** variance alone ignores expected return, inflation
  and the accumulation goal. The result is a defensive portfolio anchored to
  the constraints, not an economic optimum.
- **Estimation error:** weekly covariances estimated over 3-5 years remain
  noisy; shrinkage and EWMA mitigate but do not eliminate the problem.
  Corner solutions are the typical symptom.
- **Design overfitting:** universe, constraints and benchmark were chosen
  today with knowledge of recent history. The walk-forward design removes
  lookahead in the weights, not bias in the researcher's choices.
- **Survivorship/selection bias:** instruments and proxies are those that
  survived and are known today; closed or merged funds are not represented.
- **Proxy mismatch:** an EM index without small caps, an ESG global aggregate
  instead of the standard one, currency-hedged commodities instead of unhedged.
  The proxies' historical correlations do not coincide with those of the
  current instruments.
- **Incomplete costs:** only the hypothesised commissions are included.
  Excluded: spreads, slippage, taxes, stamp duty, custody fees and rounding
  to whole units. With quarterly orders funded by three monthly contributions, a spread of even 0.1-0.3% would add non-negligible costs relative to the fixed
  minimum.
- **Single period:** one out-of-sample regime (2019-2026) with a strong
  equity bull market and a bond shock. Sharpe ratios and returns are not
  generalisable; in a weak equity decade the ranking could reverse.
- **Data:** justETF market prices with calendar filling; possible differences
  versus official NAVs, corporate actions and closing times across venues.
  The endpoint is not guaranteed as a stable API.

## 6. Next technical steps towards the dashboard

1. **Redesign the objective before the interface.** Variants to compare
   out-of-sample: (a) a strategic equity band of 40-60% with minimum
   variance applied only inside the band; (b) a 7-8% volatility target with
   maximisation of a prudent, heavily shrunk expected return; (c) risk
   budgets with minimum/maximum risk contributions per block; (d) explicit
   minimum weights for gold/inflation-linked if that diversification is
   genuinely wanted, stating its expected cost.
2. **Verify the actual broker conditions** (commissions, custody fees, whole
   units, instruments genuinely tradable online) and pass them in as
   parameters, not constants in the code.
3. **Choose a sustainable data source** for the weekly update, with fallback
   and quality checks (gaps, jumps, dates).
4. Only then: a dashboard with target weights, drift versus the actual
   allocation, the model's suggested next quarterly purchase, estimated
   costs, risk contributions, and alerts only when drift exceeds operational
   thresholds.
5. A **paper-trading** period of at least a few quarters, comparing signal,
   real costs and behaviour before any real-money use.
