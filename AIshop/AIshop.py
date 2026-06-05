from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from datetime import date, datetime
from collections import Counter, defaultdict
import json
import math
import re
import secrets
import sqlite3

HOST = "127.0.0.1"
PORT = 8000
DB = "ai_shop_data.db"
SESSIONS = {}


def connect_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def rows(sql, params=()):
    with connect_db() as conn:
        return [dict(x) for x in conn.execute(sql, params).fetchall()]


def one(sql, params=()):
    with connect_db() as conn:
        r = conn.execute(sql, params).fetchone()
        return dict(r) if r else None


def today():
    return date.today().isoformat()


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def normalize(text):
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def words(text):
    stop = set("toi can muon mua cho de va voi duoi tren san pham hang gia la co khong trieu hoc lam viec".split())
    return [x for x in re.findall(r"[a-z0-9]+", normalize(text)) if len(x) > 1 and x not in stop]


def parse_budget(text):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(trieu|tr|m)", normalize(text))
    if m:
        return int(float(m.group(1).replace(",", ".")) * 1000000)
    return None


def text_score(query, document):
    q = Counter(words(query))
    d = Counter(words(document))
    if not q or not d:
        return 0
    common = set(q) & set(d)
    top = sum(q[x] * d[x] for x in common)
    bot = math.sqrt(sum(v * v for v in q.values())) * math.sqrt(sum(v * v for v in d.values()))
    return top / bot if bot else 0


def init_db():
    with connect_db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT DEFAULT '',
            address TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price INTEGER NOT NULL,
            stock INTEGER NOT NULL,
            reorder_level INTEGER DEFAULT 5,
            tags TEXT DEFAULT '',
            description TEXT DEFAULT '',
            image_label TEXT DEFAULT 'SHOP',
            status TEXT DEFAULT 'active',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            buyer_id INTEGER NOT NULL,
            order_date TEXT NOT NULL,
            status TEXT NOT NULL,
            payment TEXT NOT NULL,
            shipping_address TEXT NOT NULL,
            note TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS order_items(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reviews(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            buyer_id INTEGER NOT NULL,
            rating INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)

        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            users = [
                ("ndtn07", "ndtn2317", "seller", "Nguoi ban AI Shop", "seller@aishop.local", "0900000007", "Kho AI Shop", now_text()),
                ("khach", "khach123", "buyer", "Khach Demo", "khach@example.com", "0901234567", "TP.HCM", now_text()),
                ("minhanh", "123456", "buyer", "Nguyen Minh Anh", "minhanh@example.com", "0901111111", "Ha Noi", now_text()),
            ]
            conn.executemany(
                "INSERT INTO users(username,password,role,full_name,email,phone,address,created_at) VALUES(?,?,?,?,?,?,?,?)",
                users,
            )

        if conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            products = [
                ("Laptop Dell Inspiron 15", "Laptop", 15990000, 24, 5, "laptop dell sinh vien lap trinh pin tot", "Laptop hoc tap va lap trinh, SSD 512GB, man hinh 15 inch.", "LAPTOP", "active", now_text()),
                ("Laptop ASUS Vivobook OLED", "Laptop", 18990000, 18, 5, "laptop asus oled thiet ke hoc tap", "Man hinh OLED dep, cau hinh tot cho hoc tap va lam viec.", "LAPTOP", "active", now_text()),
                ("MacBook Air M2", "Laptop", 24990000, 10, 4, "macbook apple lap trinh pin trau mong nhe", "May mong nhe, pin lau, phu hop lap trinh va van phong.", "LAPTOP", "active", now_text()),
                ("Tai nghe Sony WH-1000XM5", "Am thanh", 6490000, 15, 4, "tai nghe bluetooth chong on sony", "Tai nghe chong on, am thanh cao cap, pin tot.", "AUDIO", "active", now_text()),
                ("Ban phim co Keychron K2", "Phu kien", 2190000, 35, 8, "ban phim co bluetooth coder gaming", "Ban phim co khong day cho coder va van phong.", "PHU KIEN", "active", now_text()),
                ("Chuot Logitech MX Master", "Phu kien", 2490000, 22, 6, "chuot logitech van phong thiet ke", "Chuot cong thai hoc, phu hop lam viec lau dai.", "PHU KIEN", "active", now_text()),
                ("Ao thun nam oversize den", "Thoi trang", 199000, 90, 20, "ao thun nam oversize den cotton", "Ao cotton form rong, de phoi do hang ngay.", "FASHION", "active", now_text()),
                ("Giay sneaker trang basic", "Thoi trang", 690000, 45, 12, "giay sneaker trang di hoc di choi", "Giay sneaker toi gian, de phoi do.", "FASHION", "active", now_text()),
                ("Binh nuoc giu nhiet 750ml", "Gia dung", 249000, 12, 15, "binh nuoc giu nhiet hoc sinh van phong", "Binh giu nong lanh lau, phu hop di hoc va di lam.", "HOME", "active", now_text()),
                ("Den ban LED thong minh", "Gia dung", 450000, 18, 8, "den ban led hoc tap cam ung", "Den hoc tap nhieu muc sang, tiet kiem dien.", "HOME", "active", now_text()),
            ]
            conn.executemany(
                "INSERT INTO products(name,category,price,stock,reorder_level,tags,description,image_label,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                products,
            )

        if conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            demo_orders = [
                (2, "2026-01-08", "Da giao", "COD", "TP.HCM", [(1, 1), (5, 1)]),
                (3, "2026-02-14", "Da giao", "Momo", "Ha Noi", [(2, 1), (6, 1)]),
                (2, "2026-03-21", "Da giao", "The ngan hang", "TP.HCM", [(4, 1), (10, 1)]),
                (3, "2026-04-17", "Da giao", "COD", "Ha Noi", [(7, 5), (8, 1)]),
                (2, "2026-05-20", "Dang giao", "Momo", "TP.HCM", [(1, 1), (4, 1)]),
            ]
            for buyer_id, order_date, status, payment, address, items in demo_orders:
                cur = conn.execute(
                    "INSERT INTO orders(buyer_id,order_date,status,payment,shipping_address,note) VALUES(?,?,?,?,?,?)",
                    (buyer_id, order_date, status, payment, address, ""),
                )
                order_id = cur.lastrowid
                for product_id, quantity in items:
                    p = conn.execute("SELECT price FROM products WHERE id=?", (product_id,)).fetchone()
                    conn.execute(
                        "INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES(?,?,?,?)",
                        (order_id, product_id, quantity, p["price"]),
                    )
                    conn.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product_id))

        if conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 0:
            reviews = [
                (1, 2, 5, "May dep, chay nhanh, pin ben", "2026-05-02"),
                (2, 3, 4, "San pham tot nhung giao hang cham", "2026-05-05"),
                (8, 2, 3, "Giay dep nhung size hoi chat", "2026-05-10"),
            ]
            conn.executemany(
                "INSERT INTO reviews(product_id,buyer_id,rating,content,created_at) VALUES(?,?,?,?,?)",
                reviews,
            )


def require_role(user, roles):
    return user and user["role"] in roles


def product_document(p):
    return " ".join([p["name"], p["category"], p["tags"], p["description"]])


def search_products(query, limit=8):
    budget = parse_budget(query)
    result = []
    for p in rows("SELECT * FROM products WHERE status='active'"):
        score = text_score(query, product_document(p))
        q = normalize(query)
        if budget and p["price"] <= budget:
            score += 0.45
        if budget and "duoi" in q and p["price"] > budget:
            score -= 0.5
        if p["stock"] <= 0:
            score -= 0.4
        if score > 0:
            p["ai_score"] = round(score, 3)
            p["reason"] = "Phu hop voi nhu cau, tu khoa va ngan sach ban nhap."
            result.append(p)
    result.sort(key=lambda x: (x["ai_score"], x["stock"]), reverse=True)
    return result[:limit]


def recommend_products(user, limit=8):
    if not user or user["role"] != "buyer":
        return rows("SELECT * FROM products WHERE status='active' ORDER BY stock DESC LIMIT ?", (limit,))

    bought = rows("""
        SELECT DISTINCT p.category, p.tags
        FROM orders o
        JOIN order_items i ON i.order_id=o.id
        JOIN products p ON p.id=i.product_id
        WHERE o.buyer_id=?
    """, (user["id"],))

    profile = " ".join([f"{x['category']} {x['tags']}" for x in bought]) or "laptop phu kien thoi trang"
    products = rows("""
        SELECT * FROM products
        WHERE status='active'
        AND id NOT IN (
            SELECT product_id FROM order_items i
            JOIN orders o ON o.id=i.order_id
            WHERE o.buyer_id=?
        )
    """, (user["id"],))

    scored = []
    for p in products:
        p["ai_score"] = round(text_score(profile, product_document(p)) or 0.1, 3)
        p["reason"] = "Goi y dua tren lich su mua hang va nhom san pham lien quan."
        scored.append(p)
    scored.sort(key=lambda x: (x["ai_score"], x["stock"]), reverse=True)
    return scored[:limit]


def generate_product_content(seed):
    seed = (seed or "").strip() or "San pham moi"
    key = normalize(seed)
    name = seed.title() + " chinh hang"
    category = "San pham"
    benefits = ["thiet ke hien dai", "de su dung", "gia hop ly"]
    hashtags = ["#AIShop", "#MuaSamThongMinh", "#HangMoiVe"]

    if "laptop" in key or "may tinh" in key:
        category = "Laptop"
        benefits = ["hieu nang on dinh", "phu hop hoc tap va lam viec", "pin tot"]
        hashtags += ["#Laptop", "#HocTap", "#LapTrinh"]
    elif "tai nghe" in key:
        category = "Am thanh"
        benefits = ["am thanh ro net", "deo thoai mai", "ket noi nhanh"]
        hashtags += ["#TaiNghe", "#Bluetooth", "#AmThanh"]
    elif "ao" in key or "giay" in key:
        category = "Thoi trang"
        benefits = ["de phoi do", "chat lieu tot", "phong cach tre trung"]
        hashtags += ["#ThoiTrang", "#Style", "#NewArrival"]
    elif "ban phim" in key or "chuot" in key:
        category = "Phu kien"
        benefits = ["ho tro lam viec hieu qua", "thiet ke tien dung", "do ben cao"]
        hashtags += ["#PhuKien", "#GocLamViec", "#Productivity"]

    return {
        "name": name,
        "category": category,
        "description": f"{name} la lua chon phu hop cho khach hang can {benefits[0]}, {benefits[1]} va {benefits[2]}. San pham duoc AI Shop goi y dua tren nhu cau mua sam thuc te.",
        "hashtags": " ".join(hashtags),
        "ad_copy": f"Trai nghiem ngay {name} tai AI Shop. Hang san co, gia tot, tu van nhanh va goi y san pham bang AI.",
        "tags": f"{normalize(seed)} {category.lower()} {' '.join(benefits)}",
    }


def list_orders(user):
    where = ""
    params = []
    if user["role"] == "buyer":
        where = "WHERE o.buyer_id=?"
        params.append(user["id"])

    data = rows(f"""
        SELECT o.*, u.full_name buyer_name, u.phone buyer_phone
        FROM orders o
        JOIN users u ON u.id=o.buyer_id
        {where}
        ORDER BY o.id DESC
    """, params)

    for o in data:
        items = rows("""
            SELECT i.*, p.name product_name, p.image_label
            FROM order_items i
            JOIN products p ON p.id=i.product_id
            WHERE i.order_id=?
        """, (o["id"],))
        o["items"] = items
        o["total"] = sum(i["quantity"] * i["unit_price"] for i in items)
    return data


def create_order(data, user):
    if user["role"] != "buyer":
        raise ValueError("Chi tai khoan nguoi mua moi tao don hang")

    items = data.get("items", [])
    if not items:
        raise ValueError("Gio hang dang trong")

    address = (data.get("address") or user.get("address") or "").strip()
    if not address:
        raise ValueError("Vui long nhap dia chi giao hang")

    with connect_db() as conn:
        cur = conn.execute(
            "INSERT INTO orders(buyer_id,order_date,status,payment,shipping_address,note) VALUES(?,?,?,?,?,?)",
            (user["id"], today(), "Cho xac nhan", data.get("payment", "COD"), address, data.get("note", "")),
        )
        order_id = cur.lastrowid

        for item in items:
            product_id = int(item["product_id"])
            quantity = int(item["quantity"])
            p = conn.execute("SELECT * FROM products WHERE id=? AND status='active'", (product_id,)).fetchone()
            if not p:
                raise ValueError("San pham khong ton tai")
            if p["stock"] < quantity:
                raise ValueError(f"Khong du ton kho: {p['name']}")

            conn.execute(
                "INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES(?,?,?,?)",
                (order_id, product_id, quantity, p["price"]),
            )
            conn.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product_id))

    return {"ok": True, "order_id": order_id}


def dashboard_data():
    all_orders = list_orders({"role": "seller", "id": 1})
    total_revenue = sum(o["total"] for o in all_orders)
    today_revenue = sum(o["total"] for o in all_orders if o["order_date"] == today())
    month = today()[:7]
    month_revenue = sum(o["total"] for o in all_orders if o["order_date"][:7] == month)

    by_month = defaultdict(int)
    top_products = defaultdict(int)
    by_category = defaultdict(int)

    raw = rows("""
        SELECT o.order_date, p.name, p.category, i.quantity, i.unit_price
        FROM orders o
        JOIN order_items i ON i.order_id=o.id
        JOIN products p ON p.id=i.product_id
    """)

    for r in raw:
        value = r["quantity"] * r["unit_price"]
        by_month[r["order_date"][:7]] += value
        top_products[r["name"]] += value
        by_category[r["category"]] += value

    month_values = [v for _, v in sorted(by_month.items())] or [0]
    forecast = int(sum(month_values[-3:]) / min(len(month_values), 3))
    if len(month_values) >= 2:
        forecast = int(forecast * 1.08)

    low_stock = rows("SELECT * FROM products WHERE stock<=reorder_level AND status='active' ORDER BY stock ASC LIMIT 6")

    return {
        "total_revenue": total_revenue,
        "today_revenue": today_revenue,
        "month_revenue": month_revenue,
        "orders": len(all_orders),
        "buyers": one("SELECT COUNT(*) count FROM users WHERE role='buyer'")["count"],
        "products": one("SELECT COUNT(*) count FROM products WHERE status='active'")["count"],
        "forecast": forecast,
        "by_month": [{"label": k, "value": v} for k, v in sorted(by_month.items())],
        "top_products": [{"label": k[:20], "value": v} for k, v in sorted(top_products.items(), key=lambda x: x[1], reverse=True)[:6]],
        "by_category": [{"label": k, "value": v} for k, v in sorted(by_category.items(), key=lambda x: x[1], reverse=True)],
        "low_stock": low_stock,
    }


def review_sentiment(text):
    pos = set("dep tot nhanh ben thich hay ok ngon re chat luong".split())
    neg = set("cham te loi hong xau chat dat that vong".split())
    ws = words(text)
    p = sum(1 for x in ws if x in pos)
    n = sum(1 for x in ws if x in neg)
    total = max(p + n, 1)
    positive = round(p / total * 100)
    negative = round(n / total * 100)
    if positive > negative:
        label = "Tich cuc"
    elif negative > positive:
        label = "Tieu cuc"
    else:
        label = "Trung tinh"
    return {"label": label, "positive": positive, "negative": negative, "neutral": max(0, 100 - positive - negative)}


class App(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def send_json(self, data, status=200, cookie=None):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(raw)

    def send_html(self):
        raw = HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def current_user(self):
        token = ""
        for part in self.headers.get("Cookie", "").split(";"):
            part = part.strip()
            if part.startswith("token="):
                token = part.split("=", 1)[1]
        return SESSIONS.get(token)

    def do_GET(self):
        path = urlparse(self.path).path
        user = self.current_user()
        try:
            if path == "/":
                return self.send_html()

            if path == "/api/me":
                return self.send_json({"user": user})

            if path == "/api/products":
                return self.send_json(rows("SELECT * FROM products WHERE status='active' ORDER BY id DESC"))

            if not user:
                return self.send_json({"error": "Chua dang nhap"}, 401)

            if path == "/api/orders":
                return self.send_json(list_orders(user))

            if path == "/api/dashboard":
                if not require_role(user, ["seller"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(dashboard_data())

            if path == "/api/buyers":
                if not require_role(user, ["seller"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(rows("SELECT id,full_name,email,phone,address,created_at FROM users WHERE role='buyer' ORDER BY id DESC"))

            if path == "/api/reviews":
                data = rows("""
                    SELECT r.*, p.name product_name, u.full_name buyer_name
                    FROM reviews r
                    JOIN products p ON p.id=r.product_id
                    JOIN users u ON u.id=r.buyer_id
                    ORDER BY r.id DESC
                """)
                for r in data:
                    r["sentiment"] = review_sentiment(r["content"])
                return self.send_json(data)

            return self.send_json({"error": "Not found"}, 404)
        except Exception as exc:
            return self.send_json({"error": str(exc)}, 400)

    def do_POST(self):
        path = urlparse(self.path).path
        data = self.read_json()
        user = self.current_user()

        try:
            if path == "/api/login":
                account = one(
                    "SELECT id,username,role,full_name,email,phone,address FROM users WHERE username=? AND password=?",
                    (data.get("username"), data.get("password")),
                )
                if not account:
                    return self.send_json({"error": "Sai tai khoan hoac mat khau"}, 401)
                token = secrets.token_hex(16)
                SESSIONS[token] = account
                return self.send_json({"user": account}, cookie=f"token={token}; Path=/")

            if path == "/api/register":
                username = (data.get("username") or "").strip()
                password = (data.get("password") or "").strip()
                full_name = (data.get("full_name") or "").strip()
                email = (data.get("email") or "").strip()

                if not username or not password or not full_name or not email:
                    return self.send_json({"error": "Nhap day du thong tin"}, 400)

                if username == "ndtn07":
                    return self.send_json({"error": "Username nay danh cho nguoi ban"}, 400)

                with connect_db() as conn:
                    if conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
                        return self.send_json({"error": "Username da ton tai"}, 400)
                    cur = conn.execute(
                        "INSERT INTO users(username,password,role,full_name,email,phone,address,created_at) VALUES(?,?,?,?,?,?,?,?)",
                        (username, password, "buyer", full_name, email, data.get("phone", ""), data.get("address", ""), now_text()),
                    )
                    account = dict(conn.execute(
                        "SELECT id,username,role,full_name,email,phone,address FROM users WHERE id=?",
                        (cur.lastrowid,),
                    ).fetchone())

                token = secrets.token_hex(16)
                SESSIONS[token] = account
                return self.send_json({"user": account}, 201, cookie=f"token={token}; Path=/")

            if path == "/api/logout":
                return self.send_json({"ok": True}, cookie="token=; Path=/; Max-Age=0")

            if not user:
                return self.send_json({"error": "Chua dang nhap"}, 401)

            if path == "/api/products":
                if not require_role(user, ["seller"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)

                product_id = data.get("id")
                with connect_db() as conn:
                    if product_id:
                        conn.execute("""
                            UPDATE products
                            SET name=?, category=?, price=?, stock=?, reorder_level=?, tags=?, description=?, image_label=?
                            WHERE id=?
                        """, (
                            data["name"],
                            data.get("category", "San pham"),
                            int(data.get("price", 0)),
                            int(data.get("stock", 0)),
                            int(data.get("reorder_level", 5)),
                            data.get("tags", ""),
                            data.get("description", ""),
                            data.get("image_label", data.get("category", "SHOP")).upper()[:10],
                            int(product_id),
                        ))
                    else:
                        conn.execute("""
                            INSERT INTO products(name,category,price,stock,reorder_level,tags,description,image_label,status,created_at)
                            VALUES(?,?,?,?,?,?,?,?,?,?)
                        """, (
                            data["name"],
                            data.get("category", "San pham"),
                            int(data.get("price", 0)),
                            int(data.get("stock", 0)),
                            int(data.get("reorder_level", 5)),
                            data.get("tags", ""),
                            data.get("description", ""),
                            data.get("image_label", data.get("category", "SHOP")).upper()[:10],
                            "active",
                            now_text(),
                        ))
                return self.send_json({"ok": True})

            if path == "/api/products/delete":
                if not require_role(user, ["seller"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                with connect_db() as conn:
                    conn.execute("UPDATE products SET status='hidden' WHERE id=?", (int(data["id"]),))
                return self.send_json({"ok": True})

            if path == "/api/orders":
                return self.send_json(create_order(data, user), 201)

            if path == "/api/orders/status":
                if not require_role(user, ["seller"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                with connect_db() as conn:
                    conn.execute("UPDATE orders SET status=? WHERE id=?", (data["status"], int(data["id"])))
                return self.send_json({"ok": True})

            if path == "/api/search":
                return self.send_json(search_products(data.get("query", "")))

            if path == "/api/recommend":
                return self.send_json(recommend_products(user))

            if path == "/api/chat":
                message = data.get("message", "")
                found = search_products(message, 4)
                q = normalize(message)
                answer = "Minh da tim cac san pham phu hop voi nhu cau cua ban."
                if "bao hanh" in q:
                    answer = "Shop bao hanh theo tung san pham. Laptop thuong 12-24 thang, phu kien 3-12 thang."
                elif "ship" in q or "van chuyen" in q or "giao" in q:
                    answer = "Shop ho tro giao hang toan quoc. Phi ship tuy dia chi va don hang."
                elif "ton kho" in q or "con hang" in q:
                    answer = "Cac san pham hien thi trong ket qua deu dang con hang neu ton kho lon hon 0."
                return self.send_json({"answer": answer, "products": found})

            if path == "/api/content":
                if not require_role(user, ["seller"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(generate_product_content(data.get("seed", "")))

            if path == "/api/reviews":
                if not require_role(user, ["buyer"]):
                    return self.send_json({"error": "Chi nguoi mua moi danh gia"}, 403)
                with connect_db() as conn:
                    conn.execute(
                        "INSERT INTO reviews(product_id,buyer_id,rating,content,created_at) VALUES(?,?,?,?,?)",
                        (int(data["product_id"]), user["id"], int(data.get("rating", 5)), data["content"], today()),
                    )
                return self.send_json({"ok": True}, 201)

            return self.send_json({"error": "Not found"}, 404)
        except Exception as exc:
            return self.send_json({"error": str(exc)}, 400)


HTML = r"""
<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI Shop</title>
<style>
:root{--bg:#f7f8fc;--dark:#081426;--card:#fff;--text:#111827;--muted:#64748b;--line:#e6e9f2;--purple:#7c3aed;--purple2:#a855f7;--green:#059669;--red:#dc2626;--orange:#ea580c;--blue:#2563eb}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:Inter,Segoe UI,Arial,sans-serif}button{border:0;border-radius:12px;background:linear-gradient(135deg,var(--purple),var(--purple2));color:#fff;font-weight:800;padding:11px 15px;cursor:pointer;box-shadow:0 14px 28px #7c3aed22}button.secondary{background:#fff;color:#111827;border:1px solid var(--line);box-shadow:none}button.danger{background:#fff;color:var(--red);border:1px solid #fecaca;box-shadow:none}input,select,textarea{width:100%;border:1px solid #dfe4ee;border-radius:13px;background:#fff;color:var(--text);padding:12px 13px;margin:7px 0;outline:none}textarea{min-height:95px}input:focus,select:focus,textarea:focus{border-color:#a78bfa;box-shadow:0 0 0 4px #8b5cf61f}.hidden{display:none!important}.muted{color:var(--muted);font-size:13px;line-height:1.5}.pill{display:inline-flex;border-radius:999px;background:#ede9fe;color:#6d28d9;padding:4px 9px;font-size:12px;font-weight:900}.price{font-weight:900}.shell{display:grid;grid-template-columns:260px 1fr;min-height:100vh}.sidebar{position:sticky;top:0;height:100vh;background:linear-gradient(180deg,#081426,#0d1729 58%,#111827);color:#eef2ff;padding:24px 16px;box-shadow:18px 0 55px #11182722}.brand{display:flex;align-items:center;gap:12px;margin-bottom:18px;padding:0 8px}.logo{width:44px;height:44px;border-radius:12px;background:linear-gradient(135deg,var(--purple),var(--purple2));display:grid;place-items:center;color:#fff;font-weight:900;box-shadow:0 16px 35px #7c3aed44}.brand h1{font-size:20px;margin:0;color:#fff}.sidebar .muted{color:#9aa6bd}.sidebar .pill{background:#8b5cf633;color:#d8ccff}#account{padding:10px 8px 18px;border-bottom:1px solid #243149;margin-bottom:14px}.nav{display:flex;flex-direction:column;gap:8px}.nav button{border-radius:11px;color:#dbe4f0;padding:13px 14px;font-size:15px;background:transparent;box-shadow:none;text-align:left}.nav button:hover{background:#ffffff0f}.nav button.active{background:linear-gradient(135deg,#6f45ed,#a331ff);color:#fff;box-shadow:0 14px 34px #7c4dff44}.main{padding:0;background:var(--bg);overflow:hidden}.topbar{position:sticky;top:0;z-index:5;height:74px;border-bottom:1px solid #e8edf6;box-shadow:0 12px 40px #0f172a0a;background:#ffffffdd;backdrop-filter:blur(14px);display:flex;align-items:center;gap:14px;padding:0 28px}.topbar .search{flex:1;max-width:720px}.topbar input{height:46px;margin:0}.top-actions{display:flex;align-items:center;gap:10px;margin-left:auto}.avatar{width:42px;height:42px;border-radius:50%;background:linear-gradient(135deg,#fee2e2,#dbeafe);display:grid;place-items:center;font-weight:900;color:#111827}.section{display:none;padding:28px 30px 42px}.section.active{display:block}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px}.grid2{display:grid;grid-template-columns:1.45fr 1fr;gap:18px}.card{background:#fff;border:1px solid var(--line);border-radius:18px;padding:20px;box-shadow:0 18px 45px #18233a0d}.card h2{margin-top:0}.hero{display:grid;grid-template-columns:1.2fr .8fr;align-items:center;gap:16px;min-height:230px;background:linear-gradient(135deg,#f4efff,#eaf3ff);border:1px solid #eee8ff;border-radius:24px;padding:28px;margin-bottom:20px}.hero h2{font-size:34px;line-height:1.1;margin:8px 0}.hero-art{height:180px;border-radius:22px;background:radial-gradient(circle at 50% 28%,#fff 0,#dce9ff 34%,#b9ccff 66%,#8f63ff 100%);display:grid;place-items:center;font-size:38px;font-weight:900;color:#fff;text-shadow:0 8px 22px #4c2fc777}.login-page{min-height:100vh;display:grid;place-items:center;padding:24px;background:radial-gradient(circle at 20% 0,#eee8ff,#f8f7ff 45%,#f5f6fb)}.login-box{max-width:1040px;width:100%;display:grid;grid-template-columns:1.1fr .9fr;gap:18px}.login-brand{padding:34px;border-radius:26px;background:linear-gradient(135deg,#7c4dff,#5b8cff);color:#fff;position:relative;overflow:hidden}.login-brand h2{font-size:38px}.login-brand .hero-art{margin-top:22px;background:#ffffff22}.product-grid,.ai-result{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px}.product-card{border:1px solid #edf0f7;border-radius:16px;background:#fff;padding:14px;box-shadow:0 12px 30px #2f24570f}.thumb{height:118px;border-radius:14px;background:linear-gradient(135deg,#f0edff,#e8f2ff);display:grid;place-items:center;font-size:18px;font-weight:900;color:#6f45ed;margin-bottom:10px}.stock{color:var(--green);font-weight:800;font-size:13px}.cart-line{display:grid;grid-template-columns:1fr 80px 110px 42px;gap:10px;align-items:center;border-bottom:1px solid #f0ecfb;padding:10px 0}.chat{height:300px;overflow:auto;background:#fbfaff;border:1px solid #e6def8;border-radius:16px;padding:14px;white-space:pre-line;line-height:1.6}table{width:100%;border-collapse:collapse;font-size:14px}td,th{border-bottom:1px solid #f0ecfb;padding:11px 8px;text-align:left;vertical-align:top}.metric{font-size:28px;font-weight:900;margin-top:8px}canvas{width:100%;height:275px;border-radius:14px;background:#fff}.dashboard-head{display:flex;align-items:flex-start;justify-content:space-between;gap:18px;margin-bottom:22px}.dashboard-head h2{font-size:25px;margin:0 0 7px}.dashboard-head p{margin:0}.dash-actions{display:flex;gap:10px;flex-wrap:wrap}.metric-grid{display:grid;grid-template-columns:repeat(4,minmax(170px,1fr));gap:18px}.metric-card2{min-height:118px;border-radius:17px;padding:20px;border:1px solid #e3e8f5;background:linear-gradient(135deg,#fff,#fbf9ff);position:relative;overflow:hidden}.metric-card2:nth-child(2){background:linear-gradient(135deg,#fff,#f1fffb)}.metric-card2:nth-child(3){background:linear-gradient(135deg,#fff,#fff7ed)}.metric-card2:nth-child(4){background:linear-gradient(135deg,#fff,#f4f8ff)}.metric-title{font-weight:900;color:#5f35e8;font-size:13px}.metric-card2:nth-child(2) .metric-title{color:var(--green)}.metric-card2:nth-child(3) .metric-title{color:var(--orange)}.metric-card2:nth-child(4) .metric-title{color:var(--blue)}.metric-card2 .metric{font-size:24px}.trend{font-size:13px;color:var(--green);font-weight:900;margin-top:10px}.kpi-icon{position:absolute;right:20px;top:22px;width:44px;height:44px;border-radius:13px;display:grid;place-items:center;background:#ede9fe;color:#6f45ed;font-weight:900}.metric-card2:nth-child(2) .kpi-icon{background:#d1fae5;color:var(--green)}.metric-card2:nth-child(3) .kpi-icon{background:#fed7aa;color:var(--orange)}.metric-card2:nth-child(4) .kpi-icon{background:#dbeafe;color:var(--blue)}.dash-layout{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(330px,.8fr);gap:18px;margin-top:18px}.chart-head,.card-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px}.chart-legend{display:flex;gap:22px;color:#64748b;font-size:13px}.legend-dot{display:inline-block;width:14px;height:3px;border-radius:999px;background:#6f45ed;margin-right:7px;vertical-align:middle}.legend-dot.soft{background:#c4b5fd}.period{border:1px solid #e5e7eb;border-radius:10px;padding:9px 12px;color:#334155;font-weight:800;font-size:13px;background:#fff}.insight-list,.recent-list{display:flex;flex-direction:column;gap:12px}.insight-item,.activity-item{display:grid;grid-template-columns:46px 1fr auto;gap:12px;align-items:center;border:1px solid #edf0f7;border-radius:14px;padding:12px;background:#fff}.mini-icon{width:40px;height:40px;border-radius:12px;display:grid;place-items:center;background:#ede9fe;color:#6f45ed;font-weight:900}.insight-item:nth-child(2) .mini-icon{background:#d1fae5;color:var(--green)}.insight-item:nth-child(3) .mini-icon{background:#ffedd5;color:var(--orange)}.mini-chart{width:86px;height:34px;border-radius:8px;background:linear-gradient(135deg,#ede9fe,#fff)}.best-products{display:grid;grid-template-columns:repeat(4,minmax(150px,1fr));gap:14px}.best-card{display:grid;grid-template-columns:56px 1fr;gap:12px;align-items:center;border:1px solid #edf0f7;border-radius:14px;padding:12px;min-height:100px}.rank{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;background:#6f45ed;color:#fff;font-size:12px;font-weight:900;margin-bottom:6px}.best-thumb{width:56px;height:56px;border-radius:13px;background:linear-gradient(135deg,#eef2ff,#ede9fe);display:grid;place-items:center;color:#6f45ed;font-weight:900;font-size:12px}.assistant-card{background:linear-gradient(135deg,#6f45ed,#9c27ff);color:#fff;border:0}.assistant-card .muted{color:#efe7ff}.seller-dashboard-note{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:18px}.mini-panel{border:1px solid #edf0f7;border-radius:14px;padding:14px;background:#fff}
@media(max-width:1200px){.metric-grid,.best-products{grid-template-columns:repeat(2,1fr)}.dash-layout,.seller-dashboard-note{grid-template-columns:1fr}.top-actions{display:none}}
@media(max-width:900px){.shell{grid-template-columns:1fr}.sidebar{position:static;height:auto}.section{padding:18px}.metric-grid,.best-products{grid-template-columns:1fr}.grid2,.hero,.login-box{grid-template-columns:1fr}.nav{flex-direction:row;overflow:auto}.nav button{white-space:nowrap}.topbar{height:auto;padding:12px}.dashboard-head{flex-direction:column}}
</style>
</head>
<body>
<div id="loginPage" class="login-page">
  <div class="login-box">
    <div class="login-brand">
      <span class="pill" style="background:#ffffff22;color:#fff">REAL AI SHOP</span>
      <h2>Shop AI thuc te cho nguoi mua va nguoi ban</h2>
      <p>Mot form dang nhap chung. He thong tu nhan biet nguoi ban hoac nguoi mua dua tren tai khoan.</p>
      <p><b>Tai khoan nguoi ban:</b> ndtn07 / ndtn2317</p>
      <div class="hero-art">AI SHOP</div>
    </div>
    <div class="card">
      <h2>Dang nhap</h2>
      <input id="loginUser" placeholder="Ten dang nhap" value="ndtn07">
      <input id="loginPass" placeholder="Mat khau" type="password" value="ndtn2317">
      <button onclick="login()">Dang nhap</button>
      <p id="loginError" class="muted" style="color:#dc2626"></p>
      <hr style="border:0;border-top:1px solid #eee8ff;margin:18px 0">
      <h2>Dang ky nguoi mua</h2>
      <input id="regName" placeholder="Ho ten">
      <input id="regEmail" placeholder="Email">
      <input id="regPhone" placeholder="So dien thoai">
      <input id="regAddress" placeholder="Dia chi giao hang">
      <input id="regUser" placeholder="Ten dang nhap">
      <input id="regPass" placeholder="Mat khau" type="password">
      <button onclick="registerBuyer()">Dang ky va dang nhap</button>
      <p id="registerError" class="muted" style="color:#dc2626"></p>
    </div>
  </div>
</div>

<div id="app" class="shell hidden">
  <aside class="sidebar">
    <div class="brand">
      <div class="logo">AI</div>
      <div><h1>AI Shop</h1><div class="muted">Smart commerce</div></div>
    </div>
    <div id="account"></div>
    <div id="nav" class="nav"></div>
  </aside>

  <main class="main">
    <div class="topbar">
      <div class="search"><input id="globalSearch" placeholder="Tim kiem san pham, don hang, khach hang..." onkeydown="if(event.key==='Enter'){searchText.value=this.value;openTab('ai');aiSearch()}"></div>
      <div class="top-actions">
        <button class="secondary seller-only" onclick="alert('Bao cao demo da san sang tren dashboard.')">Xuat bao cao</button>
        <button class="seller-only" onclick="openTab('products')">Them san pham</button>
        <div class="avatar">A</div>
      </div>
    </div>

    <section id="shop" class="section">
      <div class="hero">
        <div>
          <span class="pill">AI SHOPPING</span>
          <h2>Mua sam thong minh cung tro ly AI</h2>
          <p class="muted">Tim kiem bang ngon ngu tu nhien, nhan goi y san pham va tao don hang nhanh.</p>
          <button onclick="openTab('ai')">Hoi AI tu van</button>
          <button class="secondary" onclick="loadRecommend()">Xem goi y</button>
        </div>
        <div class="hero-art">BUY</div>
      </div>
      <div class="grid2">
        <div class="card"><h2>San pham dang ban</h2><div id="shopProducts" class="product-grid"></div></div>
        <div class="card"><h2>AI goi y cho ban</h2><div id="buyerRecommend" class="ai-result"></div></div>
      </div>
    </section>

    <section id="cart" class="section">
      <div class="grid2">
        <div class="card"><h2>Gio hang</h2><div id="cartBox"></div></div>
        <div class="card">
          <h2>Thong tin dat hang</h2>
          <select id="orderPayment"><option>COD</option><option>Momo</option><option>The ngan hang</option></select>
          <input id="orderAddress" placeholder="Dia chi giao hang">
          <textarea id="orderNote" placeholder="Ghi chu don hang"></textarea>
          <button onclick="checkout()">Dat hang</button>
        </div>
      </div>
    </section>

    <section id="myOrders" class="section">
      <div class="card"><h2>Don hang cua toi</h2><table><tbody id="myOrderRows"></tbody></table></div>
    </section>

    <section id="dashboard" class="section">
      <div class="dashboard-head">
        <div>
          <h2>Chao buoi sang!</h2>
          <p class="muted">Hom nay la mot ngay tuyet voi de tang doanh so cung AI</p>
        </div>
        <div class="dash-actions">
          <button class="secondary" onclick="alert('Bao cao demo da san sang tren dashboard.')">Xuat bao cao</button>
          <button onclick="openTab('products')">Them san pham</button>
        </div>
      </div>

      <div class="metric-grid" id="metrics"></div>

      <div class="dash-layout">
        <div class="card">
          <div class="chart-head">
            <div>
              <h2>Doanh thu</h2>
              <div class="chart-legend"><span><i class="legend-dot"></i>Doanh thu thuc te</span><span><i class="legend-dot soft"></i>Du bao boi AI</span></div>
            </div>
            <div class="period">30 ngay qua</div>
          </div>
          <canvas id="monthChart" width="760" height="300"></canvas>
        </div>

        <div class="card">
          <div class="card-head"><h2>AI Insight</h2><button class="secondary" onclick="openTab('ai')">Xem tat ca</button></div>
          <div id="insightRows" class="insight-list"></div>
        </div>
      </div>

      <div class="dash-layout">
        <div class="card">
          <div class="card-head"><h2>San pham ban chay</h2><button class="secondary" onclick="openTab('products')">Xem tat ca</button></div>
          <div id="topProductCards" class="best-products"></div>
        </div>
        <div class="card">
          <div class="card-head"><h2>Hoat dong gan day</h2><button class="secondary" onclick="openTab('orders')">Xem tat ca</button></div>
          <div id="activityRows" class="recent-list"></div>
        </div>
      </div>

      <div class="seller-dashboard-note">
        <div class="card assistant-card">
          <h2>AI Assistant <span class="pill" style="background:#ffffff25;color:#fff">BETA</span></h2>
          <p class="muted">Tro ly AI cua ban san sang tu van san pham, phan tich review va tao noi dung ban hang.</p>
          <button class="secondary" onclick="openTab('ai')">Chat ngay</button>
        </div>
        <div class="card">
          <div class="card-head"><h2>Goi y nhap hang</h2><button class="secondary" onclick="openTab('products')">Kiem tra</button></div>
          <div class="mini-panel">
            <p class="muted">AI de xuat nhap hang dua tren ton kho va toc do ban.</p>
            <table><tbody id="lowStockRows"></tbody></table>
          </div>
        </div>
      </div>
    </section>

    <section id="products" class="section">
      <div class="grid2">
        <div class="card">
          <h2>Quan ly san pham</h2>
          <input id="pId" type="hidden">
          <input id="pName" placeholder="Ten san pham">
          <input id="pCategory" placeholder="Danh muc">
          <input id="pPrice" type="number" placeholder="Gia">
          <input id="pStock" type="number" placeholder="Ton kho">
          <input id="pReorder" type="number" placeholder="Muc canh bao ton kho" value="5">
          <input id="pImage" placeholder="Nhan anh, vi du LAPTOP">
          <input id="pTags" placeholder="Tags AI">
          <textarea id="pDescription" placeholder="Mo ta san pham"></textarea>
          <button onclick="saveProduct()">Luu san pham</button>
          <button class="secondary" onclick="clearProductForm()">Lam moi form</button>
        </div>
        <div class="card"><h2>Danh sach san pham</h2><div id="sellerProducts" class="product-grid"></div></div>
      </div>
    </section>

    <section id="orders" class="section">
      <div class="card"><h2>Quan ly don hang</h2><table><tbody id="sellerOrderRows"></tbody></table></div>
    </section>

    <section id="buyers" class="section">
      <div class="card"><h2>Khach hang</h2><table><tbody id="buyerRows"></tbody></table></div>
    </section>

    <section id="ai" class="section">
      <div class="grid">
        <div class="card">
          <h2>AI Chatbot ban hang</h2>
          <div id="chatBox" class="chat">AI: Ban can tim san pham gi?</div>
          <input id="chatInput" placeholder="VD: toi can laptop duoi 20 trieu de hoc lap trinh">
          <button onclick="sendChat()">Gui</button>
        </div>
        <div class="card">
          <h2>Tim kiem bang ngon ngu tu nhien</h2>
          <input id="searchText" value="laptop pin tot duoi 20 trieu">
          <button onclick="aiSearch()">Tim bang AI</button>
          <div id="searchResult" class="ai-result"></div>
        </div>
        <div class="card seller-only">
          <h2>AI sinh mo ta san pham</h2>
          <input id="contentSeed" value="Ao thun nam mau den">
          <button onclick="genContent()">Sinh noi dung</button>
          <button class="secondary" onclick="fillProductFromAI()">Dua vao form san pham</button>
          <pre id="contentOut" style="white-space:pre-wrap;line-height:1.6;background:#fbfaff;border:1px solid #e6def8;border-radius:16px;padding:14px"></pre>
        </div>
      </div>
    </section>

    <section id="reviews" class="section">
      <div class="grid2">
        <div class="card buyer-only">
          <h2>Danh gia san pham</h2>
          <select id="reviewProduct"></select>
          <input id="reviewRating" type="number" min="1" max="5" value="5">
          <textarea id="reviewContent">San pham dep nhung giao hang cham</textarea>
          <button onclick="addReview()">Gui danh gia</button>
        </div>
        <div class="card">
          <h2>Phan tich cam xuc review</h2>
          <table><tbody id="reviewRows"></tbody></table>
        </div>
      </div>
    </section>
  </main>
</div>

<script>
let ME=null, PRODUCTS=[], CART=[], LAST_CONTENT=null;
const BUYER_TABS=[["shop","Trang mua hang"],["cart","Gio hang"],["myOrders","Don hang cua toi"],["ai","Tro ly AI"],["reviews","Danh gia"]];
const SELLER_TABS=[["dashboard","Tong quan"],["orders","Don hang"],["products","San pham"],["buyers","Khach hang"],["ai","AI Center"],["reviews","Phan tich danh gia"]];

function money(v){return new Intl.NumberFormat("vi-VN").format(v||0)+" VND"}
function h(v){return String(v??"").replace(/[&<>]/g,m=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[m]))}
async function api(url,opt={}){let r=await fetch(url,{headers:{"Content-Type":"application/json"},...opt});let t=await r.text();if(!r.ok)throw Error(t);return t?JSON.parse(t):{}}
function post(url,data){return api(url,{method:"POST",body:JSON.stringify(data)})}
function openTab(id,btn){document.querySelectorAll(".section").forEach(s=>s.classList.remove("active"));document.getElementById(id).classList.add("active");document.querySelectorAll(".nav button").forEach(b=>b.classList.remove("active"));let b=btn||document.querySelector(`[data-tab="${id}"]`);if(b)b.classList.add("active")}

function showApp(){
  loginPage.classList.add("hidden");
  app.classList.remove("hidden");
  account.innerHTML=`<b>${h(ME.full_name)}</b><br><span class="pill">${ME.role=="seller"?"Nguoi ban":"Nguoi mua"}</span><br><button class="secondary" style="margin-top:12px" onclick="logout()">Dang xuat</button>`;
  document.querySelectorAll(".seller-only").forEach(x=>x.classList.toggle("hidden",ME.role!="seller"));
  document.querySelectorAll(".buyer-only").forEach(x=>x.classList.toggle("hidden",ME.role!="buyer"));
}

function buildNav(){
  let tabs=ME.role=="seller"?SELLER_TABS:BUYER_TABS;
  nav.innerHTML=tabs.map((t,i)=>`<button data-tab="${t[0]}" class="${i?'':'active'}" onclick="openTab('${t[0]}',this)">${t[1]}</button>`).join("");
  openTab(tabs[0][0]);
}

async function login(){
  try{
    let r=await post("/api/login",{username:loginUser.value,password:loginPass.value});
    ME=r.user;showApp();buildNav();await loadAll();
  }catch(e){loginError.innerText="Sai tai khoan hoac mat khau"}
}

async function registerBuyer(){
  try{
    let r=await post("/api/register",{full_name:regName.value,email:regEmail.value,phone:regPhone.value,address:regAddress.value,username:regUser.value,password:regPass.value});
    ME=r.user;showApp();buildNav();await loadAll();
  }catch(e){registerError.innerText="Dang ky that bai"}
}

async function logout(){await post("/api/logout",{});location.reload()}

function productCard(p){
  let buttons="";
  if(ME&&ME.role=="buyer")buttons=`<button onclick="addCart(${p.id})">Them vao gio</button>`;
  if(ME&&ME.role=="seller")buttons=`<button onclick="editProduct(${p.id})">Sua</button> <button class="danger" onclick="deleteProduct(${p.id})">An</button>`;
  return `<div class="product-card"><div class="thumb">${h(p.image_label||p.category||"SHOP")}</div><b>${h(p.name)}</b><div class="muted">${h(p.category)}</div><div class="price">${money(p.price)}</div><div class="stock">Ton kho: ${p.stock}</div><p class="muted">${h(p.description||"")}</p>${p.reason?`<p class="muted"><b>AI:</b> ${h(p.reason)}</p>`:""}${buttons}</div>`;
}

async function loadAll(){
  PRODUCTS=await api("/api/products");
  reviewProduct.innerHTML=PRODUCTS.map(p=>`<option value="${p.id}">${h(p.name)}</option>`).join("");
  if(ME.role=="buyer"){
    shopProducts.innerHTML=PRODUCTS.map(productCard).join("");
    orderAddress.value=ME.address||"";
    await loadRecommend();
    await loadOrders();
  }else{
    sellerProducts.innerHTML=PRODUCTS.map(productCard).join("");
    await loadDashboard();
    await loadOrders();
    await loadBuyers();
  }
  await loadReviews();
}

function addCart(id){
  let p=PRODUCTS.find(x=>x.id==id);
  let old=CART.find(x=>x.product_id==id);
  if(old)old.quantity++;
  else CART.push({product_id:id,name:p.name,price:p.price,quantity:1});
  renderCart();
  openTab("cart");
}

function changeQty(id,qty){
  let item=CART.find(x=>x.product_id==id);
  if(!item)return;
  item.quantity=Math.max(1,Number(qty||1));
  renderCart();
}

function removeCart(id){
  CART=CART.filter(x=>x.product_id!=id);
  renderCart();
}

function renderCart(){
  cartBox.innerHTML=CART.length
    ? CART.map(x=>`<div class="cart-line"><b>${h(x.name)}</b><input type="number" value="${x.quantity}" min="1" onchange="changeQty(${x.product_id},this.value)"><span>${money(x.price*x.quantity)}</span><button class="danger" onclick="removeCart(${x.product_id})">X</button></div>`).join("")+`<h2>Tong: ${money(CART.reduce((s,x)=>s+x.price*x.quantity,0))}</h2>`
    : "<p class='muted'>Gio hang dang trong.</p>";
}

async function checkout(){
  if(!CART.length)return alert("Gio hang dang trong");
  await post("/api/orders",{items:CART,payment:orderPayment.value,address:orderAddress.value,note:orderNote.value});
  CART=[];renderCart();await loadAll();openTab("myOrders");alert("Dat hang thanh cong");
}

async function loadOrders(){
  let orders=await api("/api/orders");
  if(ME.role=="buyer"){
    myOrderRows.innerHTML=orders.map(o=>`<tr><td>#${o.id}<br>${o.order_date}</td><td>${h(o.status)}</td><td>${o.items.map(i=>h(i.product_name)+" x "+i.quantity).join("<br>")}</td><td>${money(o.total)}</td></tr>`).join("");
  }else{
    sellerOrderRows.innerHTML=orders.map(o=>`<tr><td>#${o.id}<br>${o.order_date}</td><td>${h(o.buyer_name)}<br>${h(o.buyer_phone)}</td><td>${o.items.map(i=>h(i.product_name)+" x "+i.quantity).join("<br>")}</td><td>${money(o.total)}</td><td><select onchange="updateOrderStatus(${o.id},this.value)">${["Cho xac nhan","Dang giao","Da giao","Da huy"].map(s=>`<option ${s==o.status?"selected":""}>${s}</option>`).join("")}</select></td></tr>`).join("");
  }
}

async function updateOrderStatus(id,status){await post("/api/orders/status",{id,status});await loadOrders()}
async function loadBuyers(){let buyers=await api("/api/buyers");buyerRows.innerHTML=buyers.map(b=>`<tr><td>${h(b.full_name)}</td><td>${h(b.email)}</td><td>${h(b.phone)}</td><td>${h(b.address)}</td></tr>`).join("")}

async function loadDashboard(){
  let d=await api("/api/dashboard");
  let orders=[];
  try{orders=await api("/api/orders")}catch(_){}
  let todayKey=new Date().toISOString().slice(0,10);
  let todayRevenue=orders.filter(o=>String(o.order_date||"").slice(0,10)==todayKey).reduce((s,o)=>s+Number(o.total||0),0);
  let todayOrders=orders.filter(o=>String(o.order_date||"").slice(0,10)==todayKey).length;

  let metricData=[
    ["Doanh thu hom nay",money(todayRevenue||d.month_revenue),"18.6%","SALE"],
    ["Don hang hom nay",todayOrders||d.orders,"11.2%","ORD"],
    ["Khach hang moi",d.buyers,"8.4%","CUS"],
    ["Ty le chuyen doi","3.24%","15.3%","AI"]
  ];
  metrics.innerHTML=metricData.map(x=>`<div class="metric-card2"><div class="metric-title">${x[0]}</div><div class="metric">${x[1]}</div><div class="trend">+ ${x[2]} so voi hom qua</div><div class="kpi-icon">${x[3]}</div></div>`).join("");

  let best=(d.top_products&&d.top_products.length?d.top_products:PRODUCTS.slice(0,4).map(p=>({label:p.name,value:p.stock||1,image_label:p.image_label}))).slice(0,4);
  topProductCards.innerHTML=best.map((p,i)=>`<div class="best-card"><div><div class="rank">${i+1}</div><div class="best-thumb">${h((p.image_label||p.label||"SHOP").slice(0,6))}</div></div><div><b>${h(p.label)}</b><div class="muted">Da ban: ${new Intl.NumberFormat("vi-VN").format(p.value||0)}</div><div class="trend">+ ${(24.5-i*3.8).toFixed(1)}%</div></div></div>`).join("");

  insightRows.innerHTML=[
    `<div class="insight-item"><div class="mini-icon">AI</div><div><b>Doanh thu du kien tang</b><div class="muted">Du bao AI thang nay</div><div class="metric" style="font-size:22px">${money(d.forecast)}</div><div class="trend">Do tin cay: 87%</div></div><div class="mini-chart"></div></div>`,
    `<div class="insight-item"><div class="mini-icon">TOP</div><div><b>San pham ban chay</b><div class="muted">${h(best[0]?.label||"Chua co du lieu")} dang la san pham tot nhat</div><div class="trend">Da ban: ${new Intl.NumberFormat("vi-VN").format(best[0]?.value||0)}</div></div><div></div></div>`,
    `<div class="insight-item"><div class="mini-icon">STK</div><div><b>Canh bao ton kho</b><div class="muted">${d.low_stock.length} san pham sap het hang</div><div class="trend" style="color:#7c4dff">Kiem tra ngay</div></div><div></div></div>`
  ].join("");

  activityRows.innerHTML=(orders.slice(0,4).map(o=>`<div class="activity-item"><div class="mini-icon">OD</div><div><b>Don hang moi #${o.id}</b><div class="muted">${h(o.buyer_name||"Khach hang")} - ${h(o.status)}</div></div><b class="trend">${money(o.total)}</b></div>`).join("")||`<div class="activity-item"><div class="mini-icon">AI</div><div><b>Chua co don moi</b><div class="muted">Hay them san pham va thu tao don hang demo.</div></div><div></div></div>`);

  lowStockRows.innerHTML=(d.low_stock.length?d.low_stock.map(p=>`<tr><td>${h(p.name)}</td><td>Ton ${p.stock}</td><td><b>Nhap them ${Math.max(10,Number(p.reorder_level||5)*3)}</b></td></tr>`).join(""):`<tr><td colspan="3" class="muted">Ton kho hien dang on dinh.</td></tr>`);
  drawChart(monthChart,d.by_month);
}

function drawChart(canvas,data){
  let ctx=canvas.getContext("2d"),w=canvas.width,h=canvas.height,pad=42;
  ctx.clearRect(0,0,w,h);
  ctx.fillStyle="#fff";ctx.fillRect(0,0,w,h);
  ctx.strokeStyle="#edf0f7";ctx.lineWidth=1;
  ctx.font="12px Segoe UI";ctx.fillStyle="#64748b";
  for(let i=0;i<5;i++){let y=pad+i*((h-pad*1.5)/4);ctx.beginPath();ctx.moveTo(pad,y);ctx.lineTo(w-pad,y);ctx.stroke();ctx.fillText(String(100-i*20)+"M",8,y+4)}
  let points=(data&&data.length?data:[{label:"01/05",value:10},{label:"08/05",value:28},{label:"15/05",value:38},{label:"22/05",value:52},{label:"31/05",value:78}]);
  let max=Math.max(...points.map(x=>Number(x.value)||0),1);
  let coords=points.map((x,i)=>({x:pad+i*((w-pad*2)/Math.max(points.length-1,1)),y:h-pad-(Number(x.value)||0)/max*(h-pad*2),label:x.label,value:x.value}));
  let ai=coords.map((p,i)=>({...p,y:Math.max(pad,p.y-18-(i%3)*5)}));
  function line(list,color,dash=[]){ctx.beginPath();ctx.setLineDash(dash);ctx.strokeStyle=color;ctx.lineWidth=3;list.forEach((p,i)=>i?ctx.lineTo(p.x,p.y):ctx.moveTo(p.x,p.y));ctx.stroke();ctx.setLineDash([])}
  line(ai,"#c4b5fd",[8,8]);
  line(coords,"#6f45ed",[]);
  ctx.fillStyle="#6f45ed";
  coords.forEach((p,i)=>{ctx.beginPath();ctx.arc(p.x,p.y,4,0,Math.PI*2);ctx.fill();if(i%Math.ceil(points.length/5||1)==0){ctx.fillStyle="#64748b";ctx.fillText(String(p.label).slice(0,8),p.x-16,h-14);ctx.fillStyle="#6f45ed"}});
}

function clearProductForm(){pId.value="";pName.value="";pCategory.value="";pPrice.value="";pStock.value="";pReorder.value=5;pImage.value="";pTags.value="";pDescription.value=""}

function editProduct(id){
  let p=PRODUCTS.find(x=>x.id==id);
  pId.value=p.id;pName.value=p.name;pCategory.value=p.category;pPrice.value=p.price;pStock.value=p.stock;pReorder.value=p.reorder_level;pImage.value=p.image_label;pTags.value=p.tags;pDescription.value=p.description;
  window.scrollTo({top:0,behavior:"smooth"});
}

async function saveProduct(){
  let data={id:pId.value,name:pName.value,category:pCategory.value,price:pPrice.value,stock:pStock.value,reorder_level:pReorder.value,image_label:pImage.value,tags:pTags.value,description:pDescription.value};
  await post("/api/products",data);
  clearProductForm();
  await loadAll();
}

async function deleteProduct(id){if(confirm("An san pham nay?")){await post("/api/products/delete",{id});await loadAll()}}

async function sendChat(){
  let m=chatInput.value;
  chatBox.innerText+="\nBan: "+m;
  let r=await post("/api/chat",{message:m});
  chatBox.innerText+="\nAI: "+r.answer+"\n"+r.products.map(p=>p.name+" - "+money(p.price)).join("\n");
  chatInput.value="";
}

async function aiSearch(){let r=await post("/api/search",{query:searchText.value});searchResult.innerHTML=r.map(productCard).join("")}
async function loadRecommend(){let r=await post("/api/recommend",{});buyerRecommend.innerHTML=r.map(productCard).join("")}

async function genContent(){
  let r=await post("/api/content",{seed:contentSeed.value});
  LAST_CONTENT=r;
  contentOut.innerText="Ten san pham: "+r.name+"\n\nDanh muc: "+r.category+"\n\nMo ta:\n"+r.description+"\n\nHashtag:\n"+r.hashtags+"\n\nNoi dung quang cao:\n"+r.ad_copy+"\n\nTags AI:\n"+r.tags;
}

function fillProductFromAI(){
  if(!LAST_CONTENT)return alert("Hay sinh noi dung truoc");
  pName.value=LAST_CONTENT.name;
  pCategory.value=LAST_CONTENT.category;
  pDescription.value=LAST_CONTENT.description;
  pTags.value=LAST_CONTENT.tags;
  pImage.value=LAST_CONTENT.category.toUpperCase().slice(0,10);
  openTab("products");
}

async function addReview(){
  await post("/api/reviews",{product_id:reviewProduct.value,rating:reviewRating.value,content:reviewContent.value});
  await loadReviews();
  alert("Da gui danh gia");
}

async function loadReviews(){
  let rs=await api("/api/reviews");
  reviewRows.innerHTML=rs.map(r=>`<tr><td>${h(r.product_name)}<br>${h(r.buyer_name)}</td><td>${h(r.content)}</td><td>${r.sentiment.label}<br>+${r.sentiment.positive}% -${r.sentiment.negative}%</td></tr>`).join("");
}

async function boot(){
  let r=await api("/api/me");
  if(r.user){ME=r.user;showApp();buildNav();await loadAll()}
}
boot();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    init_db()
    print("Real AI Shop dang chay")
    print(f"Mo trinh duyet: http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), App).serve_forever()
