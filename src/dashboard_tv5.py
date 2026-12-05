import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent if (BASE_DIR.parent / "src").exists() else BASE_DIR
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

DB_CANDIDATES = [
    REPO_ROOT / "retail_shop.db",
    SRC_DIR / "retail_shop.db",
    BASE_DIR / "retail_shop.db",
]
DB_PATH = next((p for p in DB_CANDIDATES if p.exists()), REPO_ROOT / "retail_shop.db")


def get_conn():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def has_table(conn, table_name):
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def table_columns(conn, table_name):
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}


def _get_period_bounds(period):
    now = datetime.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "day":
        return today_start, f"Hôm nay ({now.strftime('%d/%m/%Y')})"
    if period == "week":
        week_start = today_start - timedelta(days=now.weekday())
        return week_start, f"Tuần này ({week_start.strftime('%d/%m')} - {now.strftime('%d/%m/%Y')})"
    if period == "month":
        month_start = today_start.replace(day=1)
        return month_start, f"Tháng {now.strftime('%m/%Y')}"
    return None, "Toàn thời gian"


def get_dashboard_analytics(period="month", payment_method="ALL"):
    period_key = (period or "month").strip().lower()
    if period_key not in ("day", "week", "month", "all"):
        period_key = "month"
    pm = (payment_method or "ALL").strip().upper()

    start_dt, period_label = _get_period_bounds(period_key)
    now = datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    week_start_str = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d 00:00:00")
    month_prefix = now.strftime("%Y-%m")

    empty_res = {
        "period": period_key,
        "period_label": period_label,
        "payment_method": pm,
        "today_revenue": 0,
        "today_orders": 0,
        "week_revenue": 0,
        "week_orders": 0,
        "month_revenue": 0,
        "month_orders": 0,
        "total_revenue": 0,
        "total_orders": 0,
        "period_revenue": 0,
        "period_orders": 0,
        "avg_order_value": 0,
        "chart_series": [],
        "payment_breakdown": [],
        "top_products": [],
        "recent_orders": [],
    }

    with get_conn() as conn:
        if not has_table(conn, "orders"):
            return empty_res

        r_today = conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(SUM(total_amount), 0) AS rev FROM orders WHERE created_at LIKE ?",
            (f"{today_str}%",),
        ).fetchone()
        r_week = conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(SUM(total_amount), 0) AS rev FROM orders WHERE created_at >= ?",
            (week_start_str,),
        ).fetchone()
        r_month = conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(SUM(total_amount), 0) AS rev FROM orders WHERE created_at LIKE ?",
            (f"{month_prefix}%",),
        ).fetchone()
        r_all = conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(SUM(total_amount), 0) AS rev FROM orders"
        ).fetchone()

        where_clauses = []
        params = []
        if start_dt is not None:
            where_clauses.append("o.created_at >= ?")
            params.append(start_dt.strftime("%Y-%m-%d %H:%M:%S"))
        if pm != "ALL":
            where_clauses.append("UPPER(COALESCE(o.payment_method, 'CASH')) = ?")
            params.append(pm)

        where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        r_period = conn.execute(
            f"SELECT COUNT(*) AS cnt, COALESCE(SUM(o.total_amount), 0) AS rev FROM orders o{where_sql}",
            params,
        ).fetchone()
        p_orders = int(r_period["cnt"] or 0)
        p_rev = float(r_period["rev"] or 0)
        avg_val = (p_rev / p_orders) if p_orders > 0 else 0.0

        chart_series = []
        if period_key == "day":
            rows = conn.execute(
                f"""
                SELECT substr(o.created_at, 12, 2) AS bucket,
                       COUNT(*) AS orders_count,
                       COALESCE(SUM(o.total_amount), 0) AS revenue
                FROM orders o
                {where_sql}
                GROUP BY bucket
                ORDER BY bucket ASC
                """,
                params,
            ).fetchall()
            bucket_map = {r["bucket"]: r for r in rows}
            for h in range(7, 23):
                hh = f"{h:02d}"
                item = bucket_map.get(hh)
                chart_series.append({
                    "label": f"{hh}:00",
                    "revenue": float(item["revenue"]) if item else 0,
                    "orders": int(item["orders_count"]) if item else 0,
                })
        elif period_key == "week":
            rows = conn.execute(
                f"""
                SELECT substr(o.created_at, 1, 10) AS bucket,
                       COUNT(*) AS orders_count,
                       COALESCE(SUM(o.total_amount), 0) AS revenue
                FROM orders o
                {where_sql}
                GROUP BY bucket
                ORDER BY bucket ASC
                """,
                params,
            ).fetchall()
            bucket_map = {r["bucket"]: r for r in rows}
            day_names = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
            for i in range(7):
                d = start_dt + timedelta(days=i)
                key = d.strftime("%Y-%m-%d")
                item = bucket_map.get(key)
                chart_series.append({
                    "label": f"{day_names[i]} ({d.strftime('%d/%m')})",
                    "revenue": float(item["revenue"]) if item else 0,
                    "orders": int(item["orders_count"]) if item else 0,
                })
        elif period_key == "month":
            rows = conn.execute(
                f"""
                SELECT substr(o.created_at, 1, 10) AS bucket,
                       COUNT(*) AS orders_count,
                       COALESCE(SUM(o.total_amount), 0) AS revenue
                FROM orders o
                {where_sql}
                GROUP BY bucket
                ORDER BY bucket ASC
                """,
                params,
            ).fetchall()
            bucket_map = {r["bucket"]: r for r in rows}
            days_count = (now.date() - start_dt.date()).days + 1
            for i in range(days_count):
                d = start_dt + timedelta(days=i)
                key = d.strftime("%Y-%m-%d")
                item = bucket_map.get(key)
                chart_series.append({
                    "label": d.strftime("%d/%m"),
                    "revenue": float(item["revenue"]) if item else 0,
                    "orders": int(item["orders_count"]) if item else 0,
                })
        else:
            rows = conn.execute(
                f"""
                SELECT substr(o.created_at, 1, 7) AS bucket,
                       COUNT(*) AS orders_count,
                       COALESCE(SUM(o.total_amount), 0) AS revenue
                FROM orders o
                {where_sql}
                GROUP BY bucket
                ORDER BY bucket ASC
                """,
                params,
            ).fetchall()
            for r in rows:
                chart_series.append({
                    "label": r["bucket"] or "Khác",
                    "revenue": float(r["revenue"] or 0),
                    "orders": int(r["orders_count"] or 0),
                })

        pm_rows = conn.execute(
            f"""
            SELECT UPPER(COALESCE(o.payment_method, 'CASH')) AS method,
                   COUNT(*) AS orders_count,
                   COALESCE(SUM(o.total_amount), 0) AS revenue
            FROM orders o
            {where_sql}
            GROUP BY UPPER(COALESCE(o.payment_method, 'CASH'))
            ORDER BY revenue DESC
            """,
            params,
        ).fetchall()

        top_rows = []
        if has_table(conn, "order_details"):
            top_rows = conn.execute(
                f"""
                SELECT od.product_id,
                       od.product_name,
                       COALESCE(SUM(od.quantity), 0) AS total_qty,
                       COALESCE(SUM(od.subtotal), 0) AS total_sales
                FROM order_details od
                INNER JOIN orders o ON od.order_id = o.order_id
                {where_sql}
                GROUP BY od.product_id, od.product_name
                ORDER BY total_qty DESC, total_sales DESC
                LIMIT 6
                """,
                params,
            ).fetchall()

        c_cols = table_columns(conn, "customers") if has_table(conn, "customers") else set()
        cust_join = "LEFT JOIN customers c ON o.customer_id = c.id" if "id" in c_cols and "name" in c_cols else ""
        cust_sel = "c.name AS customer_name" if cust_join else "NULL AS customer_name"

        order_rows = conn.execute(
            f"""
            SELECT o.*, {cust_sel}
            FROM orders o
            {cust_join}
            {where_sql}
            ORDER BY o.created_at DESC
            LIMIT 15
            """,
            params,
        ).fetchall()

        return {
            "period": period_key,
            "period_label": period_label,
            "payment_method": pm,
            "today_revenue": float(r_today["rev"] or 0),
            "today_orders": int(r_today["cnt"] or 0),
            "week_revenue": float(r_week["rev"] or 0),
            "week_orders": int(r_week["cnt"] or 0),
            "month_revenue": float(r_month["rev"] or 0),
            "month_orders": int(r_month["cnt"] or 0),
            "total_revenue": float(r_all["rev"] or 0),
            "total_orders": int(r_all["cnt"] or 0),
            "period_revenue": p_rev,
            "period_orders": p_orders,
            "avg_order_value": avg_val,
            "chart_series": chart_series,
            "payment_breakdown": [dict(r) for r in pm_rows],
            "top_products": [dict(r) for r in top_rows],
            "recent_orders": [dict(r) for r in order_rows],
        }


@app.route("/")
@app.route("/dashboard")
def dashboard_index():
    return render_template(
        "dashboard_tv5.html",
        pos_url="http://127.0.0.1:5051/pos",
        tv1_ready=True,
        tv2_ready=True,
        tv3_ready=True,
        tv4_ready=True,
    )


@app.route("/api/dashboard/summary")
def api_dashboard_summary():
    period = request.args.get("period", "month")
    payment_method = request.args.get("payment_method", "ALL")
    return jsonify(get_dashboard_analytics(period=period, payment_method=payment_method))


@app.route("/api/pos/order/<order_id>")
def api_order_detail(order_id):
    clean_id = (order_id or "").strip()
    with get_conn() as conn:
        if not has_table(conn, "orders"):
            return jsonify({"ok": False, "message": "Không tìm thấy bảng hóa đơn."}), 404
        c_cols = table_columns(conn, "customers") if has_table(conn, "customers") else set()
        cust_join = "LEFT JOIN customers c ON o.customer_id = c.id" if "id" in c_cols and "name" in c_cols else ""
        cust_sel = "c.name AS customer_name, c.phone AS customer_phone" if cust_join else "NULL AS customer_name, NULL AS customer_phone"

        order_row = conn.execute(
            f"SELECT o.*, {cust_sel} FROM orders o {cust_join} WHERE o.order_id = ?",
            (clean_id,),
        ).fetchone()
        if not order_row:
            return jsonify({"ok": False, "message": f"Không tìm thấy hóa đơn {clean_id}."}), 404

        items = []
        if has_table(conn, "order_details"):
            item_rows = conn.execute(
                "SELECT product_id, product_name, quantity, unit_price, subtotal FROM order_details WHERE order_id = ? ORDER BY detail_id ASC",
                (clean_id,),
            ).fetchall()
            items = [dict(r) for r in item_rows]

        return jsonify({"ok": True, "order": dict(order_row), "items": items})


if __name__ == "__main__":
    app.run(debug=True, port=5052)