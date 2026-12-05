import os
import sqlite3
import requests
from datetime import date, timedelta

TOKEN = os.environ["BOT_TOKEN"].strip()
URL = "https://" + "api.telegram.org" + f"/bot{TOKEN}"
DB_PATH = "birmarket.db"

def get_updates(offset=None):
    requests.get(f"{URL}/deleteWebhook")
    params = {"timeout": 5}
    if offset:
        params["offset"] = offset
    res = requests.get(f"{URL}/getUpdates", params=params).json()
    print("Telegram cavabi:", res)
    return res.get("result", [])

def send_msg(chat_id, text):
    r = requests.post(f"{URL}/sendMessage", json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"})
    print("Gonderildi:", r.json())

def query_sales(filter_type, value, days=1):
    if not os.path.exists(DB_PATH):
        return []
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    start_date = str(date.today() - timedelta(days=days-1))

    where_clause = ""
    param = value
    if filter_type == "kod":
        where_clause = "p.product_id = ?"
    elif filter_type == "ad":
        where_clause = "p.product_name LIKE ?"
        param = f"%{value}%"
    elif filter_type == "kat":
        where_clause = "p.category_name LIKE ?"
        param = f"%{value}%"

    sql = f"""
        SELECT p.seller_name, p.product_name, p.product_id,
               SUM(s.sold_qty) as total_sold, SUM(s.revenue) as total_rev, AVG(s.price) as avg_price
        FROM daily_sales s
        JOIN products p ON s.offer_id = p.offer_id
        WHERE s.snap_date >= ? AND {where_clause}
        GROUP BY p.offer_id
        ORDER BY total_sold DESC LIMIT 15
    """
    rows = c.execute(sql, (start_date, param)).fetchall()
    conn.close()
    return rows

def handle_message(text):
    parts = text.strip().split()
    if len(parts) < 2 or parts[0].lower() not in ["kod", "ad", "kat"]:
        return (
            "📊 <b>İstifadə qaydası:</b>\n"
            "• <code>kod 2072299 7</code> — Məhsul kodu üzrə (son 7 gün)\n"
            "• <code>ad Finish 30</code> — Məhsul adı üzrə (son 30 gün)\n"
            "• <code>kat yastıq 1</code> — Kateqoriya üzrə (bugün)\n"
            "<i>(Son rəqəm gün sayıdır: 1, 7, 30 və ya istənilən interval)</i>"
        )
    ftype = parts[0].lower()
    days = int(parts[-1]) if parts[-1].isdigit() and len(parts) > 2 else 1
    val = " ".join(parts[1:-1]) if (parts[-1].isdigit() and len(parts) > 2) else " ".join(parts[1:])

    rows = query_sales(ftype, val, days)
    if not rows:
        return "❌ Bu filtr üzrə məlumat tapılmadı."

    res = [f"📈 <b>Son {days} gün üzrə nəticələr:</b>\n"]
    for seller, pname, pid, sold, rev, price in rows:
        res.append(f"🏪 <b>{seller}</b>\n📦 {pname} (<code>{pid}</code>)\n💰 Qiymət: {price:.2f} ₼ | Satış: <b>{sold} əd</b> | Cəm: <b>{rev:.2f} ₼</b>\n")
    return "\n".join(res)

def main():
    offset = None
    if os.path.exists("offset.txt"):
        offset = int(open("offset.txt").read().strip())
    updates = get_updates(offset)
    for u in updates:
        offset = u["update_id"] + 1
        msg = u.get("message", {})
        if "text" in msg:
            reply = handle_message(msg["text"])
            send_msg(msg["chat"]["id"], reply)
    if offset:
        open("offset.txt", "w").write(str(offset))

if __name__ == "__main__":
    main()
