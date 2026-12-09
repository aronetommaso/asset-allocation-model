#!/usr/bin/env python3
"""
Asset allocation walk-forward backtest (educational research, not advice).

Data: justETF performance-chart endpoint, base-currency total-return values
with dividends reinvested (includeDividends=true). Public outputs are
percentage-only: simulations run in abstract normalised units (one monthly
contribution = 1 unit) and results are reported as indices and shares,
never as currency amounts. Daily calendar series are resampled to
weekly (W-FRI, last observation). Downloaded series are cached as CSV so the
backtest is reproducible offline after the first run.

Long-history proxy series are used for blocks whose current investable ETF is
younger. Current-universe series are downloaded separately to compute the
latest illustrative target weights.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from scipy.optimize import minimize

BASE = Path(__file__).resolve().parents[1]  # repository root
DATA = BASE / "data"  # local download cache (git-ignored, regenerated on run)
RESULTS = BASE / "results"
DATA.mkdir(parents=True, exist_ok=True)
RESULTS.mkdir(parents=True, exist_ok=True)
END = "2026-12-09"

# Block order used everywhere.
BLOCKS = ["SWDA", "EIMI", "AGGH", "AAA13", "IBCI", "SGLD", "CMOD", "XEON"]
EQUITY = [0, 1]

# Long-history series for the walk-forward backtest (proxy where noted).
BACKTEST_SERIES = {
    "SWDA": ("IE00B4L5Y983", "current ETF"),
    "EIMI": ("IE00B4L5YC18", "proxy: iShares MSCI EM UCITS ETF (Acc), MSCI EM not EM IMI"),
    "AGGH": ("LU0942970798", "proxy: Xtrackers II ESG Global Aggregate Bond 5C currency-hedged"),
    "AAA13": ("LU1829219556", "current ETF"),
    "IBCI": ("IE00B0M62X26", "current ETF"),
    "SGLD": ("IE00B579F325", "current ETC"),
    "CMOD": ("IE00B58HMN42", "proxy: UBS CMCI Composite hedged acc (currency-hedged, unlike CMOD)"),
    "XEON": ("LU0290358497", "current ETF"),
}
# Current investable universe (for latest target weights only).
CURRENT_SERIES = {
    "SWDA": "IE00B4L5Y983",
    "EIMI": "IE00BKM4GZ66",
    "AGGH": "IE00BDBRDM35",
    "AAA13": "LU1829219556",
    "IBCI": "IE00B0M62X26",
    "SGLD": "IE00B579F325",
    "CMOD": "IE00BD6FTQ80",
    "XEON": "LU0290358497",
}

STATIC_W = np.array([0.42, 0.08, 0.30, 0.05, 0.05, 0.05, 0.00, 0.05])

# Per-asset bounds (long-only).
BOUNDS = [
    (0.20, 0.45),  # SWDA
    (0.00, 0.15),  # EIMI
    (0.00, 0.40),  # AGGH
    (0.00, 0.30),  # AAA13
    (0.00, 0.20),  # IBCI
    (0.00, 0.15),  # SGLD
    (0.00, 0.10),  # CMOD
    (0.00, 0.30),  # XEON
]
TURNOVER_PENALTY = 0.000005  # added to weekly-variance objective per unit L1 change
SHRINKAGE = 0.20          # covariance shrinkage toward diagonal
EWMA_HALFLIFE_WEEKS = 52
MIN_TRADE_UNITS = 0.5    # skip small rebalancing trades (fee minimisation)
INITIAL_UNITS = 20.0     # normalised initial capital, in monthly-contribution units
MONTHLY_UNITS = 1.0      # one monthly contribution = 1 abstract unit


def fetch_series(isin: str, date_from: str, date_to: str = END) -> pd.Series:
    cache = DATA / f"{isin}_{date_from}_{date_to}.csv"
    if cache.exists():
        s = pd.read_csv(cache, index_col=0, parse_dates=True).iloc[:, 0]
        return s.rename(isin)
    params = {
        "locale": "en", "currency": "EUR", "valuesType": "MARKET_VALUE",
        "reduceData": "false", "includeDividends": "true",
        "dateFrom": date_from, "dateTo": date_to,
    }
    last_err = None
    for attempt in range(3):
        try:
            r = requests.get(
                f"https://www.justetf.com/api/etfs/{isin}/performance-chart",
                params=params, timeout=60,
                headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
            )
            r.raise_for_status()
            rows = r.json()["series"]
            s = pd.Series(
                {pd.Timestamp(x["date"]): float(x["value"]["raw"]) for x in rows},
                name=isin,
            ).sort_index()
            s = s[~s.index.duplicated(keep="last")]
            if s.empty:
                raise RuntimeError(f"empty series returned for {isin}")
            s.to_csv(cache, header=["value_total_return"])
            time.sleep(1.0)
            return s
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"download failed for {isin}: {last_err}")


def weekly_prices(series_map: dict[str, str], date_from: str,
                  date_to: str = END) -> pd.DataFrame:
    cols = {}
    for block, isin in series_map.items():
        cols[block] = fetch_series(isin, date_from, date_to)
    df = pd.DataFrame(cols)
    # Daily calendar-filled series -> weekly last observation, labelled with
    # the actual last date in each week (not the future Friday bin label).
    grouped = df.groupby(pd.Grouper(freq="W-FRI"))
    wk = grouped.last()
    wk.index = grouped.apply(lambda g: g.index.max()).values
    return wk


def normalised(prices: pd.DataFrame) -> pd.DataFrame:
    """Rebase each series to an index of 100 at its first observation.

    Committed price files are indices, not market prices, so the public
    repository contains percentages and indices only.
    """
    return prices / prices.apply(lambda s: s.dropna().iloc[0]) * 100.0


def estimate_cov(weekly_rets: pd.DataFrame) -> np.ndarray:
    """EWMA covariance with shrinkage toward its diagonal."""
    x = weekly_rets.values
    n = len(x)
    ages = np.arange(n - 1, -1, -1)
    w = 0.5 ** (ages / EWMA_HALFLIFE_WEEKS)
    w = w / w.sum()
    mu = w @ x
    xc = x - mu
    cov = (xc * w[:, None]).T @ xc
    cov = cov / max(1.0 - float(w @ w), 1e-9)  # approx. unbiased correction
    cov = (1 - SHRINKAGE) * cov + SHRINKAGE * np.diag(np.diag(cov))
    return cov


def target_weights(cov: np.ndarray, prev_w: np.ndarray | None) -> np.ndarray:
    n = len(BLOCKS)

    def obj(w):
        val = float(w @ cov @ w)
        if prev_w is not None:
            val += TURNOVER_PENALTY * float(np.sum(np.abs(w - prev_w)))
        return val

    def grad(w):
        g = 2 * cov @ w
        if prev_w is not None:
            g = g + TURNOVER_PENALTY * np.sign(w - prev_w)
        return g

    cons = [
        {"type": "eq", "fun": lambda w: np.sum(w) - 1.0,
         "jac": lambda w: np.ones(n)},
        # Equity 30%-60% (moderate profile, minimum-variance tilt).
        {"type": "ineq", "fun": lambda w: w[EQUITY].sum() - 0.30,
         "jac": lambda w: np.array([1.0 if i in EQUITY else 0.0 for i in range(n)])},
        {"type": "ineq", "fun": lambda w: 0.60 - w[EQUITY].sum(),
         "jac": lambda w: np.array([-1.0 if i in EQUITY else 0.0 for i in range(n)])},
        # Defensive block (global agg + gov 1-3y + overnight) >= 25%.
        {"type": "ineq", "fun": lambda w: w[[2, 3, 7]].sum() - 0.25,
         "jac": lambda w: np.array([1.0 if i in (2, 3, 7) else 0.0 for i in range(n)])},
        # Gold + commodities <= 20%.
        {"type": "ineq", "fun": lambda w: 0.20 - w[[5, 6]].sum(),
         "jac": lambda w: np.array([-1.0 if i in (5, 6) else 0.0 for i in range(n)])},
    ]
    x0 = prev_w.copy() if prev_w is not None else STATIC_W.copy()
    res = minimize(obj, x0, jac=grad, bounds=BOUNDS, constraints=cons,
                   method="SLSQP", options={"maxiter": 500, "ftol": 1e-12})
    if not res.success:
        raise RuntimeError(f"optimiser failed: {res.message}")
    w = np.clip(res.x, 0, None)
    return w / w.sum()


def order_cost(trade_units: float) -> float:
    """Hypothesised broker order cost, in normalised contribution units.

    The fixed components are expressed as shares of one monthly
    contribution unit (minimum component 2.33% of a monthly contribution,
    plus a 2.00% ticket component), so no currency amount is ever needed
    or published. The variable component is 0.24% of trade value.
    """
    return max(0.023333333333333332, 0.0024 * abs(trade_units)) + 0.02


def simulate(prices: pd.DataFrame, targets: dict[pd.Timestamp, np.ndarray],
             initial: float = INITIAL_UNITS, monthly: float = MONTHLY_UNITS) -> dict:
    """
    Weekly simulation. External flows and trades happen at the weekly close
    after that week's return has been recorded (time-weighted returns).
    Contributions of one normalised unit are added at the first weekly date of each month
    (except the initial date). Rebalancing trades occur on target dates
    (quarterly), after the initial build at most one buy (most underweight block,
    using accumulated cash) and one exceptional sell per quarter.
    """
    dates = prices.index
    rets = prices.pct_change()
    holdings = np.zeros(len(BLOCKS))  # normalised units
    cash = float(initial)
    wealth_hist, twr_hist, flow_hist = [], [], []
    total_costs = 0.0
    gross_traded = 0.0
    n_orders = 0
    prev_target = None
    months_seen = set()

    for i, dt in enumerate(dates):
        if i > 0:
            r = rets.iloc[i].values
            before = holdings.sum() + cash
            holdings = holdings * (1.0 + r)
            after = holdings.sum() + cash
            twr_hist.append((dt, after / before - 1.0 if before > 0 else 0.0))
        flow = 0.0
        month_key = (dt.year, dt.month)
        if i > 0 and month_key not in months_seen:
            cash += monthly
            flow = monthly
        months_seen.add(month_key)
        flow_hist.append((dt, flow))

        if dt in targets:
            w = targets[dt]
            if prev_target is None:
                # Initial build: buy every target block with weight > 0.
                total = holdings.sum() + cash
                desired = w * total
                buys = np.maximum(desired - holdings, 0.0)
                est_cost = sum(order_cost(b) for b in buys if b > 0)
                if buys.sum() + est_cost > cash and buys.sum() > 0:
                    buys = buys * max(cash - est_cost, 0.0) / buys.sum()
                for j in range(len(BLOCKS)):
                    if buys[j] > 0:
                        c = order_cost(buys[j])
                        holdings[j] += buys[j]
                        cash -= buys[j] + c
                        total_costs += c
                        gross_traded += buys[j]
                        n_orders += 1
            else:
                # Quarterly operation coherent with high fixed minima:
                # at most one sell (only if a block is >12pp overweight,
                # trimmed back to +5pp) and one buy, directing all
                # accumulated cash to the most underweight block.
                total = holdings.sum() + cash
                actual_w = holdings / total
                overweight = actual_w - w
                j = int(np.argmax(overweight))
                if overweight[j] > 0.12:
                    sell = min(holdings[j], (overweight[j] - 0.05) * total)
                    if sell >= MIN_TRADE_UNITS:
                        c = order_cost(sell)
                        holdings[j] -= sell
                        cash += sell - c
                        total_costs += c
                        gross_traded += sell
                        n_orders += 1
                total = holdings.sum() + cash
                under_units = w * total - holdings
                j = int(np.argmax(under_units))
                if cash >= 2.0 / 3.0:
                    buy = cash - order_cost(cash)
                    c = order_cost(buy)
                    holdings[j] += buy
                    cash -= buy + c
                    total_costs += c
                    gross_traded += buy
                    n_orders += 1
            prev_target = w
        wealth_hist.append((dt, holdings.sum() + cash))

    wealth = pd.Series(dict(wealth_hist))
    twr = pd.Series(dict(twr_hist))
    flows = pd.Series(dict(flow_hist))
    years = (dates[-1] - dates[0]).days / 365.25
    nav = (1.0 + twr).cumprod()
    ann_ret = float(nav.iloc[-1] ** (1.0 / years) - 1.0)
    ann_vol = float(twr.std(ddof=1) * np.sqrt(52))
    rf = rets["XEON"].reindex(twr.index)
    excess = twr - rf
    sharpe = float(excess.mean() / excess.std(ddof=1) * np.sqrt(52)) if excess.std() > 0 else np.nan
    dd = nav / nav.cummax() - 1.0
    max_dd = float(dd.min())
    dd_trough = dd.idxmin()
    dd_peak = nav.loc[:dd_trough].idxmax()
    avg_wealth = float(wealth.mean())
    contributed_units = float(initial + flows.sum())
    final_units = float(wealth.iloc[-1])
    return {
        "wealth_units": wealth, "twr_weekly": twr, "nav": nav, "flows": flows,
        # Public outputs are indices/shares only, never currency amounts.
        "final_value_index": float(final_units / contributed_units * 100.0),
        "final_nav_index": float(nav.iloc[-1] * 100.0),
        "ann_return_twr": ann_ret, "ann_vol": ann_vol, "sharpe_vs_xeon": sharpe,
        "max_drawdown": max_dd,
        "max_dd_peak": str(dd_peak.date()), "max_dd_trough": str(dd_trough.date()),
        "total_cost_share_of_contributed": float(total_costs / contributed_units),
        "n_orders": int(n_orders),
        "gross_traded_share_of_contributed": float(gross_traded / contributed_units),
        "oneway_turnover_per_year": float(gross_traded / 2.0 / avg_wealth / years),
        "years": float(years),
        "final_weights": {
            b: float(holdings[i] / final_units) if final_units else 0.0
            for i, b in enumerate(BLOCKS)},
        "final_cash_share": float(cash / final_units) if final_units else 0.0,
    }


def stress_returns(twr: pd.Series) -> dict:
    windows = {
        "COVID crash 2020-02-19/2020-03-23": ("2020-02-19", "2020-03-23"),
        "Calendar 2022": ("2022-01-01", "2022-12-31"),
        "Rate shock 2022-01-01/2022-10-31": ("2022-01-01", "2022-10-31"),
        "Calendar 2020": ("2020-01-01", "2020-12-31"),
        "Calendar 2025": ("2025-01-01", "2025-12-31"),
    }
    out = {}
    for name, (a, b) in windows.items():
        seg = twr.loc[a:b]
        out[name] = float((1 + seg).prod() - 1) if len(seg) else None
    return out


def main():
    proxy_map = {b: isin for b, (isin, _) in BACKTEST_SERIES.items()}
    prices_all = weekly_prices(proxy_map, "2013-01-01")
    normalised(prices_all).to_csv(RESULTS / "weekly_prices_proxy.csv")
    print("Proxy weekly prices:", prices_all.shape,
          prices_all.index.min(), prices_all.index.max())
    print(prices_all.notna().sum().to_dict())

    rets_all = prices_all.pct_change()
    # Common sample: all blocks available.
    common = prices_all.dropna()
    print("Common sample:", common.index.min(), common.index.max(), len(common))
    rets = common.pct_change().dropna()

    # Quarterly rebalance dates: last weekly date of each calendar quarter.
    qdates = common.groupby([common.index.year, common.index.quarter]).apply(
        lambda g: g.index.max()).tolist()
    # OOS start: first quarter date with >=5y (260 weekly returns) of history.
    start_candidates = [d for d in qdates if len(rets.loc[:d]) >= 260]
    oos_start = start_candidates[0]
    print("OOS start (first target date):", oos_start)
    eval_dates = [d for d in qdates if d >= oos_start]
    prices_oos = common.loc[oos_start:]

    strategies = {}
    for label, window_weeks in [("model_3y", 156), ("model_5y", 260)]:
        targets, prev = {}, None
        for d in eval_dates:
            hist = rets.loc[:d].iloc[-window_weeks:]
            assert len(hist) == window_weeks
            assert hist.index.max() <= d  # no lookahead beyond rebalance close
            w = target_weights(estimate_cov(hist), prev)
            targets[d] = w
            prev = w
        strategies[label] = targets
    strategies["static"] = {d: STATIC_W.copy() for d in eval_dates}

    results = {}
    for label, targets in strategies.items():
        res = simulate(prices_oos, targets)
        tw = pd.DataFrame(targets, index=BLOCKS).T
        res["target_weights"] = tw
        res["alloc_mean"] = tw.mean().to_dict()
        res["alloc_min"] = tw.min().to_dict()
        res["alloc_max"] = tw.max().to_dict()
        res["stress"] = stress_returns(res["twr_weekly"])
        results[label] = res
        tw.to_csv(RESULTS / f"targets_{label}.csv")
        pd.DataFrame({
            "nav_index": (res["nav"] * 100.0).reindex(prices_oos.index),
            "value_index": res["wealth_units"] / (INITIAL_UNITS + res["flows"].cumsum()) * 100.0,
            "contribution_share": res["flows"] / MONTHLY_UNITS,
        }).to_csv(RESULTS / f"simulation_{label}.csv")

    # Sensitivity to the initial-capital ratio (same targets/flows).
    # Ratios are initial capital divided by one monthly contribution.
    sensitivity = {}
    for label, targets in strategies.items():
        sensitivity[label] = {}
        for name, ratio in [("low", INITIAL_UNITS / 3.0),
                            ("central", INITIAL_UNITS),
                            ("high", INITIAL_UNITS * 5.0 / 3.0)]:
            r = simulate(prices_oos, targets, initial=ratio)
            sensitivity[label][name] = {
                "initial_to_monthly_ratio": ratio,
                "final_value_index": r["final_value_index"],
                "total_cost_share_of_contributed":
                    r["total_cost_share_of_contributed"],
                "n_orders": r["n_orders"],
                "ann_return_twr": r["ann_return_twr"],
            }

    # Latest illustrative targets on the current investable universe.
    current_prices = weekly_prices(CURRENT_SERIES, "2021-01-01")
    normalised(current_prices).to_csv(RESULTS / "weekly_prices_current.csv")
    crets = current_prices.dropna().pct_change().dropna()
    latest = {}
    for label, window_weeks in [("model_3y", 156), ("model_5y", 260)]:
        hist = crets.iloc[-window_weeks:]
        w = target_weights(estimate_cov(hist), None)
        latest[label] = {
            "as_of": str(hist.index.max().date()),
            "weights": dict(zip(BLOCKS, np.round(w, 4))),
            "equity_weight": float(w[EQUITY].sum()),
            "ex_ante_weekly_vol_ann": float(np.sqrt(w @ estimate_cov(hist) @ w) * np.sqrt(52)),
        }

    summary = {
        "data_source": "justETF performance-chart API, base-currency total-return values, dividends reinvested; committed series rebased to index 100",
        "download_end": END,
        "proxy_series": {b: {"isin": i, "note": n} for b, (i, n) in BACKTEST_SERIES.items()},
        "current_series": CURRENT_SERIES,
        "common_sample": [str(common.index.min().date()), str(common.index.max().date())],
        "oos_start": str(oos_start.date()),
        "oos_end": str(prices_oos.index.max().date()),
        "rebalance_dates": [str(d.date()) for d in eval_dates],
        "assumptions": {
            "normalisation": "one monthly contribution = 1 abstract unit; "
                             "initial capital = 20 units; all public outputs "
                             "are percentages or indices",
            "order_cost": "variable 0.24% of trade value plus fixed components "
                          "equal to 4.33% of one monthly contribution at the "
                          "minimum (hypothesis, to verify)",
            "min_trade_units_after_initial": MIN_TRADE_UNITS,
            "turnover_penalty": TURNOVER_PENALTY, "shrinkage": SHRINKAGE,
            "ewma_halflife_weeks": EWMA_HALFLIFE_WEEKS,
            "bounds": dict(zip(BLOCKS, BOUNDS)),
            "equity_bounds": [0.30, 0.60],
            "static_weights": dict(zip(BLOCKS, STATIC_W)),
        },
        "results": {
            label: {k: v for k, v in res.items()
                    if k not in ("wealth_units", "twr_weekly", "nav", "flows", "target_weights")}
            for label, res in results.items()
        },
        "sensitivity_initial_capital": sensitivity,
        "latest_current_universe_targets": latest,
    }
    (RESULTS / "results.json").write_text(json.dumps(summary, indent=2, default=float))
    rows = []
    for label, res in results.items():
        rows.append({
            "strategy": label, "ann_return_twr": res["ann_return_twr"],
            "ann_vol": res["ann_vol"], "sharpe_vs_xeon": res["sharpe_vs_xeon"],
            "max_drawdown": res["max_drawdown"],
            "final_value_index": res["final_value_index"],
            "total_cost_share_of_contributed":
                res["total_cost_share_of_contributed"],
            "n_orders": res["n_orders"],
            "oneway_turnover_per_year": res["oneway_turnover_per_year"],
        })
    pd.DataFrame(rows).to_csv(RESULTS / "metrics.csv", index=False)
    print(pd.DataFrame(rows).to_string(index=False))
    print(json.dumps(latest, indent=2))


if __name__ == "__main__":
    main()
