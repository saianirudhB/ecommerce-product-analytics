"""Generate the portfolio charts (PNGs) from the analytics layer.

WHAT : reads the analytics.* views and writes a handful of clean PNG charts to
       analytics/figures/, used in the README and the dashboard spec.
WHY  : a reviewer should see the findings, not just the code that made them.

Run:  python src/charts.py   (needs `python src/metrics.py` to have run first)
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no display needed
import matplotlib.dates  # noqa: E402
import matplotlib.pyplot as plt
import pandas as pd

from db import get_engine

FIG_DIR = Path(__file__).resolve().parents[1] / "analytics" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

# a restrained, consistent style
plt.rcParams.update({
    "figure.dpi": 120,
    "savefig.dpi": 120,
    "font.size": 10,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "axes.axisbelow": True,
})
INK = "#1f2a37"
ACCENT = "#2E6F9E"
MUTE = "#8CA0B3"


def _save(fig, name: str) -> None:
    for ax in fig.axes:
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    path = FIG_DIR / name
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    print(f"  wrote {path.relative_to(Path.cwd())}")


def funnel(eng) -> None:
    d = pd.read_sql("SELECT * FROM analytics.funnel_metrics ORDER BY stage_no", eng)
    fig, ax = plt.subplots(figsize=(7, 3.6))
    bars = ax.barh(d["stage"][::-1], d["users"][::-1] / 1e6, color=[MUTE, MUTE, ACCENT][::-1])
    ax.set_xlabel("Users (millions)")
    ax.set_title("User conversion funnel — October 2019", loc="left", weight="bold")
    for b, u, p in zip(bars, d["users"][::-1], d["pct_of_top"][::-1]):
        ax.text(b.get_width(), b.get_y() + b.get_height() / 2,
                f"  {u/1e6:.2f}M  ({p:.1f}% of viewers)", va="center")
    ax.margins(x=0.18)
    fig.text(0.01, -0.02, "Note: cart events are under-recorded in this dataset; read view→purchase as the reliable rate.",
             fontsize=7.5, color=MUTE)
    _save(fig, "funnel.png")


def category_conversion(eng) -> None:
    d = pd.read_sql(
        "SELECT category_code, view_to_purchase_pct, viewers FROM analytics.product_metrics "
        "WHERE category_code <> '(uncategorised)' AND viewers >= 5000 "
        "ORDER BY view_to_purchase_pct DESC LIMIT 12", eng)
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.barh(d["category_code"][::-1], d["view_to_purchase_pct"][::-1], color=ACCENT)
    ax.set_xlabel("View → purchase conversion (%)")
    ax.set_title("Top categories by conversion (≥5,000 viewers)", loc="left", weight="bold")
    for i, v in enumerate(d["view_to_purchase_pct"][::-1]):
        ax.text(v, i, f"  {v:.1f}%", va="center")
    ax.margins(x=0.12)
    fig.text(0.01, -0.02, "Observational: category differences reflect shopper intent and product mix, not a lever.",
             fontsize=7.5, color=MUTE)
    _save(fig, "category_conversion.png")


def segment_value(eng) -> None:
    d = pd.read_sql("SELECT * FROM analytics.customer_segments", eng)
    order = ["browser", "one_time", "occasional", "frequent"]
    d = d.set_index("segment").loc[order].reset_index()
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(8.5, 3.6))
    a1.bar(d["segment"], d["pct_users"], color=MUTE)
    a1.set_title("Share of users (%)", loc="left", weight="bold")
    for i, v in enumerate(d["pct_users"]):
        a1.text(i, v, f"{v:.1f}%", ha="center", va="bottom")
    a2.bar(d["segment"], d["pct_revenue"], color=ACCENT)
    a2.set_title("Share of revenue (%)", loc="left", weight="bold")
    for i, v in enumerate(d["pct_revenue"]):
        a2.text(i, v, f"{v:.1f}%", ha="center", va="bottom")
    for ax in (a1, a2):
        ax.tick_params(axis="x", rotation=20)
    fig.suptitle("88% of users never buy; frequent buyers (<1%) are a third of revenue",
                 x=0.01, ha="left", weight="bold")
    _save(fig, "segment_value.png")


def price_conversion(eng) -> None:
    d = pd.read_sql("SELECT * FROM analytics.price_conversion ORDER BY price_band", eng)
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    ax.bar(d["price_band"], d["view_to_purchase_pct"], color=ACCENT)
    ax.set_ylabel("View → purchase (%)")
    ax.set_title("Price band vs conversion — no clean relationship", loc="left", weight="bold")
    for i, v in enumerate(d["view_to_purchase_pct"]):
        ax.text(i, v, f"{v:.2f}%", ha="center", va="bottom")
    ax.tick_params(axis="x", rotation=20)
    _save(fig, "price_conversion.png")


def daily_trend(eng) -> None:
    d = pd.read_sql("SELECT * FROM analytics.daily_trend ORDER BY day", eng)
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.plot(pd.to_datetime(d["day"]), d["view_to_purchase_pct"], marker="o", ms=3, color=ACCENT)
    ax.set_ylim(0, max(d["view_to_purchase_pct"]) * 1.25)
    ax.set_ylabel("Same-day view → purchase (%)")
    ax.set_title("Daily conversion is stable all month (7.4–9.6%)", loc="left", weight="bold")
    ax.xaxis.set_major_locator(matplotlib.dates.DayLocator(interval=5))
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
    _save(fig, "daily_trend.png")


def ab_test() -> None:
    import numpy as np
    p = Path(__file__).resolve().parents[1] / "analytics" / "exports" / "ab_test_results.csv"
    d = pd.read_csv(p).set_index("scenario")

    fig, axes = plt.subplots(1, 2, figsize=(9, 4), sharey=True)
    panels = [("example_powered_draw", "One powered test\n(~61k / arm, seed 42)"),
              ("full_population", "Full population\n(~4.6M / arm)")]
    for ax, (key, title) in zip(axes, panels):
        r = d.loc[key]
        rates = [r["rate_control"] * 100, r["rate_treatment"] * 100]
        se = [np.sqrt(x/100 * (1 - x/100) / n) * 100 * 1.96
              for x, n in zip(rates, [r["n_control"], r["n_treatment"]])]
        ax.bar(["Control", "Treatment"], rates, yerr=se, capsize=7, color=[MUTE, ACCENT])
        ax.set_title(title, loc="left", weight="bold", fontsize=10)
        for i, v in enumerate(rates):
            ax.text(i, v + max(se) * 1.4, f"{v:.2f}%", ha="center", fontsize=9)
        sig = "significant" if r["significant_5pct"] else "NOT significant"
        ax.set_xlabel(f"uplift {r['abs_uplift_pp']:+.2f} pp  |  p = {r['p_value']:.3g}\n"
                      f"95% CI [{r['ci95_low_pp']:+.2f}, {r['ci95_high_pp']:+.2f}] pp  ({sig})",
                      fontsize=8)
    axes[0].set_ylabel("Session conversion (%)")
    axes[0].set_ylim(0, max(d.loc['full_population', ['rate_control', 'rate_treatment']]) * 100 * 1.4)
    ep = d["empirical_power_pct"].iloc[0]
    mu = d["mean_abs_uplift_pp_over_reps"].iloc[0]
    fig.suptitle("Simulated checkout A/B test — same +6% effect, different certainty",
                 x=0.01, ha="left", weight="bold")
    fig.text(0.01, -0.02,
             f"Simulation (seed 42). Empirical power over {int(d['power_reps'].iloc[0])} runs = {ep:.0f}% "
             f"(designed 80%); mean observed uplift {mu:+.2f} pp. One run can miss significance; "
             f"the effect and CI matter more than the label.", fontsize=7.5, color=INK)
    _save(fig, "ab_test.png")


def main() -> None:
    eng = get_engine()
    print("Generating charts ...")
    funnel(eng)
    category_conversion(eng)
    segment_value(eng)
    price_conversion(eng)
    daily_trend(eng)
    ab_test()
    print("done ->", FIG_DIR)


if __name__ == "__main__":
    main()
