"""
data_quality.py
───────────────
Run data-quality checks on the raw and transformed DataFrames.
Produces a quality_report.csv in /outputs so failures are auditable.

Usage
    from data_quality import validate_raw, validate_transformed
    validate_raw(df)           # raises on critical failures
    validate_transformed(df)   # raises on critical failures
"""

import logging
import pandas as pd
from pathlib import Path
from datetime import datetime

OUTPUT_DIR = Path(__file__).parent / "outputs"
log = logging.getLogger(__name__)


# ─── Check registry ──────────────────────────────────────────────────────────

def _check(results: list, name: str, passed: bool, severity: str, detail: str = "") -> None:
    status = "PASS" if passed else severity
    results.append({"check": name, "status": status, "detail": detail})
    if not passed:
        msg = f"[DQ] {severity} — {name}: {detail}"
        if severity == "CRITICAL":
            log.error(msg)
        else:
            log.warning(msg)


# ═════════════════════════════════════════════════════════════════════════════
#  RAW VALIDATION
# ═════════════════════════════════════════════════════════════════════════════

REQUIRED_RAW_COLS = {
    "trans_date_trans_time", "cc_num", "merchant", "category",
    "amt", "trans_num", "is_fraud",
}

def validate_raw(df: pd.DataFrame) -> None:
    results = []

    # Schema
    missing = REQUIRED_RAW_COLS - set(df.columns)
    _check(results, "required_columns_present",
           len(missing) == 0, "CRITICAL",
           f"Missing: {missing}" if missing else "")

    # Volume
    _check(results, "minimum_row_count",
           len(df) >= 1_000, "CRITICAL",
           f"Only {len(df)} rows loaded")

    # Nulls in key columns
    for col in ["amt", "is_fraud", "trans_num"]:
        if col in df.columns:
            null_pct = df[col].isnull().mean() * 100
            _check(results, f"nulls_{col}",
                   null_pct < 5, "WARNING",
                   f"{null_pct:.2f}% null")

    # is_fraud is binary
    if "is_fraud" in df.columns:
        bad = set(df["is_fraud"].dropna().unique()) - {0, 1}
        _check(results, "is_fraud_binary", len(bad) == 0, "CRITICAL",
               f"Unexpected values: {bad}")

    # Amounts non-negative
    if "amt" in df.columns:
        neg = (df["amt"] < 0).sum()
        _check(results, "amounts_non_negative", neg == 0, "WARNING",
               f"{neg} negative amounts")

    # Duplicate transaction IDs
    if "trans_num" in df.columns:
        dups = df["trans_num"].duplicated().sum()
        _check(results, "no_duplicate_transaction_ids",
               dups == 0, "CRITICAL", f"{dups} duplicates")

    _save_report(results, "raw")
    _raise_if_critical(results)


# ═════════════════════════════════════════════════════════════════════════════
#  TRANSFORMED VALIDATION
# ═════════════════════════════════════════════════════════════════════════════

def validate_transformed(df: pd.DataFrame) -> None:
    results = []

    # Engineered columns exist
    for col in ["trans_hour", "trans_month", "is_odd_hour",
                "amount_bucket", "is_weekend", "pipeline_run_ts"]:
        _check(results, f"engineered_col_{col}",
               col in df.columns, "CRITICAL", "Column missing after transform")

    # No PII columns remain
    for pii in ["first_name", "last_name", "street", "date_of_birth"]:
        _check(results, f"pii_removed_{pii}",
               pii not in df.columns, "CRITICAL", "PII not dropped")

    # Hour range
    if "trans_hour" in df.columns:
        bad_hours = df["trans_hour"].between(0, 23)
        _check(results, "trans_hour_valid_range",
               bad_hours.all(), "WARNING",
               f"{(~bad_hours).sum()} out-of-range hours")

    # No rows lost beyond tolerance
    _save_report(results, "transformed")
    _raise_if_critical(results)


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _save_report(results: list, stage: str) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / f"quality_report_{stage}.csv"
    pd.DataFrame(results).assign(
        stage=stage,
        run_ts=datetime.utcnow().isoformat()
    ).to_csv(path, index=False)
    log.info(f"[DQ] Quality report saved → {path}")


def _raise_if_critical(results: list) -> None:
    critical = [r for r in results if r["status"] == "CRITICAL"]
    if critical:
        msgs = "; ".join(f"{r['check']}: {r['detail']}" for r in critical)
        raise ValueError(f"Data quality CRITICAL failures: {msgs}")
