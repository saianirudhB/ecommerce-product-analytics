# Power BI Dashboard — build spec

Audience: **a Product Manager**, not a data scientist. Every page answers a
question in one glance; statistics are explained in plain language.

Data source: the `analytics.*` views (or `analytics/exports/*.csv`).
See [`../analytics/README.md`](../analytics/README.md) for connection steps.

All figures below are **October 2019, REES46 multi-category store**.

---

## Page 1 — Executive Overview

**Question: how is the store performing and where do shoppers drop out?**

| Visual | Field(s) | Notes |
|---|---|---|
| KPI cards | `kpi_summary`: events, users, sessions, purchase_events, purchase_revenue | filter the tall table by `metric` |
| Conversion card | `kpi_summary` → `view_to_purchase_pct` | **11.5%** (user-level) |
| Funnel chart | `funnel_metrics`: `stage`, `users` | Viewed 3.02M → Cart 0.34M → Purchased 0.35M |
| Drop-off callout | `funnel_metrics` → `drop_off_pct` at stage "Added to cart" | **88.8%** of viewers never record a cart |
| Line chart | `daily_trend`: `day` vs `view_to_purchase_pct` | same-day conversion sits in a 7.4–9.6% band all month — no trend or anomaly |
| Text box — "Key findings" | static | 3 bullets, see README |

> **Caption to include on the funnel:** "`cart` events are under-recorded in
> this dataset, so the cart bar understates true add-to-cart behaviour. Read
> **view → purchase** as the reliable conversion metric."

---

## Page 2 — Product Analytics

**Question: which categories, brands and price points convert and earn?**

| Visual | Field(s) | Notes |
|---|---|---|
| Bar — category conversion | `product_metrics`: `category_code` vs `view_to_purchase_pct` (top 15) | electronics.smartphone **12.3%**, appliances.iron ~9.9%, headphones 8.8% |
| Bar — category revenue | `product_metrics`: `category_l1` vs `revenue` | electronics dominates revenue |
| Table — top brands | `brand_metrics`: brand, viewers, buyers, `view_to_purchase_pct`, revenue | sortable |
| Column — price vs conversion | `price_conversion`: `price_band` vs `view_to_purchase_pct` | 1.7% → 2.7%, **no clean monotonic pattern** — see caption |
| Donut — revenue by segment | `customer_segments`: `segment` vs `revenue` | one_time 37%, frequent 33%, occasional 29% |
| KPI — repeat-buyer share | static / `customer_segments` | **26%** of buyers purchased on >1 day |

> **Caption on the price chart:** "Observational, not causal. Higher-priced
> bands converting slightly better mostly reflects category mix (smartphones),
> not a pricing lever. Changing a price would not necessarily move conversion."

---

## Page 3 — A/B Experiment (simulated)

**Question: should we ship the new checkout experience?**

Banner at the top: **"SIMULATED experiment — demonstrates methodology.
The source data was not a randomised test. Fixed seed = 42."**

| Visual | Field(s) (`ab_test_results.csv`) | Notes |
|---|---|---|
| Two KPI cards | `rate_control`, `rate_treatment` (scenario = `full_population`) | 6.79% vs 7.22% |
| Uplift cards | `abs_uplift_pp`, `rel_uplift_pct` (`full_population`) | **+0.42 pp**, **+6.2%** relative (400-run mean +0.40 pp) |
| Error-bar / dumbbell | `rate_*` with `ci95_low_pp` / `ci95_high_pp`, both scenarios | full-pop CI **[+0.39, +0.46] pp**; one powered test **[−0.01, +0.56] pp** |
| Power card | `empirical_power_pct` | **78.5%** of 400 simulated runs reach p < 0.05 (design 80%) |
| Decision box | static | "Effect ~+0.40 pp clears the +0.30 pp threshold on the point estimate and full-population CI; a single 2-week test is borderline → **staged, monitored rollout**." |
| Comparison table | both scenarios | one powered test (p ≈ 0.06) vs full population (p ≈ 10⁻¹³⁹) — same effect, different certainty |
| Limitations list | static | pull from `docs/methodology.md` §4 |

> **The teaching point, on the page:** "Statistical significance = *are we sure
> the effect isn't zero?* Business significance = *is it big enough to act on?*
> They are different questions."

---

## Colours & style
- Neutral greys for context, one accent (blue) for the "current" / treatment bar.
- No 3-D, no dual axes, no red/green as the only signal (accessibility).
- Every stats visual has a one-sentence plain-language caption.
