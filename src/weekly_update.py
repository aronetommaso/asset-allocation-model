#!/usr/bin/env python3
"""
Weekly allocation update for the dashboard (educational research, not advice).

Computes the current target weights of the chosen architecture -- strategic
moderate anchor, bounded Black-Litterman tilts (quadratic deviation penalty
versus the anchor), and a Gaussian-mixture regime overlay that conditions
the covariance and the view confidence -- plus HRP and risk-parity diagnostic
challengers. The model code is imported from model_comparison.py / backtest.py
so the weekly update can never silently diverge from the backtested logic.

Outputs (machine-readable, for the future dashboard):
  results/weekly_allocations.json         latest snapshot
  results/weekly_allocations_history.csv  one row per data date, idempotent

Data: justETF performance-chart endpoint (base-currency total-return
values, dividends reinvested), cached under data/ (git-ignored).

Privacy: committed outputs are percentage-only. Contributions and cash are
handled in abstract normalised units (one monthly contribution = 1 unit)
and only shares/percentages are written to public outputs. Real currency
amounts, if ever used locally, must never be written to committed files. With --offline the committed
weekly price files are used instead and the effective data date is declared
in every output. Online runs fail loudly if the download fails or the latest
observation is stale: old data is never presented as new.

Trading guidance follows the assumed broker cost schedule (hypothesis, to
verify): accumulate monthly contributions as cash and trade roughly once a
quarter, in a single order, into the most underweight block.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest as bt  # noqa: E402
import model_comparison as mc  # noqa: E402

BASE = Path(__file__).resolve().parents[1]  # repository root
RESULTS = BASE / "results"
BLOCKS = bt.BLOCKS
MODEL_NAME = "anchored_black_litterman_ml_regime"
MODEL_VERSION = "1.0"
# A single order is flagged as uneconomical when the estimated commission
# exceeds this share of the trade value.
MAX_ECONOMICAL_COST_SHARE = 0.02
HISTORY_FILE = "weekly_allocations_history.csv"
SNAPSHOT_FILE = "weekly_allocations.json"

log = logging.getLogger("weekly_update")


class DataError(RuntimeError):
    """Raised when price data is missing, stale, or unusable."""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Compute this week's target allocations and write "
                    "dashboard-ready JSON/CSV outputs.")
    p.add_argument("--as-of", type=date.fromisoformat, default=None,
                   metavar="YYYY-MM-DD",
                   help="use data up to this date (default: today)")
    p.add_argument("--dry-run", action="store_true",
                   help="compute and print the snapshot, write no outputs")
    p.add_argument("--offline", action="store_true",
                   help="no network: use the committed weekly price files "
                        "in results/ and declare their effective data date")
    p.add_argument("--monthly-contribution-units", type=float, default=1.0,
                   help="monthly contribution in abstract normalised units "
                        "(default: 1 unit; never a currency amount)")
    p.add_argument("--accumulated-cash-units", type=float, default=None,
                   help="accumulated cash in normalised units available for "
                        "the next quarterly purchase "
                        "(default: 3 monthly contributions)")
    p.add_argument("--current-holdings", type=Path, default=None,
                   metavar="CSV",
                   help="optional local CSV with columns ticker,weight (portfolio shares, preferred) or ticker,value_units; only shares are written to public outputs, "
                        "(block tickers such as SWDA); without it the "
                        "purchase guidance is based on target weights only")
    p.add_argument("--output-dir", type=Path, default=RESULTS,
                   help="directory for the JSON/CSV outputs "
                        "(default: results/)")
    p.add_argument("--max-staleness-days", type=int, default=10,
                   help="online runs fail if the latest observation is "
                        "older than this many days before --as-of "
                        "(default: 10)")
    return p.parse_args(argv)


def load_prices_online(as_of: date) -> tuple[pd.DataFrame, dict]:
    """Download (or reuse the local cache of) current-universe weekly prices."""
    date_from = (as_of - timedelta(days=365 * 8)).isoformat()
    try:
        prices = bt.weekly_prices(bt.CURRENT_SERIES, date_from,
                                  as_of.isoformat())
    except Exception as exc:  # network, HTTP, empty series, ...
        raise DataError(f"price download failed: {exc}") from exc
    meta = {
        "source": "justETF performance-chart endpoint, base-currency "
                  "total-return values, "
                  "dividends reinvested",
        "mode": "online",
        "series": dict(bt.CURRENT_SERIES),
        "requested_from": date_from,
        "requested_to": as_of.isoformat(),
    }
    return prices, meta


def load_prices_offline(as_of: date) -> tuple[pd.DataFrame, dict]:
    """Committed weekly prices; current universe preferred, proxy as fallback."""
    for fname, note in [
        ("weekly_prices_current.csv", "current investable universe"),
        ("weekly_prices_proxy.csv", "long-history proxy series"),
    ]:
        path = RESULTS / fname
        if path.exists():
            prices = pd.read_csv(path, index_col=0, parse_dates=True)
            meta = {
                "source": f"committed file results/{fname} ({note}); "
                          "rebased total-return index series",
                "mode": "offline",
                "series": dict(bt.CURRENT_SERIES),
            }
            return prices, meta
    raise DataError("offline mode: no committed weekly price file found "
                    "in results/")


def prepare_prices(prices: pd.DataFrame, as_of: date,
                   max_staleness_days: int, online: bool) -> pd.DataFrame:
    prices = prices[BLOCKS].sort_index()
    prices = prices.loc[prices.index <= pd.Timestamp(as_of)]
    prices = prices.dropna()
    if prices.empty:
        raise DataError(f"no complete price observations on or before {as_of}")
    data_date = prices.index.max().date()
    staleness = (as_of - data_date).days
    if staleness > max_staleness_days:
        msg = (f"latest observation is {data_date}, {staleness} days before "
               f"the requested as-of date {as_of}")
        if online:
            raise DataError(msg + "; refusing to present stale data as new")
        log.warning("%s; proceeding offline with the declared data date", msg)
    needed = mc.COV_WINDOW + mc.MOM_WEEKS + 1
    if len(prices) < needed:
        raise DataError(
            f"only {len(prices)} complete weekly observations up to "
            f"{data_date}; the model needs at least {needed} "
            f"({mc.COV_WINDOW} covariance window + momentum lookback)")
    if (prices <= 0).any().any():
        raise DataError("non-positive prices in the input series")
    return prices


def validate_weights(w: np.ndarray, label: str) -> None:
    tol = 1e-6
    if abs(w.sum() - 1.0) > 1e-6:
        raise DataError(f"{label} weights sum to {w.sum():.8f}, not 1")
    for block, weight, (lo, hi) in zip(BLOCKS, w, bt.BOUNDS):
        if weight < lo - tol or weight > hi + tol:
            raise DataError(f"{label} weight for {block} is {weight:.4f}, "
                            f"outside bounds [{lo}, {hi}]")
    equity = float(w[bt.EQUITY].sum())
    if equity > 0.60 + tol:
        raise DataError(f"{label} equity weight {equity:.4f} exceeds 60%")
    if float(w[[2, 3, 7]].sum()) < 0.25 - tol:
        raise DataError(f"{label} defensive block below the 25% floor")
    if float(w[[5, 6]].sum()) > 0.20 + tol:
        raise DataError(f"{label} gold+commodities above the 20% cap")


def previous_weights(output_dir: Path, data_date: date) -> np.ndarray | None:
    """Last snapshot's weights, used only for the turnover penalty."""
    path = output_dir / SNAPSHOT_FILE
    if not path.exists():
        return None
    try:
        snap = json.loads(path.read_text())
        if date.fromisoformat(snap["data_date"]) >= data_date:
            return None
        return np.array([snap["target_weights"][b] for b in BLOCKS])
    except Exception as exc:  # corrupt snapshot must not break the update
        log.warning("ignoring unreadable previous snapshot: %s", exc)
        return None


def load_holdings(path: Path) -> dict[str, float]:
    """Load local holdings as portfolio shares (never published as amounts).

    Accepts ticker,weight (shares) or ticker,value_units (abstract units).
    The returned mapping is normalised to shares summing to one.
    """
    df = pd.read_csv(path)
    cols = {c.strip().lower(): c for c in df.columns}
    ticker_col = cols.get("ticker") or cols.get("block")
    value_col = cols.get("weight") or cols.get("value_units") or cols.get("value")
    if ticker_col is None or value_col is None:
        raise DataError("holdings CSV needs columns ticker,weight "
                        "(or ticker,value_units)")
    holdings = {b: 0.0 for b in BLOCKS}
    for _, row in df.iterrows():
        ticker = str(row[ticker_col]).strip().upper()
        if ticker not in holdings:
            raise DataError(f"unknown ticker in holdings CSV: {ticker}")
        holdings[ticker] += float(row[value_col])
    if any(v < 0 for v in holdings.values()):
        raise DataError("holdings values must be non-negative")
    total = sum(holdings.values())
    if total <= 0:
        raise DataError("holdings must sum to a positive total")
    return {b: v / total for b, v in holdings.items()}


def next_quarter_start(as_of: date) -> date:
    quarter = (as_of.month - 1) // 3
    if quarter == 3:
        return date(as_of.year + 1, 1, 1)
    return date(as_of.year, quarter * 3 + 4, 1)


def trading_guidance(weights: np.ndarray, contribution_units: float,
                     accumulated_cash_units: float, as_of: date,
                     holdings_shares: dict[str, float] | None) -> dict:
    """Quarterly single-order guidance, percentage-only public output.

    Inputs are abstract normalised units (one monthly contribution = 1).
    Only shares and percentages are returned, so the committed snapshot
    never reveals currency amounts.
    """
    commission_units = bt.order_cost(accumulated_cash_units)
    cost_share = (commission_units / accumulated_cash_units
                  if accumulated_cash_units else 1.0)
    economical = cost_share <= MAX_ECONOMICAL_COST_SHARE
    contributions_accumulated = (accumulated_cash_units / contribution_units
                                 if contribution_units else None)
    guidance = {
        "cadence": "accumulate monthly contributions as cash; trade about "
                   "once per quarter in a single order",
        "contributions_accumulated": round(contributions_accumulated, 4)
        if contributions_accumulated is not None else None,
        "accumulated_cash_share_of_trade_budget": 1.0,
        "next_quarter_start": next_quarter_start(as_of).isoformat(),
        "commission_share_of_trade": round(cost_share, 6),
        "suggested_purchase_share_of_accumulated_cash": round(
            max(1.0 - cost_share, 0.0), 6),
        "economical": economical,
        "cost_schedule_assumption": "variable 0.24% of trade value plus "
                                    "fixed components equal to 4.33% of one "
                                    "monthly contribution at the minimum "
                                    "(hypothesis, to verify with the broker)",
        "privacy_note": "percentage-only guidance; real currency amounts "
                        "stay local and are never written to public outputs",
    }
    if not economical:
        guidance["warning"] = (
            f"estimated commission is {cost_share:.1%} of the trade, above "
            f"the {MAX_ECONOMICAL_COST_SHARE:.0%} economical threshold; "
            "keep accumulating cash instead of trading")
    if holdings_shares is not None:
        underweight_pp = {b: float(weights[i] - holdings_shares[b])
                          for i, b in enumerate(BLOCKS)}
        block = max(underweight_pp, key=underweight_pp.get)
        guidance.update({
            "basis": "current_holdings_shares",
            "current_holdings_share": {b: round(holdings_shares[b], 6)
                                       for b in BLOCKS},
            "underweight_share_by_block": {b: round(v, 6) for b, v in
                                           underweight_pp.items()},
            "suggested_purchase_block": block,
        })
    else:
        tilt = weights - bt.STATIC_W
        block = BLOCKS[int(np.argmax(tilt))]
        guidance.update({
            "basis": "target_weights_only_no_holdings",
            "suggested_purchase_block": block,
            "note": "no current holdings were provided, so the suggested "
                    "block is the largest positive tilt versus the "
                    "strategic anchor; pass --current-holdings for a true "
                    "most-underweight calculation",
        })
    return guidance


def build_snapshot(prices: pd.DataFrame, meta: dict, as_of: date,
                   args: argparse.Namespace) -> dict:
    data_date = prices.index.max()
    rets = prices.pct_change().dropna()
    prev_w = previous_weights(args.output_dir, data_date.date())

    weights, p_stress, details = mc.ml_regime_bl(
        prices, rets, data_date, prev_w,
        anchor_lambda=mc.ANCHOR_LAMBDA, return_details=True)
    cov = details["cov"]
    diagnostics = {
        "hrp": mc.hrp_weights(cov),
        "risk_parity": mc.risk_parity(cov),
    }
    validate_weights(weights, "model")
    for label, w in diagnostics.items():
        validate_weights(w, label)

    holdings = (load_holdings(args.current_holdings)
                if args.current_holdings else None)
    accumulated = (args.accumulated_cash_units
                   if args.accumulated_cash_units is not None
                   else 3.0 * args.monthly_contribution_units)
    if accumulated <= 0:
        raise DataError("accumulated cash must be positive")

    ex_ante_vol = float(np.sqrt(weights @ cov @ weights) * np.sqrt(52))
    snapshot = {
        "model": MODEL_NAME,
        "model_version": MODEL_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "as_of_requested": as_of.isoformat(),
        "data_date": data_date.date().isoformat(),
        "data": meta,
        "target_weights": {b: round(float(w), 6)
                           for b, w in zip(BLOCKS, weights)},
        "anchor_weights": {b: float(w) for b, w in zip(BLOCKS, bt.STATIC_W)},
        "deviation_from_anchor": {
            b: round(float(w - a), 6)
            for b, w, a in zip(BLOCKS, weights, bt.STATIC_W)},
        "equity_weight": round(float(weights[bt.EQUITY].sum()), 6),
        "ex_ante_annual_volatility": round(ex_ante_vol, 6),
        "regime_probabilities": {
            k: round(v, 6)
            for k, v in details["regime_probabilities"].items()},
        "stress_probability": round(float(p_stress), 6),
        "regime_features_latest": {
            k: round(v, 6)
            for k, v in details["regime_features_latest"].items()},
        "views": details["views"],
        "diagnostics": {
            label: {b: round(float(w), 6) for b, w in zip(BLOCKS, w)}
            for label, w in diagnostics.items()},
        "trading_guidance": trading_guidance(
            weights, args.monthly_contribution_units, accumulated, as_of, holdings),
        "parameters": {
            "covariance_window_weeks": mc.COV_WINDOW,
            "ewma_halflife_weeks": bt.EWMA_HALFLIFE_WEEKS,
            "covariance_shrinkage": bt.SHRINKAGE,
            "risk_aversion_delta": mc.DELTA,
            "tau": mc.TAU,
            "anchor_lambda": mc.ANCHOR_LAMBDA,
            "momentum_weeks": mc.MOM_WEEKS,
            "view_cap_annual": mc.VIEW_CAP_ANNUAL,
            "view_gain": mc.VIEW_GAIN,
            "omega_scale": details["omega_scale"],
            "equity_bounds": [0.30, 0.60],
            "block_bounds": {b: list(bounds)
                             for b, bounds in zip(BLOCKS, bt.BOUNDS)},
        },
        "disclaimer": "Educational modelling research, not personalised "
                      "financial advice or a recommendation to trade.",
    }
    return snapshot


def history_row(snapshot: dict) -> dict:
    row = {
        "data_date": snapshot["data_date"],
        "generated_at": snapshot["generated_at"],
        "model": snapshot["model"],
        "equity_weight": snapshot["equity_weight"],
        "ex_ante_annual_volatility": snapshot["ex_ante_annual_volatility"],
        "stress_probability": snapshot["stress_probability"],
    }
    row.update({f"w_{b}": snapshot["target_weights"][b] for b in BLOCKS})
    for label, weights in snapshot["diagnostics"].items():
        row.update({f"{label}_w_{b}": weights[b] for b in BLOCKS})
    return row


def write_outputs(snapshot: dict, output_dir: Path) -> None:
    """Write snapshot + idempotent history (one row per data date).

    Re-running for the same data date replaces that date's row instead of
    duplicating it; if the weights are unchanged the original generated_at
    is kept, so a no-change rerun leaves both files byte-identical.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    snap_path = output_dir / SNAPSHOT_FILE
    hist_path = output_dir / HISTORY_FILE

    if snap_path.exists():
        try:
            old = json.loads(snap_path.read_text())
            if (old.get("data_date") == snapshot["data_date"]
                    and old.get("target_weights")
                    == snapshot["target_weights"]):
                snapshot["generated_at"] = old["generated_at"]
        except Exception as exc:
            log.warning("ignoring unreadable previous snapshot: %s", exc)

    row = history_row(snapshot)
    if hist_path.exists():
        hist = pd.read_csv(hist_path, dtype={"data_date": str})
        same = hist[hist["data_date"] == row["data_date"]]
        if not same.empty and all(
                abs(float(same.iloc[0][f"w_{b}"]) - row[f"w_{b}"]) < 1e-12
                for b in BLOCKS):
            row["generated_at"] = same.iloc[0]["generated_at"]
            snapshot["generated_at"] = row["generated_at"]
        hist = hist[hist["data_date"] != row["data_date"]]
        hist = pd.concat([hist, pd.DataFrame([row])], ignore_index=True)
    else:
        hist = pd.DataFrame([row])
    hist = hist.sort_values("data_date").reset_index(drop=True)

    snap_path.write_text(json.dumps(snapshot, indent=2) + "\n")
    hist.to_csv(hist_path, index=False)
    log.info("wrote %s and %s (%d history rows)",
             snap_path, hist_path, len(hist))


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="%(levelname)s %(message)s")
    args = parse_args(argv)
    as_of = args.as_of or date.today()
    try:
        if args.offline:
            prices, meta = load_prices_offline(as_of)
        else:
            prices, meta = load_prices_online(as_of)
        prices = prepare_prices(prices, as_of, args.max_staleness_days,
                                online=not args.offline)
        log.info("data: %d weekly observations, %s to %s (%s)",
                 len(prices), prices.index.min().date(),
                 prices.index.max().date(), meta["mode"])
        snapshot = build_snapshot(prices, meta, as_of, args)
    except DataError as exc:
        log.error("weekly update failed: %s", exc)
        return 2
    except Exception as exc:  # optimiser or unexpected failure: fail loudly
        log.error("weekly update failed: %s", exc)
        return 3

    weights = snapshot["target_weights"]
    log.info("target weights for %s: %s", snapshot["data_date"],
             ", ".join(f"{b} {weights[b]:.1%}" for b in BLOCKS))
    log.info("equity %.1f%%, stress probability %.2f, suggested purchase: "
             "%s (commission %.2f%% of trade)",
             snapshot["equity_weight"] * 100,
             snapshot["stress_probability"],
             snapshot["trading_guidance"]["suggested_purchase_block"],
             snapshot["trading_guidance"]["commission_share_of_trade"] * 100)
    if args.dry_run:
        print(json.dumps(snapshot, indent=2))
        log.info("dry run: no output files written")
        return 0
    write_outputs(snapshot, args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
