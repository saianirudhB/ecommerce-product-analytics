# Data

## Source

**eCommerce behavior data from multi category store** (REES46 Marketing Platform)

- Kaggle: https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store
- Publisher: [REES46 Marketing Platform](https://rees46.com/)
- Licence: as stated on the Kaggle page (free for research / educational use with attribution).

Each row is one user action (`view`, `cart`, `purchase`) in a large multi-category
online store, captured from the site's clickstream over one calendar month.

| Column | Example | Meaning |
|---|---|---|
| `event_time` | `2019-10-01 00:00:00 UTC` | when the action happened |
| `event_type` | `view` | `view`, `cart`, or `purchase` |
| `product_id` | `44600062` | product identifier |
| `category_id` | `2103807459595387724` | numeric category identifier |
| `category_code` | `electronics.smartphone` | human-readable category path (often blank) |
| `brand` | `shiseido` | brand (often blank) |
| `price` | `35.79` | product price at event time |
| `user_id` | `541312140` | persistent user identifier |
| `user_session` | `72d76fde-...` | session identifier (UUID) |

## Files used in this project

| File | Size | Rows | Status |
|---|---|---|---|
| `2019-Oct.csv` | ~5.3 GB | ~42.4M | primary dataset for all analysis |
| `2019-Nov.csv` | ~8.4 GB | ~67M | optional — pipeline supports adding it |

We start with **October 2019** only. That is enough data for every metric in
this case study and it loads in a few minutes on a laptop. The ingestion script
takes a `--month` argument so more months can be added later without code changes.

## How to obtain the data

1. Create a free Kaggle account.
2. Download the dataset from the link above (monthly CSV files, or the `archive.zip`).
3. Unzip somewhere **outside this repo** (the files are far too large to commit).
4. Point the project at that folder by setting `RAW_DATA_DIR` in your `.env`
   (copy `.env.example` first). Example:

   ```
   RAW_DATA_DIR=/Users/you/Downloads/archive (1)
   ```

Nothing in `data/raw/` is tracked by Git except `.gitkeep`.
