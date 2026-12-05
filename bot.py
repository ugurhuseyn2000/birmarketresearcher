import os
import sqlite3
import requests
from datetime import date, datetime, timedelta

TOKEN = os.environ["BOT_TOKEN"].strip()
URL = f"https://telegram.org{TOKEN}"
DB_PATH = "birmarket.db"

def get_updates(offset=None):
    requests.get(f"{URL}/deleteWebhook")
    params = {"timeout": 5}
    if offset:
        params["offset"] = offset
    return requests.get(f"{URL}/getUpdates", params=params).json().get("result", [])

def send_msg(chat_id, text):
    requests.post(f"{URL}/sendMessage", json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"})

def parse_date_range(token):
    if "-" in token and "." in token:
        d1_str, d2_str = token.split("-", 1)
        d1 = datetime.strptime(d1_str.strip(), "%d.%m.%Y").strftime("%Y-%m-%d")
        d2 = datetime.strptime(d2_str.strip(), "%d.%m.%Y").strftime("%Y-%m-%d")
        return d1, d2, f"{d1_str} - {d2_str}"
    if token.isdigit():
        days = int(token)
        d1 = str(date.today() - timedelta(days=days-1))
        d2 = str(date.today())
        return d1, d2, f"Son {days} gün"
    return None

def query_sales(filter_type, value, d1, d2):
    if not os.path.exists(DB_PATH):
        return []
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    param = value
    if filter_type == "kod":
        where_clause = "p.product_id = ?"
    elif filter_type == "ad":
        where_clause = "p.product_name LIKE ?"
        param = f"%{value}%"
    else:
        where_clause = "p.category_name LIKE ?"
        param = f"%{value}%"

    sql = f"""
        SELECT p.seller_name, p.product_name, p.product_id,
               SUM(s.sold_qty) as total_sold, SUM(s.revenue) as total_rev,
               AVG(s.price) as avg_price, MIN(s.stock_qty) as last_stock
        FROM daily_sales s
        JOIN products p ON s.offer_id = p.offer_id
        WHERE s.snap_date BETWEEN ? AND ? AND {where_clause}
        GROUP BY p.offer_id
        ORDER BY total_sold DESC, total_rev DESC LIMIT 20
    """
    rows = c.execute(sql, (d1, d2, param)).fetchall()
    conn.close()
    return rows

def handle_message(text):
    parts = text.strip().split()
    if len(parts) < 2 or parts[0].lower() not in ["kod", "ad", "kat"]:
        return (
            "📊 <b>Filtr əmrləri:</b>\n"
            "• <code>kod 2072299 7</code> — Məhsul kodu üzrə (son 7 gün)\n"
            "• <code>ad Finish 30</code> — Məhsul adı üzrə (son 30 gün)\n"
            "• <code>kat yastıq 1</code> — Kateqoriya üzrə (bugün)\n"
            "• <code>kat yastıq 01.12.2026-05.12.2026</code> — Dəqiq tarix aralığı\n"
        )

    ftype = parts[0].lower()
    date_info = parse_date_range(parts[-1]) if len(parts) > 2 else None
    if date_info:
        d1, d2, label = date_info
        val = " ".join(parts[1:-1])
    else:
        d1 = d2 = str(date.today())
        label = "Bugün"
        val = " ".join(parts[1:])

    rows = query_sales(ftype, val, d1, d2)
    if not rows:
        return "❌ Bu filtr üzrə məlumat tapılmadı."

    res = [f"📈 <b>{label} üzrə hesabat ({val}):</b>\n"]
    for seller, pname, pid, sold, rev, price, stock in rows:
        res.append(
            f"🏪 <b>{seller}</b>\n"
            f"📦 {pname} (<code>{pid}</code>)\n"
            f"💰 Qiymət: {price:.2f} ₼ | Qalıq: {stock} əd\n"
            f"🛒 Satış: <b>{sold} əd</b> | Cəm: <b>{rev:.2f} ₼</b>\n"
        )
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
