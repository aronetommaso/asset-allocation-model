# Asset Allocation Model

A research project on rolling-window asset allocation for a moderate-risk,
highly diversified ETF portfolio, with transaction costs included and a
walk-forward backtest. The repository contains the research iterations
(ticker universe selection, backtest v1, a multi-model comparison v2), the
weekly allocation update script, and a static dashboard (dark,
financial-terminal style) that visualises the weekly target allocations.

> **Disclaimer:** This is educational and modelling research. It is not
> personalised financial advice and not a recommendation to buy or sell any
> security. Past performance does not guarantee future results.

## Overview

- **Investor profile assumed:** moderate risk, equity capped at 60%,
  long horizon (over 5 years), EUR 3,000 initial capital in the central
  scenario plus EUR 150/month contributions.
- **Universe:** 9 candidate blocks tradable on Borsa Italiana (developed and
  emerging-market equity, developed small cap, EUR-hedged global aggregate
  bonds, high-quality euro government bonds 1-3 years, euro inflation-linked
  bonds, physical gold, diversified commodities, EUR overnight money market).
  The backtest uses 8 blocks, because the Milan-listed small-cap ETF was only
  launched in 2025.
- **Model:** constrained minimum variance on weekly returns, estimated on a
  rolling window (3 years vs 5 years), EWMA covariance with shrinkage, a
  turnover penalty, long-only constraints and per-block weight limits.
- **Trading simulation:** monthly contributions are accumulated as cash and
  invested with a single quarterly purchase of the most underweight block;
  sales are exceptional. Order costs use a hypothesised broker schedule
  (Intesa Sanpaolo online orders on Borsa Italiana:
  `max(EUR 3.50, 0.24% of trade value) + EUR 3.00`, i.e. about EUR 6.50
  minimum per order). This schedule is an assumption to verify, not a
  confirmed official tariff.
- **Validation:** walk-forward out-of-sample backtest from 29 March 2019 to
  9 December 2026, compared against a static moderate allocation
  (50% equity).

## Key findings (v1)

| Strategy | Annual return (TWR) | Volatility | Sharpe vs XEON | Max drawdown | Final wealth on EUR 16,950 contributed |
|---|---:|---:|---:|---:|---:|
| Model, 3-year window | 4.18% | 4.85% | 0.61 | -9.6% | EUR 20,759 |
| Model, 5-year window | 3.93% | 4.80% | 0.57 | -9.6% | EUR 20,465 |
| Static moderate (50% equity) | 6.96% | 8.43% | 0.69 | -16.9% | EUR 23,314 |

- **Pure minimum variance collapses into a defensive corner solution:**
  equity stays at its 30% floor, the money-market and short euro government
  blocks sit at their caps, and gold, commodities and inflation-linked bonds
  are almost always at zero. It cuts volatility and drawdown versus the
  static allocation, but gives up a lot of expected return and cancels the
  diversification the broad universe was meant to provide.
- **3-year vs 5-year window: small difference.** The 3-year window returned
  slightly more in this period with almost identical volatility and
  drawdown; the 5-year window produces more stable target weights. There is
  not enough evidence to declare either window superior.
- **The static allocation earned more with a better Sharpe ratio** in this
  period, at the cost of roughly double the maximum drawdown. The comparison
  is mainly a risk choice, not a victory for the model.
- **Next step:** redesign the objective with a strategic anchor (for example
  a higher, narrower equity band, a volatility target, risk budgets, or
  explicit minimum weights for diversifiers) and compare variants
  out-of-sample before building any dashboard on top of it.

The full report, including the candidate universe table, methodology, stress
tests and limitations, is in
[`docs/ticker-universe-and-backtest-v1.md`](docs/ticker-universe-and-backtest-v1.md).

## Model comparison (v2)

Nine models were compared walk-forward on identical data, flows, trading
rules and costs: static moderate, constrained minimum variance (3y/5y),
risk parity, Hierarchical Risk Parity, target volatility, Black-Litterman
without views, Black-Litterman with momentum views, and an ML regime
overlay (Gaussian-mixture regime model conditioning Black-Litterman
covariance and view confidence).

| Strategy | Return p.a. | Volatility | Sharpe | Max drawdown |
|---|---:|---:|---:|---:|
| Static moderate / BL no views | 6.96% | 8.43% | 0.69 | -16.9% |
| HRP (projected) | 6.07% | 6.15% | 0.78 | -13.6% |
| Risk parity | 5.74% | 6.71% | 0.68 | -12.2% |
| Target volatility 7.5% | 6.05% | 7.93% | 0.62 | -17.5% |
| BL with momentum views | 5.42% | 6.79% | 0.63 | -15.1% |
| ML regime BL | 5.76% | 6.88% | 0.67 | -15.1% |

No dynamic model beat the static allocation on return in this period. HRP
had the best risk-adjusted profile but sits at the mandate bounds; BL
momentum views were unstable and costly; the ML overlay helped mainly by
distrusting views in stress. The recommended dashboard architecture is a
strategic anchor (static / BL without views) with bounded Black-Litterman
tilts, the ML regime probability as a risk overlay, and HRP/risk parity as
diagnostic challengers. Full methodology, sensitivity analysis and critical
assessment: [`docs/model-comparison-v2.md`](docs/model-comparison-v2.md).

## Repository structure

```text
.
├── index.html             # static dashboard (GitHub Pages entry point)
├── assets/
│   ├── styles.css         # dark financial-terminal theme
│   └── app.js             # data loading + hand-rolled SVG charts
├── README.md
├── requirements.txt
├── .gitignore
├── .github/workflows/
│   └── weekly-update.yml  # scheduled weekly allocation update
├── src/
│   ├── backtest.py        # universe definition, model, simulation, outputs
│   ├── model_comparison.py  # multi-model walk-forward comparison (v2)
│   └── weekly_update.py   # weekly target allocations for the dashboard
├── docs/
│   ├── ticker-universe-and-backtest-v1.md   # full research report (v1)
│   └── model-comparison-v2.md               # multi-model comparison (v2)
└── results/
    ├── metrics.csv                     # headline metrics per strategy
    ├── results.json                    # full structured results and assumptions
    ├── targets_model_3y.csv            # quarterly target weights, 3y window
    ├── targets_model_5y.csv            # quarterly target weights, 5y window
    ├── targets_static.csv              # static benchmark weights
    ├── simulation_model_3y.csv         # weekly wealth / NAV / contributions
    ├── simulation_model_5y.csv
    ├── simulation_static.csv
    ├── weekly_prices_proxy_eur.csv     # weekly EUR total-return series (proxies)
    ├── weekly_prices_current_eur.csv   # weekly EUR series, current universe
    ├── model_comparison_metrics.csv    # headline metrics, nine models (v2)
    ├── model_comparison_sensitivity.csv  # sensitivity / ablation variants
    ├── model_comparison_results.json   # full structured v2 results
    ├── model_comparison_targets_*.csv  # quarterly target weights per model
    ├── weekly_allocations.json         # latest weekly target snapshot
    └── weekly_allocations_history.csv  # one row per weekly data date
```

The raw downloaded data cache (`data/`) is intentionally **not** committed:
it is regenerated by the script on first run (see below) and is excluded via
`.gitignore`, also because the data source's terms for redistribution are
unclear.

## How to run

Requirements: Python 3 with `numpy`, `pandas`, `scipy` and `requests`.

```bash
pip install -r requirements.txt
python3 src/backtest.py
python3 src/model_comparison.py
```

The model comparison reads the committed weekly proxy prices and needs no
network access.

On the first run the script downloads the required price series into a local
`data/` cache at the repository root and writes all outputs to `results/`.
Subsequent runs reuse the cache and work offline. Note that the download end
date is fixed in the script (`END = "2026-12-09"`) to reproduce the v1
results; change it to extend the sample.

## Weekly update

`src/weekly_update.py` computes the current target allocations of the
chosen architecture — strategic moderate anchor, bounded Black-Litterman
tilts (quadratic deviation penalty versus the anchor), and the
Gaussian-mixture regime overlay conditioning covariance and view
confidence — plus HRP and risk-parity diagnostic challengers. It imports
the model code from `src/model_comparison.py` and `src/backtest.py`, so it
cannot silently diverge from the backtested logic.

```bash
python3 src/weekly_update.py              # online: download latest data
python3 src/weekly_update.py --offline    # committed price files, no network
python3 src/weekly_update.py --offline --dry-run   # print snapshot, write nothing
python3 src/weekly_update.py --as-of 2026-12-09 --contribution-eur 150
python3 src/weekly_update.py --current-holdings holdings.csv
```

Options: `--as-of YYYY-MM-DD` (use data up to that date; default today),
`--dry-run`, `--offline`, `--contribution-eur` (monthly contribution,
default 150), `--accumulated-cash-eur` (default: three monthly
contributions), `--current-holdings CSV` with columns `ticker,value_eur`,
`--output-dir`, and `--max-staleness-days` (default 10).

Outputs, designed to be consumed by the future dashboard:

- `results/weekly_allocations.json` — latest snapshot: data date and
  generation time, target weights per block, anchor weights and deviations,
  equity weight, ex-ante volatility, regime probabilities, the
  Black-Litterman views with their confidences, HRP/risk-parity diagnostic
  weights, model parameters, and trading guidance.
- `results/weekly_allocations_history.csv` — one row per data date with
  model and diagnostic weights. Re-running for the same week replaces that
  row instead of duplicating it; a no-change rerun leaves both files
  byte-identical.

Trading guidance follows the assumed cost schedule: accumulate monthly
contributions as cash and trade about once per quarter in a single order
into the most underweight block, with the estimated commission and a
warning when it exceeds 2% of the trade value. Without
`--current-holdings`, the suggested block is based on target weights only
(the largest positive tilt versus the anchor) and is labelled as such.

**Automation:** `.github/workflows/weekly-update.yml` runs the script
every Monday at 06:30 UTC (07:30 in Rome in winter, 08:30 in summer;
GitHub cron does not follow daylight saving time) and can also be started
manually from the Actions tab. It uses least-privilege `contents: write`
permission and commits the two output files only if they changed. The job
runs online on purpose: if the data source blocks GitHub Actions IPs,
errors out, or only serves stale data, the script exits non-zero and the
job fails visibly instead of committing old data as if it were new. The
same applies locally — online runs refuse observations older than
`--max-staleness-days`, while offline runs always declare the effective
data date in the outputs.

## Dashboard

A static, dependency-free dashboard lives at the repository root
(`index.html` + `assets/styles.css` + `assets/app.js`, hand-rolled SVG
charts, no build step). It shows the current target allocation (donut,
weights vs strategic anchor, tilt bars), key indicators (equity weight,
defensive share, ex-ante volatility, stress probability), the quarterly
trading guidance, allocation history, HRP/risk-parity diagnostics,
Black-Litterman views, backtest wealth paths and the model comparison
metrics.

Data is loaded at runtime from the committed result files, so the weekly
update refreshes the dashboard automatically:

- `results/weekly_allocations.json` — latest snapshot and trading guidance
- `results/weekly_allocations_history.csv` — allocation history
- `results/model_comparison_metrics.csv` — model comparison table
- `results/simulation_{static,model_3y,model_5y}.csv` — backtest curves

Run it locally from the repository root (a static server is needed because
the page fetches the data files):

```bash
python3 -m http.server 8000
# then open http://localhost:8000
```

**GitHub Pages:** in the repository settings, enable Pages with source
"Deploy from a branch", branch `main`, folder `/ (root)`. The dashboard is
then served at `https://<owner>.github.io/asset-allocation-model/` and
picks up new weekly snapshots as soon as the update workflow commits them.

## Data source and limitations

- **Source:** the justETF `performance-chart` endpoint, EUR market values
  with dividends reinvested, resampled to weekly frequency. Fund TERs are
  already embedded in the prices and are not subtracted twice.
- This endpoint is not a documented public API with stability or licensing
  guarantees. It is fine for research and prototyping; a production dashboard
  needs a data source with clear terms of use.
- Where the current investable ETF is too young, declared proxy series are
  used for the long backtest (emerging markets, EUR-hedged global aggregate,
  commodities). Proxy indices differ from the current instruments, so
  historical correlations are approximate.
- **Costs are incomplete:** only the hypothesised order commissions are
  included. Bid-ask spreads, slippage, capital-gains tax, stamp duty,
  custody fees and rounding to whole ETF units are excluded.
- **Single out-of-sample regime:** 2019-2026 contains a strong equity bull
  market and a bond shock. Returns and Sharpe ratios are not generalisable,
  and the strategy ranking could reverse in a weak equity decade.
- Universe, constraints and benchmark were chosen with knowledge of recent
  history: the walk-forward design removes lookahead in the weights, not
  researcher design bias or survivorship/selection bias.

See the [full report](docs/ticker-universe-and-backtest-v1.md) for details.

## Roadmap

1. ~~Build the anchored Black-Litterman variant with the ML regime overlay~~
   Done: see `src/weekly_update.py` and the weekly GitHub Actions workflow.
   Next, validate it in paper trading and monitor weight stability.
2. Verify the real broker conditions (commissions, custody fees, whole-unit
   constraints, online tradability) and pass them as parameters.
3. Choose a sustainable weekly data source with quality checks.
4. ~~Build the dashboard~~ Done: static dark dashboard at the repository
   root, fed by the weekly snapshot. Next: drift versus actual holdings,
   risk contributions in the snapshot, alerts only when drift exceeds
   operational thresholds.
5. Paper-trade for at least a few quarters before any real-money use.
