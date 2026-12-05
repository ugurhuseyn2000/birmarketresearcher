import os
import sqlite3
import requests
from datetime import date, datetime, timedelta

TOKEN = os.environ["BOT_TOKEN"].strip()
URL = "https://" + "api.telegram.org" + f"/bot{TOKEN}"
WEB_URL = "https://" + "ugurhuseyn2000.github.io/birmarketresearcher/"
DB_PATH = "birmarket.db"

KEYBOARD = {
    "keyboard": [
        [{"text": "🏆 Top 20 (Bugün)"}, {"text": "📅 Son 7 Gün Top 20"}],
        [{"text": "📆 Son 30 Gün Top 20"}, {"text": "🌐 Veb Panel Linki"}]
    ],
    "resize_keyboard": True
}

def get_updates(offset=None):
    requests.get(f"{URL}/deleteWebhook")
    params = {"timeout": 5}
    if offset:
        params["offset"] = offset
    return requests.get(f"{URL}/getUpdates", params=params).json().get("result", [])

def send_msg(chat_id, text):
    requests.post(f"{URL}/sendMessage", json={
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "reply_markup": KEYBOARD
    })

def get_top_20(days=1, filter_type=None, val=None, d1=None, d2=None):
    if not os.path.exists(DB_PATH):
        return "❌ Hələ baza toplanmayıb."
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    if not d1:
        d1 = str(date.today() - timedelta(days=days-1))
        d2 = str(date.today())

    where_extra = ""
    params = [d1, d2]
    if filter_type == "kod":
        where_extra = "AND p.product_id = ?"
        params.append(val)
    elif filter_type == "ad":
        where_extra = "AND p.product_name LIKE ?"
        params.append(f"%{val}%")
    elif filter_type == "kat":
        where_extra = "AND p.category_name LIKE ?"
        params.append(f"%{val}%")

    sql = f"""
        SELECT p.seller_name, p.product_name, p.product_id,
               SUM(s.sold_qty) as total_sold, SUM(s.revenue) as total_rev,
               AVG(s.price) as avg_price, MIN(s.stock_qty) as stock
        FROM daily_sales s
        JOIN products p ON s.offer_id = p.offer_id
        WHERE s.snap_date BETWEEN ? AND ? {where_extra}
        GROUP BY p.offer_id
        ORDER BY total_sold DESC, total_rev DESC LIMIT 20
    """
    rows = c.execute(sql, params).fetchall()
    conn.close()

    if not rows:
        return "❌ Bu interval üzrə məlumat tapılmadı."

    res = [f"🏆 <b>TOP 20 SATIŞ ({d1} — {d2}):</b>\n"]
    for idx, (seller, pname, pid, sold, rev, price, stock) in enumerate(rows, 1):
        res.append(
            f"{idx}. <b>{seller}</b> — {pname[:40]} (<code>{pid}</code>)\n"
            f"   💰 {price:.2f} ₼ | Qalıq: {stock} | Satış: <b>{sold} əd</b> | Cəm: <b>{rev:.2f} ₼</b>"
        )
    return "\n".join(res)

def handle_message(text):
    t = text.strip()
    if t == "🏆 Top 20 (Bugün)":
        return get_top_20(1)
    if t == "📅 Son 7 Gün Top 20":
        return get_top_20(7)
    if t == "📆 Son 30 Gün Top 20":
        return get_top_20(30)
    if t == "🌐 Veb Panel Linki":
        return f"🌐 <b>Canlı Veb Analitika Paneli:</b>\n{WEB_URL}"

    parts = t.split()
    if len(parts) >= 2 and parts[0].lower() in ["kod", "ad", "kat"]:
        ftype = parts[0].lower()
        last = parts[-1]
        if "-" in last and "." in last and len(parts) > 2:
            d1_s, d2_s = last.split("-", 1)
            d1 = datetime.strptime(d1_s, "%d.%m.%Y").strftime("%Y-%m-%d")
            d2 = datetime.strptime(d2_s, "%d.%m.%Y").strftime("%Y-%m-%d")
            val = " ".join(parts[1:-1])
            return get_top_20(filter_type=ftype, val=val, d1=d1, d2=d2)
        elif last.isdigit() and len(parts) > 2:
            val = " ".join(parts[1:-1])
            return get_top_20(days=int(last), filter_type=ftype, val=val)
        else:
            val = " ".join(parts[1:])
            return get_top_20(days=1, filter_type=ftype, val=val)

    return "👇 Aşağıdakı düymələrdən birini seçin və ya Veb Panelə keçin:\n" + get_top_20(1)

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
