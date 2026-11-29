# E-commerce Product Analytics

In this project I analysed one month of clickstream data from a large online shop to find out where shoppers drop off before buying, which products and customers bring in the money, and how I would test a new checkout page.

The data is real and public: the REES46 "eCommerce behavior data from a multi-category store" dataset on Kaggle. I used October 2019, which has about 42.4 million events (views, add to carts and purchases) from 3 million users. The raw CSV is around 5.3 GB, so it isn't stored in this repo. See `data/README.md` for how to download it.

The A/B test part is a simulation. The original data was not an experiment, so I generated test results with a fixed random seed to practise sizing and analysing a test properly.

## Questions

1. Where do people drop out between looking at a product and buying it?
2. Which categories, brands and price ranges sell best?
3. Who are the most valuable customers?
4. If we changed the checkout page, how would we test whether it really works?

## Tools

PostgreSQL (in Docker), SQL, Python (pandas, NumPy, SciPy, statsmodels), Jupyter, Power BI

## What I found

- Only about 11.5% of people who viewed a product went on to buy anything, and about 6.8% of sessions ended in a purchase. Most of the loss happens between browsing and showing any intent to buy.
- 53.5% of purchases have no add to cart event before them, so the cart tracking is incomplete. This matters because it changes how you read the funnel.
- Category matters more than price. Smartphones convert at about 12% compared to about 2% across the whole store.
- A small group of frequent buyers (under 1% of users) brings in about a third of the revenue.
- Users who added something to their cart in their first session bought far more often (60.5% against 9.1%), so first session add to cart is a good early sign.
- For the simulated checkout test I worked out the sample size needed, ran a two proportion test with confidence intervals, and checked the power by repeating it 400 times (about 78%).

![Funnel](analytics/figures/funnel.png)

![Conversion by category](analytics/figures/category_conversion.png)

![Simulated A/B test](analytics/figures/ab_test.png)

## What I would suggest

- Fix the add to cart tracking first, otherwise that step of the funnel can't be measured.
- Put most effort into search and product pages, where most shoppers are lost.
- Use first session add to cart as an early measure and follow up with emails for people who add but don't buy.
- Look after the small group of high value buyers.
- Run any checkout change as a proper A/B test with the decision rule agreed before starting.

These are things to test, not proven causes, because apart from the simulation the analysis is observational.

## How it works

1. `src/ingestion.py` loads the month's CSV into PostgreSQL.
2. The SQL files in `sql/` go from data quality checks to exploration, funnel, product metrics, customer metrics and the A/B test base table.
3. `src/metrics.py` builds summary tables and exports CSVs for Power BI (`analytics/exports/`).
4. `src/ab_test.py` and the notebook in `notebooks/` run the simulated A/B test.
5. `src/charts.py` makes the charts in `analytics/figures/`.

More detail on how each number is calculated is in `docs/methodology.md`.

## How to run it

You need Docker, Python 3.11+ and the October 2019 CSV from Kaggle.

```bash
cp .env.example .env          # set RAW_DATA_DIR to the folder with 2019-Oct.csv
docker compose up -d          # starts PostgreSQL on localhost:5433
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python src/ingestion.py --month 2019-Oct
python src/metrics.py
python src/ab_test.py
python src/charts.py
```

`make all` runs the load, metrics and A/B test steps in order.

## Limitations

- Only one month of data.
- The cart tracking gaps mean the cart step of the funnel is not reliable.
- The A/B test is simulated, so it shows the method, not a real result.

Saianirudh Boorla
[LinkedIn](https://www.linkedin.com/in/sai-anirudh-boorla-17a110142/)
