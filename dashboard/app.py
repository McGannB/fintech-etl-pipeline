"""
dashboard/app.py
─────────────────
Flask web server that powers the end-user dashboard.
Reads from the SQLite database produced by etl_pipeline.py
and serves JSON data to the interactive frontend.

Start the dashboard:
    python dashboard/app.py
Then open:  http://localhost:5000
"""

import sqlite3
import os
import sys
from pathlib import Path
from flask import Flask, jsonify, render_template, request

# ─── Paths ───────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
DB_PATH  = BASE_DIR / "outputs" / "transactions.db"

app = Flask(__name__, template_folder="templates", static_folder="static")


# ─── Helper ──────────────────────────────────────────────────────────────────

def query(sql: str, params=()) -> list[dict]:
    if not DB_PATH.exists():
        return []
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]


def db_ready() -> bool:
    return DB_PATH.exists()


# ═════════════════════════════════════════════════════════════════════════════
#  PAGES
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/")
def index():
    return render_template("index.html")


# ═════════════════════════════════════════════════════════════════════════════
#  API  —  Summary KPIs
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/api/status")
def status():
    return jsonify({"ready": db_ready()})


@app.route("/api/summary")
def summary():
    if not db_ready():
        return jsonify({})
    rows = query("""
        SELECT
            COUNT(*)                                         AS total_transactions,
            ROUND(SUM(amount_usd), 2)                        AS total_volume,
            ROUND(AVG(amount_usd), 2)                        AS avg_transaction,
            SUM(is_fraud)                                    AS total_fraud,
            ROUND(100.0 * SUM(is_fraud) / COUNT(*), 3)      AS fraud_rate,
            ROUND(SUM(CASE WHEN is_fraud=1 THEN amount_usd ELSE 0 END), 2)
                                                             AS fraud_volume
        FROM transactions
    """)
    return jsonify(rows[0] if rows else {})


# ═════════════════════════════════════════════════════════════════════════════
#  API  —  Chart data (all support optional filters)
# ═════════════════════════════════════════════════════════════════════════════

def _where_clause(req) -> tuple[str, list]:
    """Build WHERE clause from query-string filters."""
    clauses, params = [], []
    if req.args.get("category") and req.args["category"] != "all":
        clauses.append("merchant_category = ?")
        params.append(req.args["category"])
    if req.args.get("state") and req.args["state"] != "all":
        clauses.append("state = ?")
        params.append(req.args["state"])
    if req.args.get("fraud_only") == "1":
        clauses.append("is_fraud = 1")
    if req.args.get("date_from"):
        clauses.append("trans_date >= ?")
        params.append(req.args["date_from"])
    if req.args.get("date_to"):
        clauses.append("trans_date <= ?")
        params.append(req.args["date_to"])
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


@app.route("/api/daily")
def daily():
    where, params = _where_clause(request)
    rows = query(f"""
        SELECT
            trans_date,
            COUNT(*)                                        AS transactions,
            ROUND(SUM(amount_usd), 2)                       AS volume,
            SUM(is_fraud)                                   AS fraud_count,
            ROUND(100.0 * SUM(is_fraud) / COUNT(*), 3)     AS fraud_rate
        FROM transactions {where}
        GROUP BY trans_date ORDER BY trans_date
    """, params)
    return jsonify(rows)


@app.route("/api/categories")
def categories():
    where, params = _where_clause(request)
    rows = query(f"""
        SELECT
            merchant_category,
            COUNT(*)                                        AS transactions,
            ROUND(SUM(amount_usd), 2)                       AS volume,
            SUM(is_fraud)                                   AS fraud_count,
            ROUND(100.0 * SUM(is_fraud) / COUNT(*), 3)     AS fraud_rate
        FROM transactions {where}
        GROUP BY merchant_category
        ORDER BY fraud_rate DESC
    """, params)
    return jsonify(rows)


@app.route("/api/hourly")
def hourly():
    where, params = _where_clause(request)
    rows = query(f"""
        SELECT
            trans_hour,
            COUNT(*)                                        AS transactions,
            SUM(is_fraud)                                   AS fraud_count,
            ROUND(100.0 * SUM(is_fraud) / COUNT(*), 3)     AS fraud_rate
        FROM transactions {where}
        GROUP BY trans_hour ORDER BY trans_hour
    """, params)
    return jsonify(rows)


@app.route("/api/states")
def states():
    where, params = _where_clause(request)
    rows = query(f"""
        SELECT
            state,
            COUNT(*)                                        AS transactions,
            ROUND(SUM(amount_usd), 2)                       AS volume,
            SUM(is_fraud)                                   AS fraud_count,
            ROUND(100.0 * SUM(is_fraud) / COUNT(*), 3)     AS fraud_rate
        FROM transactions {where}
        GROUP BY state ORDER BY fraud_count DESC
        LIMIT 15
    """, params)
    return jsonify(rows)


@app.route("/api/amount_dist")
def amount_dist():
    where, params = _where_clause(request)
    rows = query(f"""
        SELECT
            amount_bucket,
            COUNT(*)                                        AS transactions,
            SUM(is_fraud)                                   AS fraud_count,
            ROUND(100.0 * SUM(is_fraud) / COUNT(*), 3)     AS fraud_rate
        FROM transactions {where}
        GROUP BY amount_bucket
        ORDER BY CASE amount_bucket
            WHEN 'micro'  THEN 1
            WHEN 'small'  THEN 2
            WHEN 'medium' THEN 3
            WHEN 'large'  THEN 4
            WHEN 'xl'     THEN 5
        END
    """, params)
    return jsonify(rows)


@app.route("/api/recent_fraud")
def recent_fraud():
    where, params = _where_clause(request)
    # Build WHERE correctly when there's already a clause
    if where:
        extra = " AND is_fraud = 1"
    else:
        extra = " WHERE is_fraud = 1"
    rows = query(f"""
        SELECT
            transaction_id,
            trans_date,
            trans_hour,
            merchant_name,
            merchant_category,
            amount_usd,
            state,
            card_number
        FROM transactions {where}{extra}
        ORDER BY trans_date DESC, trans_hour DESC
        LIMIT 50
    """, params)
    # Mask card number for display
    for r in rows:
        if r.get("card_number"):
            cn = str(r["card_number"])
            r["card_number"] = "**** **** **** " + cn[-4:]
    return jsonify(rows)


# ═════════════════════════════════════════════════════════════════════════════
#  API  —  Filter options
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/api/filter_options")
def filter_options():
    if not db_ready():
        return jsonify({"categories": [], "states": [], "date_range": {}})
    cats   = query("SELECT DISTINCT merchant_category FROM transactions ORDER BY merchant_category")
    sts    = query("SELECT DISTINCT state FROM transactions WHERE state IS NOT NULL ORDER BY state")
    dates  = query("SELECT MIN(trans_date) AS min_date, MAX(trans_date) AS max_date FROM transactions")
    return jsonify({
        "categories": [r["merchant_category"] for r in cats],
        "states":     [r["state"] for r in sts],
        "date_range": dates[0] if dates else {}
    })


# ═════════════════════════════════════════════════════════════════════════════
#  Entry point
# ═════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    if not db_ready():
        print("\n⚠  No database found.")
        print("   Run  python etl_pipeline.py  first, then restart the dashboard.\n")
    else:
        print("\n✓  Database found — loading dashboard …")
    print("   Open your browser at:  http://localhost:5000\n")
    app.run(debug=False, port=5000)
