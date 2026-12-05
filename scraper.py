import sqlite3
import requests
import json
from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor

DB_PATH = "birmarket.db"
BASE_ORDER = "https://" + "umico.az/mp-order/api/v2/anonymous-carts"
BASE_CAT = "https://" + "mp-catalog.umico.az/api/v1/products"
CAT_LIST_URL = "https://" + "mp-catalog.umico.az/api/v1/categories"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
    "Content-Type": "application/json"
}

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS products (
        offer_id TEXT PRIMARY KEY,
        product_id INTEGER,
        product_name TEXT,
        category_id INTEGER,
        category_name TEXT,
        seller_name TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS daily_sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        offer_id TEXT,
        snap_date TEXT,
        price REAL,
        stock_qty INTEGER,
        sold_qty INTEGER DEFAULT 0,
        revenue REAL DEFAULT 0,
        UNIQUE(offer_id, snap_date)
    )""")
    conn.commit()
    return conn

def get_leaf_categories():
    r = requests.get(CAT_LIST_URL, headers=HEADERS, timeout=15).json()
    cats = r if isinstance(r, list) else (r.get("categories") or r.get("data") or [])
    leaf_ids = []
    def walk(nodes):
        for n in nodes:
            if not isinstance(n, dict):
                continue
            children = n.get("children") or n.get("subcategories") or []
            if not children and "id" in n:
                leaf_ids.append(n["id"])
            else:
                walk(children)
    walk(cats)
    print(f"Tapilan kateqoriya sayi: {len(leaf_ids)}")
    return leaf_ids

def create_cart():
    r = requests.post(BASE_ORDER, headers=HEADERS, json={}, timeout=15)
    return r.json()["data"]["id"]

def fetch_product_stock(product):
    try:
        cart_id = create_cart()
        url = f"{BASE_ORDER}/{cart_id}/line-items"
        seller_info = product.get("default_offer", {}).get("seller", {}).get("marketing_name", {})
        payload = {
            "product_id": product["id"],
            "quantity": 1,
            "min_qty": 1,
            "seller_marketing_name": seller_info
        }
        r = requests.post(url, headers=HEADERS, json=payload, timeout=15)
        if r.status_code != 200:
            return []
        data = r.json().get("data", {})
        results = []
        for seller in data.get("sellers", []):
            for item in seller.get("line_items", []):
                results.append({
                    "offer_id": item["offer_id"],
                    "product_id": item["product_id"],
                    "product_name": item["product_name"],
                    "category_id": item["category"]["id"],
                    "category_name": item["category"]["name"],
                    "seller_name": seller["name"],
                    "price": item["price"],
                    "stock": item["offer_quantity"]
                })
        return results
    except Exception:
        return []

def export_web_json(conn):
    c = conn.cursor()
    sql = """
        SELECT p.product_id, p.product_name, p.category_name, p.seller_name,
               s.snap_date, s.price, s.stock_qty, s.sold_qty, s.revenue
        FROM daily_sales s
        JOIN products p ON s.offer_id = p.offer_id
        ORDER BY s.snap_date DESC, s.sold_qty DESC
    """
    rows = c.execute(sql).fetchall()
    data = [
        {
            "pid": r[0], "name": r[1], "cat": r[2], "seller": r[3],
            "date": r[4], "price": r[5], "stock": r[6], "sold": r[7], "rev": r[8]
        } for r in rows
    ]
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print(f"data.json yazildi. Umumi setir sayi: {len(data)}")

def run():
    conn = init_db()
    c = conn.cursor()
    today = str(date.today())
    yesterday = str(date.today() - timedelta(days=1))

    cat_ids = get_leaf_categories()
    # Eger kateqoriya tapilmasa, umumi kataloqu (ilk 20 sehife) skan etsin
    targets = [(cid, 1) for cid in cat_ids] if cat_ids else [(None, p) for p in range(1, 21)]

    if cat_ids:
        for cid in cat_ids:
            page = 1
            while True:
                try:
                    cat_url = f"{BASE_CAT}?page={page}&category_id={cid}&per_page=48&sort=category_popular_score"
                    resp = requests.get(cat_url, headers=HEADERS, timeout=15).json()
                    products = resp.get("products", [])
                    if not products:
                        break
                    with ThreadPoolExecutor(max_workers=10) as ex:
                        all_results = list(ex.map(fetch_product_stock, products))
                    save_items(c, all_results, today, yesterday)
                    conn.commit()
                    page += 1
                except Exception:
                    break
    else:
        for _, page in targets:
            cat_url = f"{BASE_CAT}?page={page}&per_page=48&sort=category_popular_score"
            resp = requests.get(cat_url, headers=HEADERS, timeout=15).json()
            products = resp.get("products", [])
            if not products:
                break
            with ThreadPoolExecutor(max_workers=10) as ex:
                all_results = list(ex.map(fetch_product_stock, products))
            save_items(c, all_results, today, yesterday)
            conn.commit()

    export_web_json(conn)
    conn.close()

def save_items(c, all_results, today, yesterday):
    for items in all_results:
        for it in items:
            c.execute("INSERT OR REPLACE INTO products VALUES (?, ?, ?, ?, ?, ?)",
                      (it["offer_id"], it["product_id"], it["product_name"],
                       it["category_id"], it["category_name"], it["seller_name"]))
            c.execute("SELECT stock_qty FROM daily_sales WHERE offer_id=? AND snap_date=?",
                      (it["offer_id"], yesterday))
            row = c.fetchone()
            sold = (row[0] - it["stock"]) if (row and row[0] > it["stock"]) else 0
            rev = round(sold * it["price"], 2)
            c.execute("""INSERT OR REPLACE INTO daily_sales
                (offer_id, snap_date, price, stock_qty, sold_qty, revenue)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (it["offer_id"], today, it["price"], it["stock"], sold, rev))

if __name__ == "__main__":
    run()
