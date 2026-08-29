# Methodology & Metric Definitions

Every number in this project is computed from the raw REES46 October 2019
event data (42,448,764 rows). This document fixes what each metric *means* so
the SQL, the notebook and the dashboard all agree.

---

## 1. The four kinds of claim in this project

| Type | What it means | Example here | Can we claim cause? |
|---|---|---|---|
| **Descriptive** | Summarising what is in the data | "96.1% of events are product views" | n/a |
| **Observational** | Comparing groups that were *not* randomly assigned | "smartphones convert at 12.3% vs 1.7% for sub-10 products" | **No** — the shoppers, intent and product mix differ |
| **Simulated experiment** | A randomised test we generate ourselves with a fixed seed | the checkout A/B test | Cause *within the simulation only* — it demonstrates method, not a real product effect |
| **Causal inference** | Estimating a real effect from observational data with explicit assumptions | *not attempted here* | Only with strong, stated assumptions (we don't) |

Wherever the README or SQL says "X is associated with Y", read it as
observational. We never say an observational difference would survive an
intervention.

---

## 2. Grain and units

- **Event**: one row. `event_type ∈ {view, cart, purchase}` (Oct 2019 has no
  `remove_from_cart`).
- **User**: a distinct `user_id`. Persistent across sessions within the month.
- **Session**: a distinct `user_session` (UUID). REES46 closes a session after
  a period of inactivity.
- **Period**: October 2019 only. Anything called "repeat" or "retention" means
  *within that month*, not lifetime.

---

## 3. Metric definitions

### Funnel (user-level — the headline)
| Metric | Definition |
|---|---|
| `users_viewed` | distinct `user_id` with ≥1 `view` event |
| `users_carted` | distinct `user_id` with ≥1 `cart` event |
| `users_purchased` | distinct `user_id` with ≥1 `purchase` event |
| **view → cart** | `users_carted / users_viewed` |
| **view → purchase** | `users_purchased / users_viewed` |
| **cart → purchase** | *reported only as a conditional rate* — see the cart caveat |

### Funnel (session-level — stricter, "same visit")
Same as above but the unit is `user_session`. A session "converts" if it
contains ≥1 `purchase`.

### The cart caveat  ⚠️
`cart` events are **under-recorded** in this dataset. **53.5%** of purchased
`(user_id, product_id)` pairs have **no `cart` event at all**. Consequences:

- A naïve "cart → purchase = users_purchased / users_carted" comes out **above
  100%** and is meaningless.
- We therefore **lead with view → purchase**, and where a cart step is needed
  we report a **conditional** rate: *of the 499,096 user-product pairs that
  recorded a cart, **52.0%** went on to purchase that product* (`sql/03`
  section 6). That is a valid number; "cart → purchase" as
  `users_purchased / users_carted` is not.
- The simulated A/B test outcome is defined on **`purchase`**, never on a cart
  step, for the same reason.

### Product / category / brand metrics (observational)
| Metric | Definition |
|---|---|
| `viewers` / `buyers` | distinct users with a view / purchase event **in that category or brand** |
| `view_to_purchase_pct` | `buyers / viewers` within the group |
| `revenue` | `SUM(price)` over `purchase` events in the group |
| `units` | count of `purchase` events in the group |
| low-volume filter | groups with `< 200–1000` viewers are dropped so rates aren't noise |

`price` is the item price recorded on the event. **The source does not state a
currency**; treat values as generic monetary units. `revenue` is
gross purchase-event value — no returns, cancellations or discounts are in the
data.

### Customer metrics
| Metric | Definition |
|---|---|
| `segment` | `browser` (0 purchases) / `one_time` (purchases on 1 day) / `occasional` (2–3 days) / `frequent` (4+ days) |
| `avg_order_value` | `revenue / purchase_events` per user |
| `is_repeat_buyer` | purchased on more than one distinct calendar day |
| revenue concentration | share of total buyer revenue held by the top 1% / 5% / 10% of buyers by revenue |

---

## 4. A/B test methodology (simulated)

**The source data is not a randomised experiment and we do not treat it as
one.** We use it only for a realistic baseline and sample size.

1. **Baseline** — session conversion on sessions with ≥1 view: **6.80%**
   (`sql/06_ab_test_dataset.sql`).
2. **Hypotheses** — H0: treatment rate = control rate. H1: they differ
   (two-sided).
3. **Design decisions, fixed up front** — unit = session; α = 0.05;
   power = 0.80; target minimum detectable effect = **+6% relative**;
   business ("practical") threshold = **+0.30 percentage points**.
4. **Power analysis** — effect size is **Cohen's h** for two proportions;
   `statsmodels` `NormalIndPower` → **≈ 61,400 sessions per arm**.
5. **Simulation** (`src/ab_test.py`, fixed seed = 42) — draw the sample, assign
   control/treatment 50/50 at random, then inject a known **+6% relative**
   effect by converting a fraction of treatment's non-converters
   (`flip_prob = (p1 − p0)/(1 − p0)`). The session read is `ORDER BY
   session_id` so the random draw sees the same rows every run — the result is
   byte-for-byte reproducible.
6. **Empirical power** — the whole experiment is repeated on 400 fresh random
   draws; the share reaching p < 0.05 is the *measured* power and should land
   near the 0.80 we designed for. This is what makes a single non-significant
   run interpretable as ordinary sampling variation rather than a broken test.
7. **Analysis** —
   - **Two-proportion z-test** (primary). *Why not a t-test?* The outcome is
     binary; its variance `p(1−p)` is fixed by the mean, so there is no
     separate variance to estimate and the Normal approximation for
     proportions applies. A t-test assumes a continuous outcome with unknown
     variance — wrong model.
   - **Chi-square test of independence** on the 2×2 table — equivalent here,
     reported as a cross-check.
   - **Fisher's exact test** — computed on the powered sample; it is the
     correct test when cell counts are small. Skipped on the full-population
     run (millions of rows — the z-test is effectively exact and Fisher is
     computationally pointless there).
   - **95% CI for the absolute difference** — Newcombe method
     (`confint_proportions_2indep`).
8. **Decision rule** — judge the effect against the **+0.30 pp** practical
   threshold using the point estimate and the 95% CI, not the p-value alone.
   A single powered test whose CI straddles the threshold is **borderline**,
   not a "no".

### Results (seed = 42)

| Run | n / arm | abs. uplift | p-value | 95% CI (pp) | stat. sig? |
|---|---|---|---|---|---|
| One powered test | ~61k | +0.27 pp | 0.060 | [−0.01, +0.56] | no |
| Full population | ~4.6M | +0.42 pp | 1.5×10⁻¹³⁹ | [+0.39, +0.46] | yes |
| 400-run average | ~61k | +0.40 pp | median 0.006 | – | **78.5% of runs** |

The injected effect is ~+0.41 pp; the 400-run mean (+0.40 pp) recovers it, and
empirical power (78.5%) matches the design (80%). The seed-42 single run is one
of the ~21% that miss significance — which is exactly why we decide on the
effect size and CI, not one p-value.

### Statistical vs practical significance
More data shrinks the p-value and the CI; it does **not** enlarge the effect
(the same effect goes from p ≈ 0.06 at ~61k/arm to p ≈ 10⁻¹³⁹ at ~4.6M/arm).
"Significant" answers *"are we sure it's not zero?"* — not *"is it big enough
to act on?"*

### Limitations of the simulation
- The effect is injected, not measured — this shows *method*, not a product result.
- One month, one store, one region. No novelty effect, seasonality, weekly
  cycles beyond what's in October, or network effects.
- No guardrail metrics (AOV, returns, page latency), no multiple-testing
  correction, no sequential-testing correction.
- Session conversion ignores cross-device and logged-out journeys.

---

## 5. Known data-quality issues (from `sql/01_data_quality.sql`)

| Issue | Size (Oct 2019) | How we handle it |
|---|---|---|
| `category_code` missing | 31.8% of rows | grouped as `(uncategorised)`; excluded from category-rate tables |
| `brand` missing | 14.4% of rows | excluded from brand tables |
| exact duplicate event rows | ~18,100 groups | left in raw `events`; noted — immaterial at 42M scale |
| `price = 0` | 68,673 rows | kept; excluded from price-band analysis (`price > 0`) |
| `user_session` null | 2 rows | excluded from session-level analysis |
| purchase with no prior view | 0.07% of pairs | acceptable (deep links); not treated as an error |
| `cart` under-recording | 53.5% of purchases | **see the cart caveat above** |
