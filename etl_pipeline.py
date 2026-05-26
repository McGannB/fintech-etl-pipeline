"""
=============================================================
  Fintech ETL Pipeline — Credit Card Transactions
=============================================================
Author : Brendan McGann
Dataset: Kaggle — Credit Card Transactions Fraud Detection
         https://www.kaggle.com/datasets/kartik2112/fraud-detection

Pipeline stages
  1. EXTRACT  — Load raw CSVs from /data
  2. TRANSFORM — Clean, enrich, and engineer features
  3. LOAD      — Write to SQLite database
  4. REPORT    — Export KPI summary to CSV for Power BI
=============================================================
"""

import os
import sqlite3
import logging
import pandas as pd
import numpy as np
from datetime import datetime
from pathlib import Path

# ─── Config ──────────────────────────────────────────────────────────────────

BASE_DIR   = Path(__file__).parent
DATA_DIR   = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "outputs"
DB_PATH    = OUTPUT_DIR / "transactions.db"
LOG_PATH   = OUTPUT_DIR / "pipeline.log"

OUTPUT_DIR.mkdir(exist_ok=True)

# ─── Logging ─────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)


# ═════════════════════════════════════════════════════════════════════════════
#  EXTRACT
# ═════════════════════════════════════════════════════════════════════════════

def extract(filepath: Path) -> pd.DataFrame:
    """Load raw transaction CSV and do nothing else — extract is read-only."""
    log.info(f"[EXTRACT] Reading {filepath.name} …")
    df = pd.read_csv(filepath)
    log.info(f"[EXTRACT] Loaded {len(df):,} rows × {len(df.columns)} columns")
    return df


# ═════════════════════════════════════════════════════════════════════════════
#  TRANSFORM
# ═════════════════════════════════════════════════════════════════════════════

def transform(df: pd.DataFrame) -> pd.DataFrame:
    """
    Clean + enrich the raw data.

    Transformations applied
    ───────────────────────
    1.  Rename columns to snake_case
    2.  Parse timestamps; extract temporal features
    3.  Drop PII columns not needed for analysis
    4.  Impute / drop nulls with audit logging
    5.  Clip outlier transaction amounts
    6.  Engineer risk & behavioural features
    7.  Add pipeline metadata columns
    """
    log.info("[TRANSFORM] Starting transformation …")
    original_rows = len(df)

    # 1. Rename columns ──────────────────────────────────────────────────────
    rename_map = {
        "trans_date_trans_time": "transaction_ts",
        "cc_num":                "card_number",
        "merchant":              "merchant_name",
        "category":              "merchant_category",
        "amt":                   "amount_usd",
        "first":                 "first_name",
        "last":                  "last_name",
        "gender":                "gender",
        "street":                "street",
        "city":                  "city",
        "state":                 "state",
        "zip":                   "zip_code",
        "lat":                   "cardholder_lat",
        "long":                  "cardholder_lng",
        "city_pop":              "city_population",
        "job":                   "occupation",
        "dob":                   "date_of_birth",
        "trans_num":             "transaction_id",
        "unix_time":             "unix_timestamp",
        "merch_lat":             "merchant_lat",
        "merch_long":            "merchant_lng",
        "is_fraud":              "is_fraud",
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

    # 2. Parse timestamps ────────────────────────────────────────────────────
    df["transaction_ts"] = pd.to_datetime(df["transaction_ts"])
    df["trans_date"]     = df["transaction_ts"].dt.date.astype(str)
    df["trans_hour"]     = df["transaction_ts"].dt.hour
    df["trans_day_of_week"] = df["transaction_ts"].dt.day_name()
    df["trans_month"]    = df["transaction_ts"].dt.to_period("M").astype(str)
    df["trans_year"]     = df["transaction_ts"].dt.year

    if "date_of_birth" in df.columns:
        df["date_of_birth"] = pd.to_datetime(df["date_of_birth"], errors="coerce")
        df["age"] = (df["transaction_ts"] - df["date_of_birth"]).dt.days // 365

    # 3. Drop PII ────────────────────────────────────────────────────────────
    pii_cols = ["first_name", "last_name", "street", "date_of_birth"]
    df = df.drop(columns=[c for c in pii_cols if c in df.columns])
    log.info("[TRANSFORM] Dropped PII columns")

    # 4. Null handling ───────────────────────────────────────────────────────
    null_counts = df.isnull().sum()
    if null_counts.any():
        log.warning(f"[TRANSFORM] Nulls detected:\n{null_counts[null_counts > 0]}")
    df = df.dropna(subset=["transaction_id", "amount_usd", "is_fraud"])
    dropped = original_rows - len(df)
    if dropped:
        log.info(f"[TRANSFORM] Dropped {dropped:,} rows with critical nulls")

    # 5. Clip outlier amounts ────────────────────────────────────────────────
    p99 = df["amount_usd"].quantile(0.99)
    df["amount_usd_clipped"] = df["amount_usd"].clip(upper=p99)
    log.info(f"[TRANSFORM] 99th-percentile amount cap: ${p99:,.2f}")

    # 6. Feature engineering ─────────────────────────────────────────────────

    # Is the transaction happening at an unusual hour? (midnight–5am)
    df["is_odd_hour"] = df["trans_hour"].between(0, 5).astype(int)

    # Distance between cardholder and merchant (Haversine, km)
    if all(c in df.columns for c in
           ["cardholder_lat", "cardholder_lng", "merchant_lat", "merchant_lng"]):
        df["distance_km"] = _haversine(
            df["cardholder_lat"], df["cardholder_lng"],
            df["merchant_lat"],  df["merchant_lng"],
        )
        df["is_distant_txn"] = (df["distance_km"] > 100).astype(int)

    # Amount bucket
    df["amount_bucket"] = pd.cut(
        df["amount_usd"],
        bins=[0, 10, 50, 200, 500, np.inf],
        labels=["micro", "small", "medium", "large", "xl"],
    ).astype(str)

    # Weekend flag
    df["is_weekend"] = df["trans_day_of_week"].isin(["Saturday", "Sunday"]).astype(int)

    # 7. Metadata ────────────────────────────────────────────────────────────
    df["pipeline_run_ts"] = datetime.utcnow().isoformat()
    df["pipeline_version"] = "1.0.0"

    log.info(f"[TRANSFORM] Complete. {len(df):,} rows → {len(df.columns)} columns")
    return df


def _haversine(lat1, lon1, lat2, lon2) -> pd.Series:
    """Vectorised Haversine distance in kilometres."""
    R = 6371.0
    phi1, phi2 = np.radians(lat1), np.radians(lat2)
    dphi  = np.radians(lat2 - lat1)
    dlam  = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlam / 2) ** 2
    return R * 2 * np.arctan2(np.sqrt(a), np.sqrt(1 - a))


# ═════════════════════════════════════════════════════════════════════════════
#  LOAD
# ═════════════════════════════════════════════════════════════════════════════

def load(df: pd.DataFrame, table_name: str = "transactions") -> None:
    """Write transformed data into SQLite; replace table on each run."""
    log.info(f"[LOAD] Writing {len(df):,} rows to {DB_PATH} → table '{table_name}' …")
    with sqlite3.connect(DB_PATH) as conn:
        df.to_sql(table_name, conn, if_exists="replace", index=False)
        conn.execute(f"""
            CREATE INDEX IF NOT EXISTS idx_trans_date
            ON {table_name} (trans_date)
        """)
        conn.execute(f"""
            CREATE INDEX IF NOT EXISTS idx_is_fraud
            ON {table_name} (is_fraud)
        """)
    log.info("[LOAD] Write complete + indexes created")


# ═════════════════════════════════════════════════════════════════════════════
#  KPI REPORT  (feeds Power BI)
# ═════════════════════════════════════════════════════════════════════════════

def build_kpi_reports() -> None:
    """
    Query SQLite and export four CSVs ready for Power BI import:
      • daily_kpis.csv        — volume, revenue, fraud rate per day
      • category_kpis.csv     — breakdown by merchant category
      • hourly_fraud.csv      — fraud count by hour
      • state_kpis.csv        — geographic summary
    """
    log.info("[REPORT] Building KPI exports …")
    with sqlite3.connect(DB_PATH) as conn:

        # Daily KPIs ─────────────────────────────────────────────────────────
        daily = pd.read_sql("""
            SELECT
                trans_date,
                COUNT(*)                                        AS total_transactions,
                ROUND(SUM(amount_usd), 2)                       AS total_volume_usd,
                ROUND(AVG(amount_usd), 2)                       AS avg_transaction_usd,
                SUM(is_fraud)                                   AS fraud_count,
                ROUND(100.0 * SUM(is_fraud) / COUNT(*), 4)     AS fraud_rate_pct,
                ROUND(SUM(CASE WHEN is_fraud=1 THEN amount_usd ELSE 0 END), 2)
                                                                AS fraud_volume_usd
            FROM transactions
            GROUP BY trans_date
            ORDER BY trans_date
        """, conn)
        daily.to_csv(OUTPUT_DIR / "daily_kpis.csv", index=False)

        # Category KPIs ──────────────────────────────────────────────────────
        category = pd.read_sql("""
            SELECT
                merchant_category,
                COUNT(*)                                        AS total_transactions,
                ROUND(SUM(amount_usd), 2)                       AS total_volume_usd,
                ROUND(AVG(amount_usd), 2)                       AS avg_transaction_usd,
                SUM(is_fraud)                                   AS fraud_count,
                ROUND(100.0 * SUM(is_fraud) / COUNT(*), 4)     AS fraud_rate_pct
            FROM transactions
            GROUP BY merchant_category
            ORDER BY fraud_rate_pct DESC
        """, conn)
        category.to_csv(OUTPUT_DIR / "category_kpis.csv", index=False)

        # Hourly fraud ───────────────────────────────────────────────────────
        hourly = pd.read_sql("""
            SELECT
                trans_hour,
                COUNT(*)                                        AS total_transactions,
                SUM(is_fraud)                                   AS fraud_count,
                ROUND(100.0 * SUM(is_fraud) / COUNT(*), 4)     AS fraud_rate_pct
            FROM transactions
            GROUP BY trans_hour
            ORDER BY trans_hour
        """, conn)
        hourly.to_csv(OUTPUT_DIR / "hourly_fraud.csv", index=False)

        # State / Geographic KPIs ────────────────────────────────────────────
        if "state" in pd.read_sql("SELECT * FROM transactions LIMIT 1", conn).columns:
            state = pd.read_sql("""
                SELECT
                    state,
                    COUNT(*)                                    AS total_transactions,
                    ROUND(SUM(amount_usd), 2)                   AS total_volume_usd,
                    SUM(is_fraud)                               AS fraud_count,
                    ROUND(100.0 * SUM(is_fraud) / COUNT(*), 4) AS fraud_rate_pct
                FROM transactions
                GROUP BY state
                ORDER BY fraud_count DESC
            """, conn)
            state.to_csv(OUTPUT_DIR / "state_kpis.csv", index=False)

    log.info(f"[REPORT] 4 KPI CSVs written to {OUTPUT_DIR}")


# ═════════════════════════════════════════════════════════════════════════════
#  ORCHESTRATOR
# ═════════════════════════════════════════════════════════════════════════════

def run_pipeline(csv_filename: str = "fraudTrain.csv") -> None:
    start = datetime.utcnow()
    log.info("=" * 60)
    log.info("  FINTECH ETL PIPELINE  —  run started")
    log.info("=" * 60)

    filepath = DATA_DIR / csv_filename
    if not filepath.exists():
        raise FileNotFoundError(
            f"\n\nData file not found: {filepath}"
            f"\n\nTo get started:"
            f"\n  1. Download the Kaggle dataset:"
            f"\n     https://www.kaggle.com/datasets/kartik2112/fraud-detection"
            f"\n  2. Place fraudTrain.csv (and optionally fraudTest.csv) in ./data/"
            f"\n  3. Re-run this script\n"
        )

    raw        = extract(filepath)
    clean      = transform(raw)
    load(clean)
    build_kpi_reports()

    elapsed = (datetime.utcnow() - start).total_seconds()
    log.info(f"Pipeline finished in {elapsed:.1f}s  ✓")
    log.info(f"  Database : {DB_PATH}")
    log.info(f"  KPI CSVs : {OUTPUT_DIR}")


if __name__ == "__main__":
    run_pipeline()
