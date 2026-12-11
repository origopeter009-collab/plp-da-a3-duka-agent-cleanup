# Duka Sales Exploration and Agent Network Clean-Up

PLP Data Analytics, Week 3 assignment (two client engagements, one repository).

## Status

| Engagement | Questions | Status |
|---|---|---|
| 2 · Mobile money agent network | Q10-Q19 | **Complete**: notebook, pipeline, outputs, Data Quality Report |
| 1 · Duka Electronics sales | Q1-Q9 | **Pending**: requires `duka_sales.csv` from the Practicals generator (seed 2026), added in a later commit |

## Repository layout

```
├── generate_data.py                       # regenerates agents.csv + agent_transactions.csv (seed 44)
├── cleaning_pipeline.py                   # load_raw(), clean_agent_data(txns, agents) -> (clean_df, log)
├── notebooks/agent_network_cleanup.ipynb  # Q10-Q19 with audit, decisions, summaries
├── outputs/                               # committed results (CSV)
├── reports/data_quality_report.md         # six-dimension report + privacy paragraph
├── requirements.txt
└── .gitignore                             # raw generated CSVs are not committed
```

## How to run

```bash
pip install -r requirements.txt
python generate_data.py                   # creates the raw CSVs (git-ignored)
jupyter nbconvert --to notebook --execute --inplace notebooks/agent_network_cleanup.ipynb
```

```python
from cleaning_pipeline import load_raw, clean_agent_data
txns, agents = load_raw()
clean, log = clean_agent_data(txns, agents)
```

Running the notebook also writes `outputs/clean_agent_transactions.csv` (the full cleaned table, 600 rows).

## Engagement 2 headline results

- 612 raw rows → **600 unique** transactions (12 duplicate `txn_id`s removed).
- 20 transactions have no usable amount (15 blank, 5 `'N/A'`): flagged, not imputed.
- **5 transactions of exactly KES 250,000** (47% of all value) flagged as suspect and held out of headline KPIs pending verification.
- **7 transactions** reference the unregistered agent `AG099` (left join, county `Unknown`).
- On 568 usable transactions worth **KES 1,375,741**, Nairobi leads with KES 441,414 (32%); deposits are 64% of value.

See `reports/data_quality_report.md` for the full audit and reasoning.
