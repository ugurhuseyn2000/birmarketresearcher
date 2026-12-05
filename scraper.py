import sqlite3
import requests
import time
from datetime import date, timedelta

DB_PATH = "birmarket.db"
BASE_ORDER = "https://" + "umico.az/mp-order/api/v2/anonymous-carts"
BASE_CAT = "https://" + "mp-catalog.umico.az/api/v1/products"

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

def create_cart():
    r = requests.post(BASE_ORDER, headers=HEADERS, json={})
    return r.json()["data"]["id"]

def check_stock_and_seller(cart_id, product):
    url = f"{BASE_ORDER}/{cart_id}/line-items"
    seller_info = product.get("default_offer", {}).get("seller", {}).get("marketing_name", {})
    payload = {
        "product_id": product["id"],
        "quantity": 1,
        "min_qty": 1,
        "seller_marketing_name": seller_info
    }
    r = requests.post(url, headers=HEADERS, json=payload)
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
            requests.delete(f"{url}/{item['id']}", headers=HEADERS)
    return results

def run():
    conn = init_db()
    c = conn.cursor()
    today = str(date.today())
    yesterday = str(date.today() - timedelta(days=1))
    cart_id = create_cart()

    for page in range(1, 6):
        cat_url = f"{BASE_CAT}?page={page}&per_page=48&sort=category_popular_score"
        resp = requests.get(cat_url, headers=HEADERS).json()
        products = resp.get("products", [])
        if not products:
            break

        for p in products:
            items = check_stock_and_seller(cart_id, p)
            for it in items:
                c.execute("""INSERT OR REPLACE INTO products VALUES (?, ?, ?, ?, ?, ?)""",
                          (it["offer_id"], it["product_id"], it["product_name"],
                           it["category_id"], it["category_name"], it["seller_name"]))

                c.execute("SELECT stock_qty FROM daily_sales WHERE offer_id=? AND snap_date=?",
                          (it["offer_id"], yesterday))
                row = c.fetchone()
                sold = 0
                if row and row[0] > it["stock"]:
                    sold = row[0] - it["stock"]
                rev = round(sold * it["price"], 2)

                c.execute("""INSERT OR REPLACE INTO daily_sales
                    (offer_id, snap_date, price, stock_qty, sold_qty, revenue)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (it["offer_id"], today, it["price"], it["stock"], sold, rev))
            time.sleep(0.2)
        conn.commit()
    conn.close()

if __name__ == "__main__":
    run()
