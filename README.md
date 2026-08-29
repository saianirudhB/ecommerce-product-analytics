# E-commerce Product Analytics & A/B Testing

A portfolio case study in **digital product analytics**: building a conversion
funnel, product and customer metrics, and a **simulated** checkout A/B test
from 42 million real e-commerce events — with SQL, Python and a Power BI-ready
analytics layer.

> **Honesty notes up front**
> - This is a **portfolio / learning project** — a realistic case study, not
>   client work.
> - The dataset is real; the **A/B test is an explicitly labelled simulation**
>   with a fixed random seed. The source data was never a randomised experiment
>   and is never treated as one.
> - Every number in this README is computed from the data by the SQL/Python in
>   this repo — see [`docs/methodology.md`](docs/methodology.md) for each metric
>   definition and the descriptive / observational / simulated / causal split.

---

## Business Problem

An online multi-category retailer wants to know:

1. **Where do shoppers drop out** between discovering a product and buying it?
2. **Which categories, brands and price points** actually convert and earn?
3. **Who are the valuable customers** and how repeatable is their behaviour?
4. **Would a proposed new checkout experience increase conversion** — and how
   would we prove it?

## Dataset

**eCommerce behavior data from a multi-category store** (REES46 Marketing
Platform, published on Kaggle). One row per user action (`view`, `cart`,
`purchase`) from a large online store's clickstream.

- **Scope used:** October 2019 — **42,448,764 events**, **3,022,290 users**,
  **9,244,421 sessions**, 166,794 products, 624 categories, 3,445 brands.
- The pipeline takes a `--month` argument, so November 2019 (and beyond) can be
  added with no code changes.
- Raw CSVs (~5.3 GB / month) are **not** committed. See [`data/README.md`](data/README.md).

## Analytical Approach

| Layer | Tool | What it does |
|---|---|---|
| Storage | **PostgreSQL 16** in **Docker** | one reproducible database, isolated from the laptop |
| Ingestion | **Python + `COPY`** (`src/ingestion.py`) | streams the 5.3 GB CSV into the DB in ~1 minute |
| Analysis | **SQL** (`sql/01`–`06`) | data quality → exploration → funnel → product → customer → A/B base |
| Semantic layer | **SQL views + CSV extracts** (`src/metrics.py`) | small, documented tables for the dashboard |
| Experiment | **Python: pandas, NumPy, SciPy, statsmodels** (`src/ab_test.py`, notebook) | power analysis + two-proportion test + CIs |
| Dashboard | **Power BI** (`dashboard/README.md`) | 3 pages for a Product Manager |

`docs/methodology.md` classifies every claim as **descriptive**,
**observational**, **simulated**, or **causal** — and we only ever claim cause
inside the simulation.

## Funnel Analysis

**User-level (headline):**

| Stage | Users | Conversion from view |
|---|---:|---:|
| Viewed a product | 3,022,130 | 100% |
| Added to cart\* | 337,117 | 11.2% |
| Purchased | 347,118 | **11.5%** |

**Session-level (stricter, same-visit):** view → purchase = **6.8%**.

![User conversion funnel](analytics/figures/funnel.png)

\* **The cart step is unreliable in this data.** 53.5% of purchased
user-product pairs have *no* `cart` event, so `users_purchased` actually
exceeds `users_carted` and a naïve "cart → purchase" rate exceeds 100%. We
therefore **report view → purchase as the true conversion metric**, and where a
cart step is genuinely needed we use a *conditional* rate instead: of the
499,096 pairs that did record a cart, **52.0%** were later purchased. This is a
data limitation, documented rather than hidden.

**Biggest drop-off:** the overwhelming majority of product viewers (≈88%)
never purchase — the discovery → purchase gap is where the value is, not any
single downstream step.

**Stability:** *same-day* view → purchase conversion stays in a narrow
**7.4%–9.6%** band across all 31 days (mild lift mid-month, no anomaly), so
the month-level figures are representative. It is lower than the 11.5%
*monthly* user rate because the monthly rate also counts users who view on one
day and return to buy on another.

![Daily conversion trend](analytics/figures/daily_trend.png)

## Product Metrics

*(Observational — differences reflect who shops each category, not a lever.)*

- **Category conversion** ranges from ~1% to **12.3%** (`electronics.smartphone`,
  1.3M viewers). Other strong converters: `appliances.iron` (~9.9%),
  `electronics.audio.headphone` (8.8%), `appliances.kitchen.washer` (7.9%).
- **Revenue** is extremely concentrated: **`electronics.smartphone` alone is
  68% of all purchase-event revenue**; the next category is under 10%.
- **Price vs conversion** is **not** a clean relationship: view → purchase runs
  1.7% (sub-10) → 2.7% (100–250) → 2.4% (500+). The mid-range bump is mostly
  smartphone category mix, **not evidence that price is a conversion lever**.

![Top categories by conversion](analytics/figures/category_conversion.png)
![Price band vs conversion](analytics/figures/price_conversion.png)

## Customer Metrics

*(Single month — "repeat" means "within October".)*

| Segment | Users | Share of users | Share of revenue |
|---|---:|---:|---:|
| Browser (0 purchases) | 2,675,172 | 88.5% | 0% |
| One-time (bought on 1 day) | 256,514 | 8.5% | 37.5% |
| Occasional (2–3 days) | 71,722 | 2.4% | 29.2% |
| Frequent (4+ days) | 18,882 | 0.6% | 33.4% |

- **Revenue is concentrated:** the top 1% of buyers drive ~21% of buyer
  revenue, the top 5% ~43%, and the top 10% ~56%.
- **26% of buyers** purchased on more than one day within the month.
- **Strongest behavioural signal:** users who add to cart in their **first
  session** go on to buy at **60.5%**, vs **9.1%** for everyone else.

![Users vs revenue by segment](analytics/figures/segment_value.png)

## A/B Test (Simulated)

**Scenario:** *"A new checkout experience is proposed. Does it lift session
conversion?"* — unit = session, outcome = session contains a purchase,
baseline = **6.80%**.

1. **Power analysis** (Cohen's h, `statsmodels`): to detect a **+6% relative**
   lift at 80% power / α = 0.05 → **≈ 61,400 sessions per arm**.
2. **Simulation** (`src/ab_test.py`, **fixed seed = 42**): random 50/50
   assignment, then a known +6% relative effect injected into the treatment arm.
3. **Analysis:** two-proportion **z-test** (primary), chi-square (cross-check),
   Fisher's exact (on the sample), Newcombe **95% CI** for the absolute
   difference — plus an **empirical-power check** (400 replications).

| | One powered test (seed 42) | Full population | 400-run average |
|---|---:|---:|---:|
| Control conversion | 6.79% | 6.79% | – |
| Treatment conversion | 7.07% | 7.22% | – |
| Absolute uplift | +0.27 pp | **+0.42 pp** | **+0.40 pp** |
| Relative uplift | +4.0% | **+6.2%** | ~+6% |
| 95% CI (absolute) | [−0.01, +0.56] pp | **[+0.39, +0.46] pp** | – |
| p-value | 0.060 | 1.5×10⁻¹³⁹ | median **0.006** |
| Significant at α = 0.05 | no | yes | **78.5% of runs** |

![Simulated A/B test result](analytics/figures/ab_test.png)

**How to read this.** The test is **correctly powered** — 78.5% of simulated
runs detect the effect (design target 80%), and the mean recovered uplift
(+0.40 pp) matches what was injected. The single seed-42 run happens to land in
the ~21% that miss significance (p = 0.06, CI includes 0) — a reminder that one
A/B test is a *sample*, so the **effect size and confidence interval matter more
than the significant / not-significant label**.

**Business decision.** The effect (~+0.40 pp, ~+6% relative) clears the
pre-agreed **+0.30 pp** practical threshold on the point estimate and on the
full-population CI, but a *single* two-week test is borderline. Recommendation:
**ship as a monitored, staged rollout** (or run the test longer) rather than
either blocking it or declaring victory on one p-value.

Full workings, step by step, in
[`notebooks/01_ab_test_analysis.ipynb`](notebooks/01_ab_test_analysis.ipynb)
(pre-executed; shares its code with `src/ab_test.py`).

## Statistical Methodology

- **Why a two-proportion z-test, not a t-test?** The outcome is binary; its
  variance `p(1−p)` is fixed by the mean, so there's no separate variance to
  estimate and the Normal approximation for proportions applies. A t-test
  models a continuous outcome with unknown variance — the wrong model.
- **Chi-square** on the 2×2 table is equivalent here and reported as a check.
- **Fisher's exact** is the right test when cell counts are small; on millions
  of rows it's unnecessary.
- **Confidence intervals** (not just p-values) tell you *how big* the effect
  might be — the basis for the business decision.
- **Empirical power check.** Rather than trust one run, `src/ab_test.py`
  repeats the whole simulated experiment 400 times: 78.5% reach p < 0.05
  (design target 80%), confirming the test is correctly sized and that a single
  non-significant draw is normal variation.
- **Statistical significance ≠ business significance.** The *same* effect on
  ~61k vs ~4.6M per arm takes the p-value from ~0.06 to 10⁻¹³⁹ while the effect
  barely moves. More data buys certainty, not impact — so decide on the
  **effect size and CI against a pre-agreed threshold**, not the p-value alone.

## Dashboard (Power BI)

A 3-page dashboard for a **Product Manager** (spec + field mapping in
[`dashboard/README.md`](dashboard/README.md)):

1. **Executive Overview** — users, sessions, revenue, the funnel, daily conversion.
2. **Product Analytics** — category / brand / price conversion, customer segments.
3. **A/B Experiment** — control vs treatment, uplift, CI, p-value, and the
   decision (with the "simulated" banner and limitations).

**How to connect:** Power BI Desktop → *Get Data → PostgreSQL* →
`localhost:5433` / `ecommerce_analytics`, import the `analytics` schema views.
No database? *Get Data → Folder* → [`analytics/exports/`](analytics/exports/)
(the CSVs are committed).

## Key Findings

1. **Only ~11.5% of product viewers ever purchase** (user-level); ~6.8% of
   sessions convert. The discovery → purchase gap dwarfs any single funnel step.
2. **`cart` telemetry is incomplete** (53.5% of purchases have no cart event) —
   a data-quality finding that changes how the funnel must be read.
3. **Category, not price, separates converters:** smartphones convert ~12% vs
   ~2% store-wide; price bands barely differ once you account for it.
4. **Revenue is top-heavy:** <1% of users ("frequent") and the top 1% of
   buyers each account for ~a third / ~a fifth of revenue.
5. **First-session add-to-cart is the best early predictor of buying** (60.5%
   vs 9.1%).
6. **The simulated checkout test** is a template for sizing an experiment
   (power analysis), running it, checking it is correctly powered (400-run
   empirical power ≈ 78%), and *deciding* on a pre-agreed practical threshold
   rather than a single p-value.

## Recommendations

*(Framed as hypotheses to test, not proven causes.)*

1. **Fix cart-event tracking** before any funnel-optimisation programme — you
   currently can't measure the add-to-cart step.
2. **Focus conversion work on the discovery → intent gap** (search, PLP
   relevance, product-page quality), where ~88% of the loss is.
3. **Treat first-session add-to-cart as an activation metric** and build
   re-engagement (email/retargeting) around it.
4. **Protect the frequent/high-value buyer segment** — small in count, ~a third
   of revenue.
5. **Run the checkout change as a properly powered, properly *decided* A/B
   test:** pre-register the practical threshold; extend the run if the CI
   crosses it.

## Limitations

- **One month, one store, one (unstated) region and currency.** No seasonality,
  returns, discounts, margin, or marketing-channel data.
- **Observational:** category/brand/price comparisons are associations, not
  causal effects.
- **The A/B test is simulated** — it demonstrates methodology, not a real
  product result.
- **`cart` under-recording** limits mid-funnel analysis (documented throughout).
- Session conversion ignores cross-device and logged-out journeys.

## Tools Used

`PostgreSQL 16` · `Docker` / `docker compose` · `SQL` (CTEs, window functions,
`FILTER`, percentiles) · `Python 3` · `pandas` · `NumPy` · `SciPy` ·
`statsmodels` · `matplotlib` · `Jupyter` · `Power BI` · `Git` / `GitHub`

## How to Run the Project

**Prerequisites:** Docker Desktop, Python 3.11+, Git.

```bash
# 1. Configure
cp .env.example .env
#    edit .env -> set RAW_DATA_DIR to the folder holding 2019-Oct.csv
#    (download it from Kaggle first - see data/README.md)

# 2. Start the database (PostgreSQL 16 in Docker, on localhost:5433)
docker compose up -d          # or: make up

# 3. Python environment
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 4. Load October 2019 (~1 min for the COPY + ~1 min for indexes)
python src/ingestion.py --month 2019-Oct        # or: make ingest

# 5. Run the SQL analysis (interactive)
make psql                                        # then \i sql/01_data_quality.sql  ...

# 6. Build the analytics layer + Power BI CSV extracts
python src/metrics.py                            # or: make analytics

# 7. Run the simulated A/B test + regenerate the charts
python src/ab_test.py
python src/charts.py                             # writes analytics/figures/*.png

# 8. Explore the notebook (already executed in the repo)
jupyter lab notebooks/01_ab_test_analysis.ipynb
```

Add another month later: `python src/ingestion.py --month 2019-Nov`.
`make all` runs steps 4, 6, 7 in order.

## Project Structure

```
ecommerce-product-analytics/
├── README.md                     # this file (stakeholder case study)
├── docker-compose.yaml           # PostgreSQL 16 (+ optional Jupyter)
├── .env.example                  # config template (real .env is git-ignored)
├── requirements.txt
├── Makefile                      # make up / ingest / analytics / psql ...
├── data/
│   ├── README.md                 # dataset provenance + how to obtain
│   └── raw/.gitkeep              # large CSVs live here, uncommitted
├── db/init/01_schema.sql         # events table + column-type rationale
├── sql/
│   ├── 01_data_quality.sql       # row counts, nulls, duplicates, sanity
│   ├── 02_exploration.sql        # users/sessions/products, distributions
│   ├── 03_funnel_analysis.sql    # user- & session-level funnel, cart caveat
│   ├── 04_product_metrics.sql    # category / brand / price conversion
│   ├── 05_customer_metrics.sql   # per-user features, segments, concentration
│   └── 06_ab_test_dataset.sql    # session-level base table for the sim
├── src/
│   ├── db.py                     # connection helpers (reads .env)
│   ├── ingestion.py              # bulk COPY loader
│   ├── metrics.py                # builds analytics.* views + CSV exports
│   ├── ab_test.py                # power analysis + two-proportion test
│   └── charts.py                 # renders the PNG charts from the views
├── notebooks/
│   └── 01_ab_test_analysis.ipynb # the A/B test, taught step by step (pre-run)
├── analytics/
│   ├── README.md
│   ├── exports/*.csv             # small, committed, Power BI-ready
│   └── figures/*.png             # charts used in this README
├── dashboard/README.md           # 3-page Power BI build spec
└── docs/methodology.md           # metric definitions + claim taxonomy
```

## What I Learned

- **SQL:** going from `GROUP BY` counts to **CTEs** and **window functions**
  (`LAG`, `ROW_NUMBER`, `FILTER`, `percentile_cont`) to build a user-level
  funnel and per-customer feature tables.
- **Data engineering:** running PostgreSQL in **Docker** with a persistent
  volume, and **bulk-loading** 42M rows with `COPY` instead of row-by-row
  inserts.
- **Choosing column types deliberately** — `timestamptz` for an explicit-UTC
  timestamp, `bigint` for 19-digit category IDs, `numeric` (never `float`) for
  money, `uuid` for the session key.
- **Metric discipline:** writing definitions down first, and discovering the
  **cart-tracking gap** by sanity-checking (a rate came out above 100%).
- **Experimentation:** **power analysis** to size a test, the **two-proportion
  z-test** and why not a t-test, **confidence intervals**, and the difference
  between **statistical** and **business** significance.
- **Stakeholder communication:** separating descriptive / observational /
  simulated / causal claims, and turning analysis into **testable
  recommendations** rather than assertions.

### An interview-ready summary

> *"I built an e-commerce product-analytics case study on 42M REES46
> clickstream events. I stood up PostgreSQL in Docker, bulk-loaded the data
> with `COPY`, and used SQL CTEs and window functions to build a user-level
> conversion funnel — which surfaced a data-quality issue where cart events
> were under-recorded, so I led with view-to-purchase instead. I profiled
> category, brand and price conversion as explicitly observational, then ran a
> simulated checkout A/B test: a power analysis to size it, a two-proportion
> z-test with a Newcombe confidence interval, a 400-run empirical-power check,
> and a decision rule based on a pre-agreed practical threshold rather than a
> single p-value. Everything feeds a three-page Power BI dashboard aimed at a
> product manager."*
