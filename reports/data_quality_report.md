# Data Quality Report: Mobile Money Agent Network Extract

**Scope:** `agent_transactions.csv` (612 raw rows) and `agents.csv` (20 agents).  
**Period covered:** 1 Mar - 29 Apr 2026 (60 days). **Result:** 600 unique transactions after cleaning, 568 usable in headline summaries.  
Reproduce with `python generate_data.py` then `notebooks/agent_network_cleanup.ipynb` (or `cleaning_pipeline.clean_agent_data`). Machine-readable versions: `outputs/data_quality_audit.csv`, `outputs/cleaning_log.csv`.

## Summary of findings by dimension

| Dimension | Issue | Column | Rows (raw) | Treatment |
|---|---|---|---|---|
| Uniqueness | Repeated `txn_id` | txn_id | 12 | Removed (612 → 600). 11 are exact copies; `TX00405` differs only in `agent_id` (AG099 vs AG014), so matching on all columns would miss it. The copy with a registered agent is kept. |
| Completeness | Blank amount | amount | 15 (after de-dup) | Row kept, `amount` = NaN, flagged `amount_missing` / `amount_status='missing'`. Not imputed. |
| Validity | `'N/A'` text in amount | amount | 7 raw (5 after de-dup) | Same as above, `amount_status='invalid'`. pandas reads `'N/A'` as NaN by default, so the loader reads text to keep blanks and invalid text distinguishable. |
| Validity | Dates as `YYYY/MM/DD` | txn_date | 5 | Separator normalised, parsed with explicit format; 0 failures. |
| Consistency | 5 spellings of 2 values (`deposit`, `DEPOSIT `, `Withdrawal`...) | txn_type | 384 raw | Stripped, lower-cased, mapped to exactly `Deposit` / `Withdrawal`. 111 had trailing whitespace. |
| Consistency | Agent not in register (`AG099`) | agent_id | 8 raw (7 after de-dup) | Left join keeps them; `county='Unknown'`, `is_unknown_agent`; excluded from county tables, listed in `outputs/unknown_agent_transactions.csv` (KES 27,156). |
| Accuracy | Repeated KES 250,000 | amount | 5 | Kept but flagged `is_suspect_250k`; excluded from headline KPIs pending verification. |
| Accuracy | IQR outliers (upper fence ≈ KES 6,084) | amount | 40 after de-dup (incl. the 5) | Flagged `is_iqr_outlier`, retained. The other 35 (KES 6,158 - 28,847) look like genuine large transactions. |
| Timeliness | Dates outside the window / before agent onboarding | txn_date | 0 | Checked, clean. |

## Key decisions and reasoning

1. **Missing amounts are flagged, not imputed.** 20 transactions (3.3% of 600) have no usable amount. Imputing a median would manufacture money in a financial extract that governance will review; dropping the rows would understate counts. Value totals and averages use only rows with a real amount.
2. **The KES 250,000 values are held out, not deleted.** Five identical round amounts across different agents and dates are 47% of all value in the extract (KES 1.25M of 2.65M) and 8.7× the next-largest transaction (KES 28,847). They behave like a ceiling, placeholder or test value. Recommendation: confirm with the source-system owner whether KES 250,000 is a platform limit or default; restore them only with evidence; report totals with and without them.
3. **Unknown agents are kept in the data, excluded from county tables.** The money moved, so the rows stay in the clean file; they cannot be attributed to a county. An inner join would have dropped 7 transactions silently. Recommendation: ask the agent-onboarding team whether `AG099` is a real, unregistered agent or a keying error.
4. **Deduplication key is `txn_id`**, the business key.

## Privacy: if the extract also contained customer phone numbers

The phone number (MSISDN) would be **personal data** under the Kenya Data Protection Act 2019 because it identifies a natural person directly. Fields that are not identifying alone would become personal data once linkable to it: `txn_id`, `amount`, `txn_date`, `txn_type`, and the agent/county location together form a record of a named person's financial behaviour and movements, and `agent_id` could identify an individual agent who operates as a sole trader. I would (1) apply data minimisation and purpose limitation, which are core principles of the Act: drop the phone number from analytical extracts, since county and value summaries do not need it; (2) where it is needed for matching, pseudonymise it with a keyed hash (HMAC with the key stored separately, because a plain hash of a small phone-number space is easily reversed) and treat the result as still personal data; (3) restrict access by role, encrypt data in transit and at rest, and keep it out of Git repositories and notebooks; (4) publish only aggregates, suppressing small cells (for example agents or county-weeks with fewer than five customers); (5) set a retention period and delete or anonymise afterwards; (6) complete a data protection impact assessment, confirm the lawful basis, and keep the provider registered with the Office of the Data Protection Commissioner; and (7) apply the Act's cross-border transfer conditions if the data is processed on a cloud outside Kenya, and keep a breach-response process (the Act requires notifying the Commissioner within 72 hours). Specific section references should be checked against the Act text before this report is finalised.
