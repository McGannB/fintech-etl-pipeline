"""
scheduler.py
────────────
Simulates a production-grade pipeline scheduler.
In a real deployment you would replace the `schedule` loop with:
  - Windows Task Scheduler  (schtasks)
  - Linux cron              (crontab -e)
  - Airflow DAG             (see airflow_dag_example.py)
  - GitHub Actions workflow (see .github/workflows/etl.yml)

Usage (local demo — runs every 60 seconds):
    python scheduler.py

Usage (one-off, CI/CD style):
    python scheduler.py --once
"""

import sys
import time
import logging
import argparse
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
)
log = logging.getLogger(__name__)

INTERVAL_SECONDS = 60  # change to 3600 for hourly, 86400 for daily


def run_job():
    """Single pipeline execution — wraps ETL + analysis."""
    from etl_pipeline import run_pipeline
    from analysis    import (chart_daily_volume, chart_category_fraud,
                             chart_hourly_fraud, chart_amount_distribution,
                             chart_monthly_fraud_volume)

    log.info(f"{'─'*50}")
    log.info(f"  Job triggered at {datetime.utcnow().isoformat()} UTC")
    log.info(f"{'─'*50}")

    run_pipeline()

    log.info("Regenerating charts …")
    for fn in [chart_daily_volume, chart_category_fraud,
               chart_hourly_fraud, chart_amount_distribution,
               chart_monthly_fraud_volume]:
        fn()

    log.info("Job complete ✓")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true",
                        help="Run once and exit (good for CI/CD triggers)")
    args = parser.parse_args()

    if args.once:
        run_job()
        sys.exit(0)

    log.info(f"Scheduler started — pipeline runs every {INTERVAL_SECONDS}s")
    log.info("Press Ctrl+C to stop")

    while True:
        try:
            run_job()
        except Exception as e:
            log.error(f"Pipeline failed: {e}", exc_info=True)
            log.info("Scheduler continuing — will retry next interval")
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
