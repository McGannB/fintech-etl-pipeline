"""
analysis.py
───────────
Reads the SQLite database produced by etl_pipeline.py and generates
5 publication-quality charts saved to /outputs/charts/.

Run after etl_pipeline.py:
    python analysis.py
"""

import sqlite3
import logging
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from pathlib import Path

DB_PATH    = Path(__file__).parent / "outputs" / "transactions.db"
CHART_DIR  = Path(__file__).parent / "outputs" / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s")

# Colour palette (professional fintech feel)
BLUE   = "#1F4E79"
RED    = "#C00000"
GREY   = "#D9D9D9"
ACCENT = "#2E75B6"


def load(query: str) -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql(query, conn)


# ─── Chart 1: Daily Transaction Volume & Fraud Rate ──────────────────────────

def chart_daily_volume():
    df = load("""
        SELECT trans_date,
               SUM(amount_usd)                          AS volume,
               ROUND(100.0*SUM(is_fraud)/COUNT(*), 3)   AS fraud_rate
        FROM transactions GROUP BY trans_date ORDER BY trans_date
    """)
    df["trans_date"] = pd.to_datetime(df["trans_date"])

    fig, ax1 = plt.subplots(figsize=(14, 5))
    ax2 = ax1.twinx()

    ax1.fill_between(df["trans_date"], df["volume"] / 1_000,
                     alpha=0.3, color=BLUE)
    ax1.plot(df["trans_date"], df["volume"] / 1_000,
             color=BLUE, linewidth=1.5, label="Volume ($K)")
    ax2.plot(df["trans_date"], df["fraud_rate"],
             color=RED, linewidth=1.2, linestyle="--", label="Fraud Rate %")

    ax1.set_ylabel("Transaction Volume ($K)", color=BLUE)
    ax2.set_ylabel("Fraud Rate (%)", color=RED)
    ax1.set_xlabel("Date")
    ax1.set_title("Daily Transaction Volume vs Fraud Rate", fontsize=14, fontweight="bold")

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left")

    fig.tight_layout()
    path = CHART_DIR / "01_daily_volume_fraud.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    log.info(f"Saved {path.name}")


# ─── Chart 2: Fraud Rate by Merchant Category ────────────────────────────────

def chart_category_fraud():
    df = load("""
        SELECT merchant_category,
               ROUND(100.0*SUM(is_fraud)/COUNT(*), 3) AS fraud_rate,
               COUNT(*) AS txn_count
        FROM transactions
        GROUP BY merchant_category
        ORDER BY fraud_rate DESC
    """)

    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.barh(df["merchant_category"], df["fraud_rate"],
                   color=[RED if r > df["fraud_rate"].median() else ACCENT
                          for r in df["fraud_rate"]])
    ax.set_xlabel("Fraud Rate (%)")
    ax.set_title("Fraud Rate by Merchant Category", fontsize=14, fontweight="bold")
    ax.axvline(df["fraud_rate"].median(), color=GREY,
               linestyle="--", linewidth=1, label="Median")
    ax.legend()

    # Annotate bars
    for bar, val in zip(bars, df["fraud_rate"]):
        ax.text(bar.get_width() + 0.02, bar.get_y() + bar.get_height() / 2,
                f"{val:.2f}%", va="center", fontsize=8)

    fig.tight_layout()
    path = CHART_DIR / "02_category_fraud_rate.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    log.info(f"Saved {path.name}")


# ─── Chart 3: Fraud by Hour of Day ───────────────────────────────────────────

def chart_hourly_fraud():
    df = load("""
        SELECT trans_hour,
               SUM(is_fraud)                            AS fraud_count,
               ROUND(100.0*SUM(is_fraud)/COUNT(*), 3)   AS fraud_rate
        FROM transactions GROUP BY trans_hour ORDER BY trans_hour
    """)

    fig, ax = plt.subplots(figsize=(12, 5))
    colors = [RED if h in range(0, 6) else ACCENT for h in df["trans_hour"]]
    ax.bar(df["trans_hour"], df["fraud_rate"], color=colors, width=0.7)
    ax.set_xlabel("Hour of Day (UTC)")
    ax.set_ylabel("Fraud Rate (%)")
    ax.set_title("Fraud Rate by Hour of Day  (red = overnight 12am–5am)",
                 fontsize=14, fontweight="bold")
    ax.set_xticks(range(24))
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(
        lambda x, _: f"{int(x):02d}:00"))
    plt.xticks(rotation=45)

    fig.tight_layout()
    path = CHART_DIR / "03_hourly_fraud.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    log.info(f"Saved {path.name}")


# ─── Chart 4: Transaction Amount Distribution (Fraud vs Legit) ───────────────

def chart_amount_distribution():
    df = load("""
        SELECT amount_usd, is_fraud
        FROM transactions
        WHERE amount_usd < 500
    """)

    fig, ax = plt.subplots(figsize=(10, 5))
    for label, colour, flag in [("Legitimate", BLUE, 0), ("Fraud", RED, 1)]:
        subset = df[df["is_fraud"] == flag]["amount_usd"]
        ax.hist(subset, bins=60, alpha=0.55, color=colour,
                label=f"{label} (n={len(subset):,})", density=True)

    ax.set_xlabel("Transaction Amount (USD)")
    ax.set_ylabel("Density")
    ax.set_title("Amount Distribution — Fraud vs Legitimate Transactions",
                 fontsize=14, fontweight="bold")
    ax.legend()

    fig.tight_layout()
    path = CHART_DIR / "04_amount_distribution.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    log.info(f"Saved {path.name}")


# ─── Chart 5: Monthly Fraud Volume ($) ───────────────────────────────────────

def chart_monthly_fraud_volume():
    df = load("""
        SELECT trans_month,
               ROUND(SUM(CASE WHEN is_fraud=1 THEN amount_usd ELSE 0 END), 2) AS fraud_vol,
               ROUND(SUM(amount_usd), 2)                                       AS total_vol
        FROM transactions GROUP BY trans_month ORDER BY trans_month
    """)

    fig, ax = plt.subplots(figsize=(12, 5))
    x = range(len(df))
    ax.bar(x, df["total_vol"] / 1_000, color=BLUE, alpha=0.4, label="Total Volume ($K)")
    ax.bar(x, df["fraud_vol"] / 1_000, color=RED,  alpha=0.8, label="Fraud Volume ($K)")
    ax.set_xticks(list(x))
    ax.set_xticklabels(df["trans_month"], rotation=45, ha="right")
    ax.set_ylabel("Volume ($K)")
    ax.set_title("Monthly Transaction Volume vs Fraud Volume",
                 fontsize=14, fontweight="bold")
    ax.legend()

    fig.tight_layout()
    path = CHART_DIR / "05_monthly_fraud_volume.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    log.info(f"Saved {path.name}")


if __name__ == "__main__":
    log.info("Generating charts …")
    chart_daily_volume()
    chart_category_fraud()
    chart_hourly_fraud()
    chart_amount_distribution()
    chart_monthly_fraud_volume()
    log.info(f"Done — charts saved to {CHART_DIR}")
