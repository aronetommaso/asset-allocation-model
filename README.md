# Asset Allocation Model

A rolling-window asset allocation research project with a live dashboard,
walk-forward backtesting, transaction-cost modelling, and a weekly
allocation update pipeline.

**Live dashboard:** https://aronetommaso.github.io/asset-allocation-model/

> **Disclaimer:** This project is educational and modelling research. It is
> not personalised financial advice and not a recommendation to buy or sell
> any security. Past performance does not guarantee future results.

## Overview

This repository contains an end-to-end asset allocation workflow for a
moderate-risk, highly diversified ETF portfolio:

- a candidate universe of ETF building blocks tradable on Borsa Italiana;
- a walk-forward backtest with realistic contribution flows and trading
  costs;
- a comparison of nine allocation models, from static allocation and
  minimum variance to Black-Litterman and a machine-learning regime overlay;
- a weekly update script that recomputes target allocations from the latest
  market data;
- a static, dependency-free dashboard that visualises the current target
  allocation, model diagnostics, trading guidance, and backtest results.

The investor profile assumed throughout the research is moderate risk,
with equity capped at 60%, a long horizon of over five years, an initial
normalised contribution scenario (initial capital equal to twenty monthly contributions, then regular monthly contributions). All public outputs are percentages or indices only.

## Live dashboard

The dashboard is available at:

**https://aronetommaso.github.io/asset-allocation-model/**

It is a dark, financial-terminal-style interface designed for weekly
monitoring. It shows:

- the current target allocation by ETF block;
- deviations from the strategic anchor allocation;
- equity exposure, defensive allocation, ex-ante volatility, and estimated
  stress-regime probability;
- quarterly trading guidance based on accumulated contributions and
  estimated broker commissions;
- allocation history across weekly snapshots;
- Black-Litterman views and confidence indicators;
- Hierarchical Risk Parity and risk-parity diagnostic allocations;
- backtest value-index paths and model comparison metrics;
- methodology, assumptions, and limitations.

The dashboard loads its data at runtime from the committed files in
`results/`. When the weekly update pipeline commits a new allocation
snapshot, the published page reflects the new data without a separate
front-end deployment.

## Selected model architecture

The research compared static allocation, constrained minimum variance,
risk parity, Hierarchical Risk Parity, target volatility, Black-Litterman
variants, and a machine-learning regime overlay under identical data,
contribution flows, trading rules, and transaction costs.

The selected architecture is a hybrid model:

1. **Strategic anchor.** A moderate long-term allocation provides the
   equilibrium reference portfolio.
2. **Bounded Black-Litterman tilts.** Quantitative views may move the
   portfolio away from the anchor, but only within controlled deviation
   limits and with a penalty for excessive turnover.
3. **ML regime overlay.** A Gaussian-mixture regime model conditions
   covariance estimates and view confidence. It is used as a risk overlay,
   not as a direct return forecaster.
4. **Diagnostic challengers.** Hierarchical Risk Parity and risk parity are
   computed alongside the selected model to monitor robustness and expose
   materially different risk allocations.

This design was selected because pure minimum variance proved excessively
defensive, unconstrained Black-Litterman momentum views were unstable and
costly, and direct machine-learning return prediction would be fragile with
the limited number of independent market regimes in the sample.

## Investment universe

The candidate universe contains nine building blocks tradable on Borsa
Italiana:

| Ticker | Building block |
|---|---|
| SWDA | Developed-market equity |
| EIMI | Emerging-market equity |
| XSWC | Developed-market small-cap equity |
| AGGH | currency-hedged global aggregate bonds |
| AAA13 | High-quality government bonds, 1–3 years |
| IBCI | Euro inflation-linked government bonds |
| SGLD | Physical gold |
| CMOD | Diversified commodities |
| XEON | Overnight money market |

The long-history backtest uses eight blocks. XSWC is excluded from the
historical comparison because the Milan-listed instrument was launched only
in 2025. Where a current instrument has insufficient history, declared
proxy series are used and documented in the research reports.

## Research findings

The principal out-of-sample comparison covers 29 March 2019 to
9 December 2026. All strategies use the same contribution schedule,
quarterly trading rule, and hypothesised transaction costs.

| Strategy | Return p.a. | Volatility | Sharpe | Max drawdown |
|---|---:|---:|---:|---:|
| Static moderate / Black-Litterman, no views | 6.96% | 8.43% | 0.69 | -16.9% |
| Hierarchical Risk Parity | 6.07% | 6.15% | 0.78 | -13.6% |
| Risk parity | 5.74% | 6.71% | 0.68 | -12.2% |
| Target volatility, 7.5% | 6.05% | 7.93% | 0.62 | -17.5% |
| Black-Litterman with momentum views | 6.14% | 6.90% | 0.72 | -15.1% |
| ML regime Black-Litterman | 5.97% | 6.92% | 0.69 | -15.1% |
| Minimum variance, 3-year window | 4.18% | 4.85% | 0.61 | -9.6% |
| Minimum variance, 5-year window | 3.93% | 4.80% | 0.57 | -9.6% |

No dynamic model outperformed the static allocation on return during this
period. Hierarchical Risk Parity delivered the strongest risk-adjusted
profile, while minimum variance produced the smallest drawdown at the cost
of materially lower returns. These results support a disciplined strategic
anchor with bounded tactical deviations rather than unconstrained dynamic
optimisation.

Full research reports:

- [Ticker universe and walk-forward backtest v1](docs/ticker-universe-and-backtest-v1.md)
- [Multi-model comparison v2](docs/model-comparison-v2.md)

## Weekly allocation update

The weekly pipeline is implemented in `src/weekly_update.py`. Each run:

1. downloads or loads the latest weekly total-return series;
2. estimates covariance and market-regime probabilities using only data
   available at the calculation date;
3. computes Black-Litterman views, confidence levels, and bounded tilts
   versus the strategic anchor;
4. calculates HRP and risk-parity diagnostic allocations;
5. writes a dashboard-ready JSON snapshot and updates the allocation
   history;
6. produces quarterly trading guidance that accounts for estimated order
   commissions.

Run it locally with:

```bash
python3 src/weekly_update.py
```

Useful options include:

```bash
python3 src/weekly_update.py --offline
python3 src/weekly_update.py --offline --dry-run
python3 src/weekly_update.py --as-of 2026-12-09 --monthly-contribution-units 1
python3 src/weekly_update.py --current-holdings holdings.csv
```

The script is idempotent for a given data date: rerunning the same weekly
calculation updates the corresponding history row instead of duplicating it.

**Privacy by design:** public outputs contain percentages and normalised
indices only. Contributions and cash are handled in abstract units (one
monthly contribution = 1 unit), holdings are accepted locally as portfolio
shares (`ticker,weight`), and real currency amounts are never written to
committed files or shown on the dashboard.
Online runs fail visibly when data cannot be downloaded or is stale, rather
than presenting old observations as current.

## Trading-cost assumptions

Monthly contributions are accumulated as cash and invested approximately
once per quarter through a single order into the most underweight block.
This reflects the economics of small contributions under fixed minimum
commissions.

The backtest assumes an online broker schedule of:

```text
variable 0.24% of trade value plus fixed components equal to 4.33% of one monthly contribution at the minimum
```

For a quarterly order funded by three monthly contributions, the minimum cost is therefore about 1.44% of the trade.
The schedule is a research assumption based on the intended broker context
and must be verified against current contractual conditions before any
real-money use.

## Repository structure

```text
.
├── index.html                         # Dashboard entry point
├── assets/
│   ├── styles.css                     # Dark financial-terminal theme
│   └── app.js                         # Data loading and SVG charts
├── src/
│   ├── backtest.py                    # Universe, simulation, and v1 model
│   ├── model_comparison.py            # Multi-model comparison
│   └── weekly_update.py               # Weekly allocation pipeline
├── docs/
│   ├── ticker-universe-and-backtest-v1.md
│   └── model-comparison-v2.md
├── results/
│   ├── weekly_allocations.json        # Latest dashboard snapshot
│   ├── weekly_allocations_history.csv # Weekly allocation history
│   ├── model_comparison_metrics.csv   # Model comparison metrics
│   └── ...                            # Backtest targets and simulations
├── requirements.txt
└── README.md
```

The raw downloaded data cache is intentionally excluded from version
control. It is regenerated locally by the research scripts.

## Running the project locally

Requirements: Python 3 with `numpy`, `pandas`, `scipy`, and `requests`.

```bash
pip install -r requirements.txt
python3 src/backtest.py
python3 src/model_comparison.py
python3 src/weekly_update.py --offline
```

To view the dashboard locally, serve the repository root with a static
HTTP server:

```bash
python3 -m http.server 8000
```

Then open `http://localhost:8000`.

The published dashboard is available at
https://aronetommaso.github.io/asset-allocation-model/.

## Data and limitations

Market data is obtained from the justETF `performance-chart` endpoint as
base-currency total-return index series with dividends reinvested, resampled to weekly
frequency. Fund total expense ratios are already embedded in the prices.

Important limitations include:

- the data endpoint is not a documented public API with stability or
  licensing guarantees;
- some historical series are proxies rather than the current instruments;
- bid-ask spreads, slippage, taxes, stamp duty, custody fees, and
  whole-unit rounding are excluded;
- broker commissions are hypothesised and require verification;
- the out-of-sample period contains a limited set of market regimes;
- universe and constraint choices may contain researcher design bias;
- model rankings from 2019–2026 may not generalise to weaker equity
  decades or different inflation and interest-rate regimes.

The model should therefore be paper-traded and monitored for allocation
stability, turnover, data quality, and implementation costs before any
real-money use.

## Roadmap

- Enable and monitor the scheduled weekly GitHub Actions update.
- Verify broker commissions, custody fees, tradability, and whole-unit
  constraints.
- Replace the research data endpoint with a sustainable data source.
- Add drift monitoring against actual holdings.
- Add risk contributions and operational alerts to the weekly snapshot.
- Paper-trade the selected architecture for several quarters.
