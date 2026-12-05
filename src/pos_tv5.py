import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen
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

TV3_API_BASE = "http://localhost:3000/api"

# --- [HOOK TV1: KHÁCH HÀNG] ---
try:
    from customer import CustomerManager  # type: ignore
    customer_mgr = CustomerManager(db_name=str(DB_PATH))
except Exception:
    customer_mgr = None

# --- [HOOK TV2: SẢN PHẨM & DANH MỤC] ---
try:
    import product as product_mod  # type: ignore
    if hasattr(product_mod, "DB_PATH"):
        product_mod.DB_PATH = str(DB_PATH)
    if hasattr(product_mod, "init_catalog_tables"):
        product_mod.init_catalog_tables()
except Exception:
    product_mod = None

# --- [HOOK TV4: THANH TOÁN & IN HÓA ĐƠN] ---
try:
    import checkout as checkout_mod  # type: ignore
    if hasattr(checkout_mod, "DB_PATH"):
        checkout_mod.DB_PATH = str(DB_PATH)
    if hasattr(checkout_mod, "init_checkout_tables"):
        checkout_mod.init_checkout_tables()
except Exception:
    checkout_mod = None


def get_conn():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def table_info(conn, table_name):
    return conn.execute(f"PRAGMA table_info({table_name})").fetchall()


def table_columns(conn, table_name):
    return {r["name"] for r in table_info(conn, table_name)}


def has_table(conn, table_name):
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def _fill_missing_not_null(row_data, info_rows, fallback_time_str):
    for col_info in info_rows:
        cname = col_info["name"]
        if cname in row_data or col_info["pk"] or col_info["dflt_value"] is not None:
            continue
        if col_info["notnull"]:
            ctype = (col_info["type"] or "").upper()
            if any(k in ctype for k in ("INT", "REAL", "NUM", "FLOA", "DOUB")):
                row_data[cname] = 0
            else:
                low_name = cname.lower()
                row_data[cname] = fallback_time_str if any(k in low_name for k in ("time", "date", "_at")) else ""
    return row_data


def seed_sample_data_if_empty():
    """Chỉ thêm dữ liệu mẫu khi bảng đang trống (0 bản ghi)."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        if has_table(conn, "categories"):
            cnt = conn.execute("SELECT COUNT(*) AS c FROM categories").fetchone()["c"]
            if cnt == 0:
                c_info = table_info(conn, "categories")
                c_cols = {r["name"] for r in c_info}
                for cname, desc in [
                    ("Món ăn chính", "Cơm, phở, bún, mì xào phục vụ tại quầy"),
                    ("Đồ ăn vặt", "Gà rán, bánh mì, khoai tây chiên, viên chiên"),
                    ("Đồ uống", "Trà đào, cà phê, trà sữa, nước ngọt đóng chai/lon"),
                    ("Tráng miệng", "Bánh flan, bánh ngọt, món tráng miệng"),
                ]:
                    row_data = {"name": cname}
                    if "description" in c_cols:
                        row_data["description"] = desc
                    if "created_at" in c_cols:
                        row_data["created_at"] = now_str
                    if "updated_at" in c_cols:
                        row_data["updated_at"] = now_str
                    _fill_missing_not_null(row_data, c_info, now_str)
                    cols_sql = ", ".join(row_data.keys())
                    placeholders = ", ".join(["?"] * len(row_data))
                    conn.execute(
                        f"INSERT INTO categories ({cols_sql}) VALUES ({placeholders})",
                        list(row_data.values()),
                    )

        if has_table(conn, "products"):
            cnt = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]
            if cnt == 0:
                cats = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM categories").fetchall()}
                p_info = table_info(conn, "products")
                p_cols = {r["name"] for r in p_info}
                sample_items = [
                    ("MON001", "8938501001011", "QR_MON001", "Cơm tấm sườn bì chả", cats.get("Món ăn chính"), 45000.0, 35, 10, "Phần", "Cơm tấm kèm sườn nướng, bì, chả trứng, đồ chua"),
                    ("MON002", "8938501001028", "QR_MON002", "Phở bò tái nạm", cats.get("Món ăn chính"), 50000.0, 8, 10, "Tô", "Phở bò nước dùng hầm xương, thịt tái nạm"),
                    ("MON003", "8938501001035", "QR_MON003", "Bún chả Hà Nội", cats.get("Món ăn chính"), 45000.0, 18, 8, "Phần", "Bún tươi kèm chả viên và chả miếng nướng than"),
                    ("MON004", "8938501001042", "QR_MON004", "Mì Ý sốt bò bằm", cats.get("Món ăn chính"), 48000.0, 0, 6, "Phần", "Mì spaghetti sốt cà chua bò bằm phô mai"),
                    ("SNK001", "8938501001059", "QR_SNK001", "Bánh mì thịt nguội đặc biệt", cats.get("Đồ ăn vặt"), 25000.0, 28, 8, "Ổ", "Bánh mì giòn kẹp chả lụa, jambon, pate, rau dưa"),
                    ("SNK002", "8938501001066", "QR_SNK002", "Gà rán giòn cay (2 miếng)", cats.get("Đồ ăn vặt"), 55000.0, 6, 8, "Phần", "2 miếng đùi/cánh gà tẩm bột chiên giòn cay"),
                    ("SNK003", "8938501001073", "QR_SNK003", "Khoai tây chiên lắc phô mai", cats.get("Đồ ăn vặt"), 28000.0, 22, 7, "Phần", "Khoai tây chiên vàng giòn lắc bột phô mai"),
                    ("DRK001", "8934588012228", "QR_DRK001", "Coca-Cola lon 330ml", cats.get("Đồ uống"), 12000.0, 50, 12, "Lon", "Nước giải khát có ga lon 330ml"),
                    ("DRK002", "8938501001080", "QR_DRK002", "Trà đào cam sả", cats.get("Đồ uống"), 25000.0, 4, 8, "Ly", "Trà đào miếng đào giòn, cam vàng và sả tươi"),
                    ("DST001", "8938501001097", "QR_DST001", "Bánh flan caramel", cats.get("Tráng miệng"), 15000.0, 16, 6, "Cái", "Bánh flan trứng sữa mềm mịn sốt caramel"),
                ]

                for sku, barcode, qr_code, name, cat_id, price, stock, min_stock, unit, desc in sample_items:
                    row_data = {"name": name, "price": price}
                    if "sku" in p_cols:
                        row_data["sku"] = sku
                    elif "barcode" in p_cols:
                        row_data["barcode"] = barcode
                    if "barcode" in p_cols and "barcode" not in row_data:
                        row_data["barcode"] = barcode
                    if "qr_code" in p_cols:
                        row_data["qr_code"] = qr_code
                    if "category_id" in p_cols and cat_id is not None:
                        row_data["category_id"] = cat_id
                    if "stock" in p_cols:
                        row_data["stock"] = stock
                    elif "quantity" in p_cols:
                        row_data["quantity"] = stock
                    if "min_stock_level" in p_cols:
                        row_data["min_stock_level"] = min_stock
                    if "unit" in p_cols:
                        row_data["unit"] = unit
                    if "description" in p_cols:
                        row_data["description"] = desc
                    if "created_at" in p_cols:
                        row_data["created_at"] = now_str
                    if "updated_at" in p_cols:
                        row_data["updated_at"] = now_str
                    _fill_missing_not_null(row_data, p_info, now_str)
                    cols_sql = ", ".join(row_data.keys())
                    placeholders = ", ".join(["?"] * len(row_data))
                    conn.execute(
                        f"INSERT INTO products ({cols_sql}) VALUES ({placeholders})",
                        list(row_data.values()),
                    )

        if has_table(conn, "customers"):
            cnt = conn.execute("SELECT COUNT(*) AS c FROM customers").fetchone()["c"]
            if cnt == 0 and customer_mgr is not None:
                sample_customers = [
                    ("Nguyễn Văn A", "0975055777", "nguyenvana@gmail.com", "Quận 1, TP.HCM", 50),
                    ("Nguyễn Văn B", "0975005878", "nguyenvanb@gmail.com", "Quận 3, TP.HCM", 95),
                    ("Phạm Minh Anh", "0901112233", "minhanh@example.com", "Quận 5, TP.HCM", 150),
                    ("Hoàng Gia Bảo", "0904445566", "giabao@example.com", "TP. Thủ Đức, TP.HCM", 360),
                    ("Đặng Thanh Trúc", "0907778899", "thanhtruc@example.com", "Quận 7, TP.HCM", 820),
                ]
                for cname, phone, email, addr, pts in sample_customers:
                    ok, _ = customer_mgr.add_customer(cname, phone, email, addr)
                    if ok and pts > 0:
                        found = customer_mgr.search_customer(phone)
                        if found and found.get("id"):
                            customer_mgr.add_points(found["id"], pts)


seed_sample_data_if_empty()


def get_categories():
    with get_conn() as conn:
        if not has_table(conn, "categories"):
            return []
        cols = table_columns(conn, "categories")
        name_col = "name" if "name" in cols else ("category_name" if "category_name" in cols else None)
        if not name_col:
            return []
        active_filter = " WHERE COALESCE(is_active, 1) = 1" if "is_active" in cols else ""
        rows = conn.execute(f"SELECT id, {name_col} AS name FROM categories{active_filter} ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]


def query_products(keyword="", category_id="", barcode=""):
    with get_conn() as conn:
        if not has_table(conn, "products"):
            return []

        p_cols = table_columns(conn, "products")
        price_col = "price" if "price" in p_cols else ("unit_price" if "unit_price" in p_cols else "0")
        sku_col = "sku" if "sku" in p_cols else ("barcode" if "barcode" in p_cols else None)
        barcode_col = "barcode" if "barcode" in p_cols else None
        qr_col = "qr_code" if "qr_code" in p_cols else None
        stock_col = "stock" if "stock" in p_cols else ("quantity" if "quantity" in p_cols else None)
        min_stock_col = "min_stock_level" if "min_stock_level" in p_cols else None
        unit_col = "unit" if "unit" in p_cols else None
        cat_col = "category_id" if "category_id" in p_cols else None

        has_cat_table = has_table(conn, "categories") and cat_col is not None
        cat_name_col = None
        if has_cat_table:
            c_cols = table_columns(conn, "categories")
            cat_name_col = "name" if "name" in c_cols else ("category_name" if "category_name" in c_cols else None)

        sku_expr = f"COALESCE(CAST(p.{sku_col} AS TEXT), '')" if sku_col else "CAST(p.id AS TEXT)"
        barcode_expr = f"COALESCE(CAST(p.{barcode_col} AS TEXT), '')" if barcode_col else "''"
        qr_expr = f"COALESCE(CAST(p.{qr_col} AS TEXT), '')" if qr_col else "''"
        stock_expr = f"COALESCE(p.{stock_col}, 0)" if stock_col else "999"
        min_stock_expr = f"COALESCE(p.{min_stock_col}, 10)" if min_stock_col else "10"
        unit_expr = f"COALESCE(CAST(p.{unit_col} AS TEXT), 'Phần')" if unit_col else "'Phần'"
        cat_expr = f"COALESCE(c.{cat_name_col}, 'Khác')" if (has_cat_table and cat_name_col) else "'Sản phẩm'"
        join_sql = f"LEFT JOIN categories c ON p.{cat_col} = c.id" if (has_cat_table and cat_name_col) else ""
        active_sql = " AND COALESCE(p.is_active, 1) = 1" if "is_active" in p_cols else ""

        sql = f"""
            SELECT p.id,
                   {sku_expr} AS sku,
                   {barcode_expr} AS barcode,
                   {qr_expr} AS qr_code,
                   p.name,
                   {f"p.{cat_col}" if cat_col else "NULL"} AS category_id,
                   {cat_expr} AS category_name,
                   COALESCE(p.{price_col}, 0) AS price,
                   {stock_expr} AS stock,
                   {min_stock_expr} AS min_stock_level,
                   {unit_expr} AS unit
            FROM products p
            {join_sql}
            WHERE 1=1{active_sql}
        """
        params = []

        if barcode:
            code_val = barcode.strip().lower()
            code_conds = []
            if sku_col:
                code_conds.append(f"LOWER(COALESCE(CAST(p.{sku_col} AS TEXT), '')) = ?")
                params.append(code_val)
            if barcode_col:
                code_conds.append(f"LOWER(COALESCE(CAST(p.{barcode_col} AS TEXT), '')) = ?")
                params.append(code_val)
            if qr_col:
                code_conds.append(f"LOWER(COALESCE(CAST(p.{qr_col} AS TEXT), '')) = ?")
                params.append(code_val)
            if not code_conds:
                code_conds.append("CAST(p.id AS TEXT) = ?")
                params.append(barcode.strip())
            sql += " AND (" + " OR ".join(code_conds) + ")"

        if keyword:
            kw = f"%{keyword.strip().lower()}%"
            kw_conds = ["LOWER(p.name) LIKE ?"]
            params.append(kw)
            for col in (sku_col, barcode_col, qr_col):
                if col:
                    kw_conds.append(f"LOWER(COALESCE(CAST(p.{col} AS TEXT), '')) LIKE ?")
                    params.append(kw)
            sql += " AND (" + " OR ".join(kw_conds) + ")"

        if category_id and cat_col:
            sql += f" AND p.{cat_col} = ?"
            params.append(int(category_id))

        sql += " ORDER BY p.id ASC"
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def query_customers(keyword=""):
    if customer_mgr is not None and hasattr(customer_mgr, "get_all_customers"):
        try:
            raw = customer_mgr.get_all_customers()
            if isinstance(raw, list):
                norm = []
                for c in raw:
                    d = dict(c) if not isinstance(c, dict) else c
                    norm.append({
                        "id": d.get("id", ""),
                        "name": d.get("name", ""),
                        "phone": d.get("phone", ""),
                        "points": d.get("points", 0),
                        "member_level": d.get("member_level", "Bronze"),
                    })
                if keyword:
                    kw = keyword.strip().lower()
                    norm = [
                        x for x in norm
                        if kw in str(x["name"]).lower()
                        or kw in str(x["phone"]).lower()
                        or kw in str(x["id"]).lower()
                    ]
                return norm[:50]
        except Exception:
            pass

    with get_conn() as conn:
        if not has_table(conn, "customers"):
            return []
        cols = table_columns(conn, "customers")
        pts_col = "points" if "points" in cols else "0"
        lvl_col = "member_level" if "member_level" in cols else "'Bronze'"
        sql = f"SELECT id, name, phone, COALESCE({pts_col}, 0) AS points, COALESCE({lvl_col}, 'Bronze') AS member_level FROM customers WHERE 1=1"
        params = []
        if keyword:
            kw = f"%{keyword.strip().lower()}%"
            sql += " AND (LOWER(name) LIKE ? OR LOWER(COALESCE(phone, '')) LIKE ? OR LOWER(CAST(id AS TEXT)) LIKE ?)"
            params.extend([kw, kw, kw])
        sql += " ORDER BY name ASC LIMIT 50"
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def _tv3_http_json(path, method="GET", payload=None, timeout=1.5):
    url = f"{TV3_API_BASE}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = Request(url, data=data, headers=headers, method=method)
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class InventoryHook:
    def lookup_barcode(self, code):
        clean_code = (code or "").strip()
        if not clean_code:
            return {"ok": False, "source": "local", "message": "Mã barcode trống."}

        try:
            res = _tv3_http_json(f"/barcode/{clean_code}")
            if res.get("success") and res.get("product"):
                p = res["product"]
                return {
                    "ok": True,
                    "source": "tv3_api",
                    "product": {
                        "id": p.get("product_id"),
                        "sku": p.get("barcode", clean_code),
                        "name": p.get("product_name", ""),
                        "price": int(float(p.get("price") or 0)),
                        "stock": int(p.get("stock_quantity") or 0),
                        "unit": p.get("unit", ""),
                    },
                }
            return {"ok": False, "source": "tv3_api", "message": res.get("message") or "Không tìm thấy mã."}
        except (URLError, TimeoutError, Exception):
            pass

        matches = query_products(barcode=clean_code)
        if not matches:
            return {"ok": False, "source": "local_db", "message": f"Không tìm thấy sản phẩm với mã: {clean_code}"}

        prod = matches[0]
        if int(prod.get("stock", 0)) <= 0:
            return {"ok": False, "source": "local_db", "message": f'Sản phẩm "{prod["name"]}" đã hết hàng!'}

        return {"ok": True, "source": "local_db", "product": prod}

    def sync_deduct_logs(self, items, order_code):
        """Ghi log xuất kho inventory_logs & đồng bộ API TV3 nếu đang chạy."""
        normalized = [
            {
                "product_id": i.get("product_id") or i.get("id"),
                "qty": int(i.get("quantity") or i.get("qty") or 0),
                "new_stock": i.get("new_stock"),
            }
            for i in items
        ]

        tv3_synced = False
        try:
            tv3_items = [{"product_id": x["product_id"], "quantity": x["qty"]} for x in normalized]
            res = _tv3_http_json(
                "/inventory/checkout-deduct",
                method="POST",
                payload={"order_id": order_code, "items": tv3_items},
            )
            if res.get("success"):
                tv3_synced = True
        except (URLError, TimeoutError, Exception):
            pass

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with get_conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS inventory_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    change_type TEXT NOT NULL,
                    quantity_change INTEGER NOT NULL,
                    stock_before INTEGER NOT NULL DEFAULT 0,
                    stock_after INTEGER NOT NULL DEFAULT 0,
                    note TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                )
                """
            )
            log_cols = table_columns(conn, "inventory_logs")
            p_cols = table_columns(conn, "products") if has_table(conn, "products") else set()
            stock_col = "stock" if "stock" in p_cols else ("quantity" if "quantity" in p_cols else None)

            for item in normalized:
                pid = item["product_id"]
                qty = item["qty"]
                curr_stock = 0
                if pid is not None and stock_col:
                    row = conn.execute(f"SELECT COALESCE({stock_col}, 0) AS s FROM products WHERE id = ?", (pid,)).fetchone()
                    if row:
                        curr_stock = int(row["s"] or 0)

                if item["new_stock"] is not None:
                    stock_after = int(item["new_stock"])
                    stock_before = max(0, stock_after + qty)
                else:
                    stock_after = curr_stock
                    stock_before = max(0, stock_after + qty)

                row_data = {
                    "product_id": pid,
                    "change_type": "EXPORT",
                    "quantity_change": -qty,
                    "note": f"Xuất bán theo đơn {order_code}",
                    "created_at": now_str,
                }
                if "stock_before" in log_cols:
                    row_data["stock_before"] = stock_before
                if "stock_after" in log_cols:
                    row_data["stock_after"] = stock_after

                cols_sql = ", ".join(row_data.keys())
                placeholders = ", ".join(["?"] * len(row_data))
                conn.execute(
                    f"INSERT INTO inventory_logs ({cols_sql}) VALUES ({placeholders})",
                    list(row_data.values()),
                )
            conn.commit()
        return tv3_synced


inventory_hook = InventoryHook()


def get_today_quick_summary():
    today_str = datetime.now().strftime("%Y-%m-%d")
    with get_conn() as conn:
        if not has_table(conn, "orders"):
            return {"today_orders": 0, "today_revenue": 0}
        row = conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(SUM(total_amount), 0) AS rev FROM orders WHERE created_at LIKE ?",
            (f"{today_str}%",),
        ).fetchone()
        return {
            "today_orders": int(row["cnt"] or 0),
            "today_revenue": float(row["rev"] or 0),
        }


@app.route("/")
@app.route("/pos")
def pos_index():
    return render_template(
        "pos_tv5.html",
        categories=get_categories(),
        dashboard_url="http://127.0.0.1:5052/dashboard",
        tv1_ready=customer_mgr is not None,
        tv2_ready=product_mod is not None,
        tv3_ready=inventory_hook is not None,
        tv4_ready=checkout_mod is not None,
    )


@app.route("/api/pos/data")
def api_pos_data():
    q = request.args.get("q", "")
    category_id = request.args.get("category_id", "")
    barcode = request.args.get("barcode", "")
    cust_q = request.args.get("cust_q", "")
    return jsonify({
        "products": query_products(keyword=q, category_id=category_id, barcode=barcode),
        "customers": query_customers(keyword=cust_q),
        "summary": get_today_quick_summary(),
    })


@app.route("/api/pos/barcode-lookup")
def api_barcode_lookup():
    code = request.args.get("code", "")
    result = inventory_hook.lookup_barcode(code)
    status = 200 if result.get("ok") else 404
    return jsonify(result), status


@app.route("/api/pos/checkout", methods=["POST"])
@app.route("/api/pos/checkout-temp", methods=["POST"])
def api_pos_checkout():
    data = request.get_json(force=True) or {}
    items = data.get("items", [])
    if not items:
        return jsonify({"ok": False, "message": "Giỏ hàng đang trống."}), 400

    raw_method = str(data.get("payment_method") or data.get("method") or "CASH").strip()
    method_map = {
        "Tiền mặt": "CASH",
        "CASH": "CASH",
        "Chuyển khoản": "TRANSFER",
        "TRANSFER": "TRANSFER",
        "Thẻ": "CARD",
        "CARD": "CARD",
    }
    payment_method = method_map.get(raw_method, raw_method.upper() or "CASH")

    customer_obj = data.get("customer")
    customer_id = data.get("customer_id") or (customer_obj.get("id") if isinstance(customer_obj, dict) else None)
    points_used = max(0, int(data.get("points_used") or 0))
    amount_paid = float(data.get("amount_paid") if data.get("amount_paid") is not None else (data.get("cash_given") or 0))

    checkout_payload = {
        "customer_id": customer_id,
        "payment_method": payment_method,
        "points_used": points_used,
        "amount_paid": amount_paid,
        "items": [
            {
                "product_id": i.get("product_id") or i.get("id"),
                "quantity": int(i.get("quantity") or i.get("qty") or 0),
            }
            for i in items
        ],
    }

    if checkout_mod is None or not hasattr(checkout_mod, "process_checkout"):
        return jsonify({"ok": False, "message": "Không tìm thấy module thanh toán src/checkout.py (TV4)."}), 500

    success, msg, receipt = checkout_mod.process_checkout(checkout_payload)
    if not success or not receipt:
        return jsonify({"ok": False, "message": msg or "Thanh toán thất bại."}), 400

    tv3_synced = inventory_hook.sync_deduct_logs(receipt.get("items", []), receipt["order_id"])
    receipt["tv3_synced"] = tv3_synced

    return jsonify({"ok": True, "message": msg, "receipt": receipt})


if __name__ == "__main__":
    app.run(debug=True, port=5051)
    