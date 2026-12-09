#!/usr/bin/env python3
"""
Walk-forward comparison of asset-allocation models (educational research).

All models share the v1 universe (8 blocks), weekly total-return index series
committed in results/weekly_prices_proxy.csv, the same quarterly
rebalance dates, the same normalised cash flows (initial capital of 20 monthly-
contribution units plus one unit per month; percentages/indices only),
the same trading rule (one quarterly purchase of the most underweight block,
exceptional sales only) and the same hypothesised order-cost schedule.
Estimation at a rebalance date uses returns up to and including that date's
close, and trades are assumed to execute at that close (the v1 convention);
no future data enter any weight. Parameters are fixed a priori; sensitivity
variants are reported separately and are not selected on out-of-sample data.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import linkage
from scipy.optimize import minimize
from scipy.spatial.distance import squareform

import backtest as bt

BASE = Path(__file__).resolve().parents[1]
RESULTS = BASE / "results"
BLOCKS = bt.BLOCKS
IDX = {b: i for i, b in enumerate(BLOCKS)}
STATIC_W = bt.STATIC_W
BOUNDS = bt.BOUNDS

# --- A-priori parameters (fixed before looking at out-of-sample results) ---
COV_WINDOW = 260            # 5 years of weekly returns for covariance models
DELTA = 5.0                 # risk aversion for Black-Litterman / utility
TAU = 0.05                  # Black-Litterman prior uncertainty scalar
TARGET_VOL = 0.075          # annual volatility target
MOM_WEEKS = 26              # momentum lookback for views
VIEW_CAP_ANNUAL = 0.03      # cap on |Q| for relative views, annualised
VIEW_GAIN = 0.25            # shrinkage from trailing relative return to Q
UTILITY_TURNOVER_PENALTY = 0.00005  # weekly-return units per unit L1 change
ANCHOR_LAMBDA = 0.01        # quadratic deviation penalty vs strategic anchor
                            # (anchored-BL sensitivity variant in the v2 report)
RISK_BUDGETS = np.array([0.30, 0.07, 0.20, 0.05, 0.08, 0.12, 0.08, 0.10])
assert abs(RISK_BUDGETS.sum() - 1.0) < 1e-9


def group_constraints():
    n = len(BLOCKS)
    eq = np.array([1.0 if i in bt.EQUITY else 0.0 for i in range(n)])
    defn = np.array([1.0 if i in (2, 3, 7) else 0.0 for i in range(n)])
    real = np.array([1.0 if i in (5, 6) else 0.0 for i in range(n)])
    return [
        {"type": "eq", "fun": lambda w: np.sum(w) - 1.0,
         "jac": lambda w: np.ones(n)},
        {"type": "ineq", "fun": lambda w: eq @ w - 0.30, "jac": lambda w: eq},
        {"type": "ineq", "fun": lambda w: 0.60 - eq @ w, "jac": lambda w: -eq},
        {"type": "ineq", "fun": lambda w: defn @ w - 0.25, "jac": lambda w: defn},
        {"type": "ineq", "fun": lambda w: 0.20 - real @ w, "jac": lambda w: -real},
    ]


def solve(obj, grad, x0):
    res = minimize(obj, x0, jac=grad, bounds=BOUNDS,
                   constraints=group_constraints(), method="SLSQP",
                   options={"maxiter": 500, "ftol": 1e-12})
    if not res.success:
        raise RuntimeError(f"optimiser failed: {res.message}")
    w = np.clip(res.x, 0, None)
    return w / w.sum()


def project(w_raw: np.ndarray) -> np.ndarray:
    """Euclidean projection onto bounds and group constraints."""
    x0 = np.clip(w_raw, [b[0] for b in BOUNDS], [b[1] for b in BOUNDS])
    x0 = x0 / x0.sum()
    return solve(lambda w: float(np.sum((w - w_raw) ** 2)),
                 lambda w: 2 * (w - w_raw), x0)


def risk_parity(cov: np.ndarray, budgets: np.ndarray = RISK_BUDGETS) -> np.ndarray:
    def rc(w):
        var = float(w @ cov @ w)
        return w * (cov @ w) / var
    def obj(w):
        return float(np.sum((rc(w) - budgets) ** 2))
    return _solve_nograd(obj)


def _solve_nograd(obj):
    res = minimize(obj, STATIC_W.copy(), bounds=BOUNDS,
                   constraints=group_constraints(), method="SLSQP",
                   options={"maxiter": 500, "ftol": 1e-12})
    if not res.success:
        raise RuntimeError(f"optimiser failed: {res.message}")
    w = np.clip(res.x, 0, None)
    return w / w.sum()


def hrp_weights(cov: np.ndarray) -> np.ndarray:
    """Hierarchical Risk Parity (Lopez de Prado), then constraint projection."""
    vol = np.sqrt(np.diag(cov))
    corr = cov / np.outer(vol, vol)
    corr = np.clip(corr, -1, 1)
    dist = np.sqrt(np.clip((1 - corr) / 2, 0, None))
    np.fill_diagonal(dist, 0.0)
    link = linkage(squareform(dist, checks=False), method="single")
    # Quasi-diagonal order from the linkage tree.
    order = _quasi_diag(link, len(BLOCKS))
    w = np.ones(len(BLOCKS))
    clusters = [order]
    while clusters:
        clusters = [c[i:j] for c in clusters
                    for i, j in ((0, len(c) // 2), (len(c) // 2, len(c)))
                    if len(c) > 1]
        for i in range(0, len(clusters), 2):
            if i + 1 >= len(clusters):
                break
            left, right = clusters[i], clusters[i + 1]
            var_l = _cluster_var(cov, left)
            var_r = _cluster_var(cov, right)
            alpha = 1.0 - var_l / (var_l + var_r)
            w[left] *= alpha
            w[right] *= 1.0 - alpha
    return project(w / w.sum())


def _quasi_diag(link: np.ndarray, n: int) -> list[int]:
    order = [int(link[-1, 0]), int(link[-1, 1])]
    while max(order) >= n:
        new = []
        for item in order:
            if item >= n:
                new.extend([int(link[item - n, 0]), int(link[item - n, 1])])
            else:
                new.append(item)
        order = new
    return order


def _cluster_var(cov: np.ndarray, idx: list[int]) -> float:
    sub = cov[np.ix_(idx, idx)]
    ivp = 1.0 / np.diag(sub)
    ivp = ivp / ivp.sum()
    return float(ivp @ sub @ ivp)


def target_vol_weights(cov: np.ndarray, target: float = TARGET_VOL) -> np.ndarray:
    risky = STATIC_W.copy()
    risky[IDX["XEON"]] = 0.0
    risky = risky / risky.sum()
    forecast = float(np.sqrt(risky @ cov @ risky) * np.sqrt(52))
    scale = min(1.0, target / forecast) if forecast > 0 else 1.0
    scale = max(scale, 0.70)  # XEON cap of 30% in BOUNDS
    w = scale * risky
    w[IDX["XEON"]] += 1.0 - scale
    return project(w)


def utility_weights(mu: np.ndarray, cov: np.ndarray,
                    prev_w: np.ndarray | None,
                    anchor_lambda: float = 0.0) -> np.ndarray:
    def obj(w):
        val = (-(mu @ w) + 0.5 * DELTA * float(w @ cov @ w)
               + anchor_lambda * float(np.sum((w - STATIC_W) ** 2)))
        if prev_w is not None:
            val += UTILITY_TURNOVER_PENALTY * float(np.sum(np.abs(w - prev_w)))
        return val
    def grad(w):
        g = -mu + DELTA * cov @ w + 2 * anchor_lambda * (w - STATIC_W)
        if prev_w is not None:
            g = g + UTILITY_TURNOVER_PENALTY * np.sign(w - prev_w)
        return g
    x0 = prev_w.copy() if prev_w is not None else STATIC_W.copy()
    return solve(obj, grad, x0)


def basket(names_weights: dict[str, float]) -> np.ndarray:
    v = np.zeros(len(BLOCKS))
    for name, weight in names_weights.items():
        v[IDX[name]] = weight
    return v / v.sum()


# Relative views: (long basket, short basket). Momentum is measured on the
# trailing MOM_WEEKS log returns of each basket.
VIEW_DEFS = [
    ({"SWDA": 0.84, "EIMI": 0.16}, {"AGGH": 0.55, "AAA13": 0.20, "XEON": 0.25}),
    ({"EIMI": 1.0}, {"SWDA": 1.0}),
    ({"SGLD": 0.6, "CMOD": 0.4}, {"AGGH": 0.7, "XEON": 0.3}),
    ({"AGGH": 0.6, "IBCI": 0.4}, {"AAA13": 0.6, "XEON": 0.4}),
    ({"IBCI": 1.0}, {"AGGH": 1.0}),
]


def bl_views(prices_hist: pd.DataFrame, cov: np.ndarray,
             mom_weeks: int = MOM_WEEKS, omega_scale: float = 1.0):
    """Return (P, Q) with Q in weekly-return units, capped and shrunk."""
    logp = np.log(prices_hist.values)
    trail = logp[-1] - logp[-1 - mom_weeks]  # trailing log return per block
    rows, q = [], []
    for long_b, short_b in VIEW_DEFS:
        p = basket(long_b) - basket(short_b)
        rel_annual = float(p @ trail) * (52.0 / mom_weeks)
        q_annual = np.clip(VIEW_GAIN * rel_annual,
                           -VIEW_CAP_ANNUAL, VIEW_CAP_ANNUAL)
        rows.append(p)
        q.append(q_annual / 52.0)
    return np.array(rows), np.array(q)


def view_details(prices_hist: pd.DataFrame, cov: np.ndarray,
                 mom_weeks: int = MOM_WEEKS,
                 omega_scale: float = 1.0) -> list[dict]:
    """Human/machine-readable description of the BL views actually used.

    Q is the shrunk, capped annualised relative-return view; omega is the
    view-error variance in weekly-return units; confidence is a simple
    monotone transform of the prior view variance share, in (0, 1), meant
    for display rather than as a calibrated probability.
    """
    P, Q = bl_views(prices_hist, cov, mom_weeks, omega_scale)
    omega = np.diag(np.diag(P @ (TAU * cov) @ P.T)) * omega_scale
    details = []
    for i, (long_b, short_b) in enumerate(VIEW_DEFS):
        prior_var = float(P[i] @ (TAU * cov) @ P[i])
        details.append({
            "view": i + 1,
            "long_basket": long_b,
            "short_basket": short_b,
            "q_annual": float(Q[i] * 52.0),
            "omega_weekly_var": float(omega[i, i]),
            "confidence": float(prior_var / (prior_var + omega[i, i])),
        })
    return details


def black_litterman(cov: np.ndarray, prices_hist: pd.DataFrame | None,
                    prev_w: np.ndarray | None, mom_weeks: int = MOM_WEEKS,
                    omega_scale: float = 1.0,
                    anchor_lambda: float = 0.0) -> np.ndarray:
    pi = DELTA * cov @ STATIC_W  # implied equilibrium excess returns (weekly)
    if prices_hist is None:
        mu = pi
    else:
        P, Q = bl_views(prices_hist, cov, mom_weeks, omega_scale)
        omega = np.diag(np.diag(P @ (TAU * cov) @ P.T)) * omega_scale
        a = np.linalg.inv(TAU * cov) + P.T @ np.linalg.inv(omega) @ P
        b = np.linalg.inv(TAU * cov) @ pi + P.T @ np.linalg.inv(omega) @ Q
        mu = np.linalg.solve(a, b)
    return utility_weights(mu, cov, prev_w, anchor_lambda=anchor_lambda)


# --- ML regime model: diagonal Gaussian mixture fitted by EM (numpy only) ---
def regime_features(prices: pd.DataFrame) -> pd.DataFrame:
    """Weekly trailing features; row t uses data up to and including t."""
    rets = prices.pct_change()
    eq = 0.84 * rets["SWDA"] + 0.16 * rets["EIMI"]
    feats = pd.DataFrame(index=prices.index)
    feats["eq_vol_13w"] = eq.rolling(13).std() * np.sqrt(52)
    feats["eq_trend_26w"] = np.log(prices["SWDA"]).diff(26)
    feats["stock_bond_corr_26w"] = rets["SWDA"].rolling(26).corr(rets["AGGH"])
    feats["bond_ret_26w"] = np.log(prices["AGGH"]).diff(26)
    return feats.dropna()


def fit_gmm(x: np.ndarray, k: int = 3, iters: int = 200, seed: int = 7):
    """Diagonal-covariance GMM via EM. Deterministic quantile initialisation
    on the first feature (equity volatility)."""
    n, d = x.shape
    order = np.argsort(x[:, 0])
    means = np.array([x[order[int((i + 0.5) * n / k)]] for i in range(k)])
    variances = np.tile(x.var(axis=0) + 1e-6, (k, 1))
    weights = np.full(k, 1.0 / k)
    for _ in range(iters):
        logp = np.column_stack([
            np.log(weights[j]) - 0.5 * np.sum(
                np.log(2 * np.pi * variances[j])
                + (x - means[j]) ** 2 / variances[j], axis=1)
            for j in range(k)])
        logp -= logp.max(axis=1, keepdims=True)
        resp = np.exp(logp)
        resp /= resp.sum(axis=1, keepdims=True)
        nk = resp.sum(axis=0) + 1e-9
        weights = nk / n
        means = (resp.T @ x) / nk[:, None]
        for j in range(k):
            variances[j] = (resp[:, j] @ (x - means[j]) ** 2) / nk[j] + 1e-6
    return weights, means, variances, resp


def gmm_posterior(x: np.ndarray, weights, means, variances) -> np.ndarray:
    logp = np.column_stack([
        np.log(weights[j]) - 0.5 * np.sum(
            np.log(2 * np.pi * variances[j])
            + (x - means[j]) ** 2 / variances[j], axis=1)
        for j in range(len(weights))])
    logp -= logp.max(axis=1, keepdims=True)
    resp = np.exp(logp)
    return resp / resp.sum(axis=1, keepdims=True)


def ml_regime_bl(prices: pd.DataFrame, rets: pd.DataFrame, date: pd.Timestamp,
                 prev_w: np.ndarray | None, k: int = 3,
                 blend_cov: bool = True, anchor_lambda: float = 0.0,
                 return_details: bool = False):
    """Black-Litterman views with regime-conditioned covariance/confidence.

    The GMM is fitted on feature rows up to the rebalance date only. The
    stress regime is the component with the highest equity-volatility mean.
    Its posterior probability (a) blends the 5y covariance with the covariance
    of past stress weeks inside the 5y window and (b) inflates view
    uncertainty Omega, so momentum views are trusted less in stress.
    """
    feats = regime_features(prices.loc[:date])
    x = feats.values
    mu_x, sd_x = x.mean(axis=0), x.std(axis=0) + 1e-9
    xz = (x - mu_x) / sd_x
    weights, means, variances, resp = fit_gmm(xz, k=k)
    stress = int(np.argmax(means[:, 0]))
    p_stress = float(resp[-1, stress])

    hist = rets.loc[:date].iloc[-COV_WINDOW:]
    cov = bt.estimate_cov(hist)
    if blend_cov and p_stress > 0.01:
        stress_dates = feats.index[resp[:, stress] > 0.5]
        stress_rets = hist.loc[hist.index.intersection(stress_dates)]
        if len(stress_rets) >= 26:
            cov_stress = bt.estimate_cov(stress_rets)
            cov = (1 - p_stress) * cov + p_stress * cov_stress
    omega_scale = 1.0 + 2.0 * p_stress
    w = black_litterman(cov, prices.loc[:date], prev_w,
                        omega_scale=omega_scale, anchor_lambda=anchor_lambda)
    if not return_details:
        return w, p_stress
    # Label regimes by equity-volatility mean, calm -> stress.
    order = np.argsort(means[:, 0])
    labels = (["calm", "normal", "stress"] if k == 3
              else [f"regime_{i + 1}" for i in range(k)])
    regime_probs = {labels[i]: float(resp[-1, order[i]]) for i in range(k)}
    details = {
        "cov": cov,
        "omega_scale": float(omega_scale),
        "regime_probabilities": regime_probs,
        "regime_features_latest": {
            name: float(feats.iloc[-1][name]) for name in feats.columns},
        "views": view_details(prices.loc[:date], cov,
                              omega_scale=omega_scale),
        "anchor_lambda": float(anchor_lambda),
    }
    return w, p_stress, details


def extra_metrics(res: dict, targets: dict, prices_oos: pd.DataFrame) -> dict:
    twr = res["twr_weekly"]
    rf = prices_oos["XEON"].pct_change().reindex(twr.index)
    excess = twr - rf
    downside = np.sqrt(np.mean(np.minimum(excess, 0) ** 2)) * np.sqrt(52)
    sortino = float(excess.mean() * 52 / downside) if downside > 0 else np.nan
    tw = pd.DataFrame(targets, index=BLOCKS).T
    years = {}
    for year, seg in twr.groupby(twr.index.year):
        years[str(year)] = float((1 + seg).prod() - 1)
    return {
        "sortino_vs_xeon": sortino,
        "mean_abs_weight_change": float(tw.diff().abs().sum(axis=1).mean()),
        "alloc_mean": tw.mean().to_dict(),
        "alloc_min": tw.min().to_dict(),
        "alloc_max": tw.max().to_dict(),
        "equity_mean": float(tw[["SWDA", "EIMI"]].sum(axis=1).mean()),
        "calendar_year_returns": years,
        "stress": bt.stress_returns(twr),
    }


def main():
    prices = pd.read_csv(RESULTS / "weekly_prices_proxy.csv",
                         index_col=0, parse_dates=True)[BLOCKS].dropna()
    rets = prices.pct_change().dropna()
    qdates = prices.groupby([prices.index.year, prices.index.quarter]).apply(
        lambda g: g.index.max()).tolist()
    oos_start = [d for d in qdates if len(rets.loc[:d]) >= COV_WINDOW][0]
    eval_dates = [d for d in qdates if d >= oos_start]
    prices_oos = prices.loc[oos_start:]
    print("OOS:", oos_start.date(), "->", prices_oos.index.max().date(),
          "| rebalance dates:", len(eval_dates))

    def cov_at(date, window=COV_WINDOW):
        hist = rets.loc[:date].iloc[-window:]
        assert len(hist) == window and hist.index.max() <= date
        return bt.estimate_cov(hist)

    # Target-weight generators. Each takes (date, prev_w) -> weights.
    generators = {
        "static": lambda d, prev: STATIC_W.copy(),
        "minvar_3y": lambda d, prev: bt.target_weights(cov_at(d, 156), prev),
        "minvar_5y": lambda d, prev: bt.target_weights(cov_at(d, 260), prev),
        "risk_parity": lambda d, prev: risk_parity(cov_at(d)),
        "hrp": lambda d, prev: hrp_weights(cov_at(d)),
        "target_vol_7p5": lambda d, prev: target_vol_weights(cov_at(d)),
        "bl_no_views": lambda d, prev: black_litterman(cov_at(d), None, prev),
        "bl_views": lambda d, prev: black_litterman(
            cov_at(d), prices.loc[:d], prev),
        "ml_regime_bl": lambda d, prev: ml_regime_bl(prices, rets, d, prev)[0],
    }
    # Sensitivity / ablation variants (reported separately, not selected on).
    sensitivity_generators = {
        "bl_views_omega_half": lambda d, prev: black_litterman(
            cov_at(d), prices.loc[:d], prev, omega_scale=0.5),
        "bl_views_omega_double": lambda d, prev: black_litterman(
            cov_at(d), prices.loc[:d], prev, omega_scale=2.0),
        "bl_views_mom_13w": lambda d, prev: black_litterman(
            cov_at(d), prices.loc[:d], prev, mom_weeks=13),
        "bl_views_mom_52w": lambda d, prev: black_litterman(
            cov_at(d), prices.loc[:d], prev, mom_weeks=52),
        "bl_views_cov_3y": lambda d, prev: black_litterman(
            cov_at(d, 156), prices.loc[:d], prev),
        "target_vol_6": lambda d, prev: target_vol_weights(cov_at(d), 0.06),
        "target_vol_9": lambda d, prev: target_vol_weights(cov_at(d), 0.09),
        "risk_parity_equal": lambda d, prev: risk_parity(
            cov_at(d), np.full(len(BLOCKS), 1.0 / len(BLOCKS))),
        "ml_regime_bl_k2": lambda d, prev: ml_regime_bl(
            prices, rets, d, prev, k=2)[0],
        "bl_views_anchor_penalty": lambda d, prev: black_litterman(
            cov_at(d), prices.loc[:d], prev, anchor_lambda=0.01),
        "ml_regime_bl_no_cov_blend": lambda d, prev: ml_regime_bl(
            prices, rets, d, prev, blend_cov=False)[0],
    }

    def run(gen_map):
        out = {}
        for label, gen in gen_map.items():
            targets, prev = {}, None
            for d in eval_dates:
                w = gen(d, prev)
                targets[d] = w
                prev = w
            res = bt.simulate(prices_oos, targets)
            res.update(extra_metrics(res, targets, prices_oos))
            res["targets"] = targets
            out[label] = res
            print(f"{label:28s} ret {res['ann_return_twr']:.2%} "
                  f"vol {res['ann_vol']:.2%} sharpe {res['sharpe_vs_xeon']:.2f} "
                  f"maxDD {res['max_drawdown']:.2%} "
                  f"final index {res['final_value_index']:.1f} "
                  f"cost share {res['total_cost_share_of_contributed']:.2%}")
        return out

    results = run(generators)
    print("\nSensitivity variants:")
    sensitivity = run(sensitivity_generators)

    # Stress-regime probability path for the ML variant (diagnostic).
    stress_path = {}
    for d in eval_dates:
        _, p = ml_regime_bl(prices, rets, d, None)
        stress_path[str(d.date())] = p

    def row(label, res):
        return {
            "strategy": label,
            "ann_return_twr": res["ann_return_twr"], "ann_vol": res["ann_vol"],
            "sharpe_vs_xeon": res["sharpe_vs_xeon"],
            "sortino_vs_xeon": res["sortino_vs_xeon"],
            "max_drawdown": res["max_drawdown"],
            "final_value_index": res["final_value_index"],
            "total_cost_share_of_contributed":
                res["total_cost_share_of_contributed"],
            "n_orders": res["n_orders"],
            "oneway_turnover_per_year": res["oneway_turnover_per_year"],
            "mean_abs_weight_change": res["mean_abs_weight_change"],
            "equity_mean": res["equity_mean"],
        }

    pd.DataFrame([row(k, v) for k, v in results.items()]).to_csv(
        RESULTS / "model_comparison_metrics.csv", index=False)
    pd.DataFrame([row(k, v) for k, v in sensitivity.items()]).to_csv(
        RESULTS / "model_comparison_sensitivity.csv", index=False)
    for label, res in results.items():
        pd.DataFrame(res["targets"], index=BLOCKS).T.to_csv(
            RESULTS / f"model_comparison_targets_{label}.csv")

    summary = {
        "oos_start": str(oos_start.date()),
        "oos_end": str(prices_oos.index.max().date()),
        "assumptions": {
            "normalisation": "one monthly contribution = 1 abstract unit; "
                             "initial capital = 20 units; percentages/indices only",
            "order_cost": "variable 0.24% of trade value plus fixed components "
                          "equal to 4.33% of one monthly contribution at the "
                          "minimum (hypothesis, to verify)",
            "cov_window_weeks": COV_WINDOW, "delta": DELTA, "tau": TAU,
            "target_vol": TARGET_VOL, "mom_weeks": MOM_WEEKS,
            "view_cap_annual": VIEW_CAP_ANNUAL, "view_gain": VIEW_GAIN,
            "risk_budgets": dict(zip(BLOCKS, RISK_BUDGETS)),
            "static_weights": dict(zip(BLOCKS, STATIC_W)),
            "bounds": dict(zip(BLOCKS, BOUNDS)),
        },
        "results": {k: {kk: vv for kk, vv in v.items()
                        if kk not in ("wealth_units", "twr_weekly", "nav", "flows",
                                      "targets")}
                    for k, v in results.items()},
        "sensitivity": {k: {kk: vv for kk, vv in v.items()
                            if kk not in ("wealth_units", "twr_weekly", "nav", "flows",
                                          "targets")}
                        for k, v in sensitivity.items()},
        "ml_stress_probability_by_rebalance": stress_path,
    }
    (RESULTS / "model_comparison_results.json").write_text(
        json.dumps(summary, indent=2, default=float))
    print("\nWrote results/model_comparison_*")


if __name__ == "__main__":
    main()
