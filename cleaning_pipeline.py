"""Reusable cleaning pipeline for the mobile-money agent network (Engagement 2).

Usage
-----
    from cleaning_pipeline import load_raw, clean_agent_data
    txns, agents = load_raw("agent_transactions.csv", "agents.csv")
    clean, log = clean_agent_data(txns, agents)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SUSPECT_VALUE = 250_000          # repeated round value injected in the extract
VALID_TYPES = {"deposit": "Deposit", "withdrawal": "Withdrawal"}


def load_raw(txn_path: str = "agent_transactions.csv", agent_path: str = "agents.csv"):
    """Read both files as text, keeping 'N/A' and blanks as-is so nothing is silently lost.

    pandas would otherwise turn 'N/A' into NaN (and amount into float), which hides
    the difference between a blank amount and an invalid text amount.
    """
    txns = pd.read_csv(txn_path, dtype=str, keep_default_na=False)
    agents = pd.read_csv(agent_path, dtype=str, keep_default_na=False)
    return txns, agents


def clean_agent_data(txns: pd.DataFrame, agents: pd.DataFrame):
    """Clean the transaction extract and merge it with the agent register.

    Returns
    -------
    clean : DataFrame, one row per unique txn_id (no valid row is dropped).
    log   : DataFrame, one row per cleaning step (rows before/after/affected + decision).
    """
    log: list[dict] = []

    def record(step, dimension, issue, affected, before, after, decision):
        log.append(dict(step=step, dimension=dimension, issue=issue,
                        rows_affected=int(affected), rows_before=int(before),
                        rows_after=int(after), decision=decision))

    df = txns.copy()
    ag = agents.copy()
    n0 = len(df)

    # 1. Uniqueness -------------------------------------------------------
    # Prefer, within a txn_id group, the copy whose agent is in the register
    # (a repeated txn_id can carry a corrupted agent_id), then keep the first.
    df["_known"] = df["agent_id"].isin(ag["agent_id"])
    df = (df.sort_values("_known", ascending=False, kind="stable")
            .drop_duplicates(subset="txn_id", keep="first")
            .sort_values("txn_id").drop(columns="_known").reset_index(drop=True))
    record(1, "Uniqueness", "Repeated txn_id (duplicate transactions)",
           n0 - len(df), n0, len(df),
           "Removed; txn_id is the business key so a repeated id is the same transaction")

    # 2. Consistency: txn_type -------------------------------------------
    raw_type = df["txn_type"]
    key = raw_type.astype("string").str.strip().str.lower()
    df["txn_type"] = key.map(VALID_TYPES)
    bad = df["txn_type"].isna().sum()
    changed = (raw_type != df["txn_type"]).sum()
    record(2, "Consistency", "txn_type casing / trailing whitespace",
           changed, len(df), len(df),
           f"Stripped, lower-cased and mapped to Deposit/Withdrawal; {bad} unmapped values left as NA")

    # 3. Validity: dates ---------------------------------------------------
    d_raw = df["txn_date"].astype("string").str.strip()
    slash = d_raw.str.contains("/", na=False).sum()
    df["txn_date"] = pd.to_datetime(d_raw.str.replace("/", "-", regex=False),
                                    format="%Y-%m-%d", errors="coerce")
    record(3, "Validity", "txn_date in YYYY/MM/DD instead of YYYY-MM-DD",
           slash, len(df), len(df),
           f"Normalised separator and parsed to datetime64; {df['txn_date'].isna().sum()} unparseable")

    # 4. Validity + completeness: amount ----------------------------------
    a_raw = df["amount"].astype("string").str.strip()
    missing_raw = (a_raw.isna() | a_raw.isin(["", "nan", "NaN", "None"])).to_numpy(bool)
    amount = pd.to_numeric(a_raw.str.replace(",", "", regex=False), errors="coerce").astype(float)
    invalid_text = (~missing_raw) & amount.isna().to_numpy(bool)
    non_positive = (amount <= 0).fillna(False).to_numpy(bool)
    amount = amount.mask(non_positive)
    df["amount"] = amount
    df["amount_status"] = np.select(
        [missing_raw, invalid_text | non_positive], ["missing", "invalid"], default="ok")
    df["amount_missing"] = df["amount"].isna()
    record(4, "Completeness", "Blank amount (missing)", missing_raw.sum(), len(df), len(df),
           "Kept row, amount left NaN, flagged amount_status='missing'; NOT imputed")
    record(4, "Validity", "Non-numeric amount text such as 'N/A'",
           (invalid_text | non_positive).sum(), len(df), len(df),
           "Kept row, amount left NaN, flagged amount_status='invalid'; NOT imputed")

    # 5. Accuracy: outliers -----------------------------------------------
    valid = df["amount"].dropna()
    q1, q3 = valid.quantile([0.25, 0.75])
    upper = q3 + 1.5 * (q3 - q1)
    lower = q1 - 1.5 * (q3 - q1)
    df["is_iqr_outlier"] = (df["amount"] > upper) | (df["amount"] < lower)
    df["is_suspect_250k"] = df["amount"].eq(SUSPECT_VALUE)
    record(5, "Accuracy", f"IQR outliers (fences {lower:,.0f} to {upper:,.0f})",
           df["is_iqr_outlier"].sum(), len(df), len(df),
           "Flagged only; retained in clean data")
    record(5, "Accuracy", f"Repeated round value KES {SUSPECT_VALUE:,}",
           df["is_suspect_250k"].sum(), len(df), len(df),
           "Flagged is_suspect_250k; excluded from headline summaries pending source verification")

    # 6. Integrity: merge with the agent register -------------------------
    ag["onboarded"] = pd.to_datetime(ag["onboarded"], errors="coerce")
    n_before = len(df)
    merged = df.merge(ag, on="agent_id", how="left", validate="m:1", indicator=True)
    assert len(merged) == n_before, "left join changed the row count"
    merged["is_unknown_agent"] = merged["_merge"].eq("left_only")
    merged["county"] = merged["county"].fillna("Unknown")
    merged = merged.drop(columns="_merge")
    record(6, "Consistency", "agent_id not in agent register (referential integrity)",
           merged["is_unknown_agent"].sum(), n_before, len(merged),
           "Left join keeps them; county='Unknown', flagged is_unknown_agent; "
           "excluded from county summaries and reported separately")

    # 7. Derived: week (Sunday start, matches the data's first day) ---------
    merged["week_start"] = (merged["txn_date"]
                            - pd.to_timedelta((merged["txn_date"].dt.dayofweek + 1) % 7, unit="D"))
    merged["use_in_summary"] = (merged["amount"].notna() & ~merged["is_suspect_250k"]
                                & ~merged["is_unknown_agent"])
    record(7, "Derived", "week_start and use_in_summary flag",
           merged["use_in_summary"].sum(), len(merged), len(merged),
           "use_in_summary = valid amount, not suspect KES 250,000, known agent")

    cols = ["txn_id", "agent_id", "county", "onboarded", "txn_type", "amount", "txn_date",
            "week_start", "amount_status", "amount_missing", "is_iqr_outlier",
            "is_suspect_250k", "is_unknown_agent", "use_in_summary"]
    return merged[cols], pd.DataFrame(log)


if __name__ == "__main__":
    t, a = load_raw()
    clean, log = clean_agent_data(t, a)
    print(log.to_string(index=False))
    print(clean.shape)
