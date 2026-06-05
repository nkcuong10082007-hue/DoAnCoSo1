from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from datetime import date
from collections import Counter, defaultdict
import json
import math
import re
import secrets
import sqlite3


HOST = "127.0.0.1"
PORT = 8000
DB = "ai_shop.db"
SESSIONS = {}


def connect_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def rows(sql, params=()):
    with connect_db() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def row(sql, params=()):
    with connect_db() as conn:
        r = conn.execute(sql, params).fetchone()
        return dict(r) if r else None


def today():
    return date.today().isoformat()


def init_db():
    with connect_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                segment TEXT NOT NULL DEFAULT 'Moi'
            );

            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL,
                full_name TEXT NOT NULL,
                customer_id INTEGER,
                FOREIGN KEY(customer_id) REFERENCES customers(id)
            );

            CREATE TABLE IF NOT EXISTS products(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price INTEGER NOT NULL,
                stock INTEGER NOT NULL,
                reorder_level INTEGER NOT NULL DEFAULT 10,
                tags TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS orders(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                user_id INTEGER,
                order_date TEXT NOT NULL,
                status TEXT NOT NULL,
                payment TEXT NOT NULL DEFAULT 'COD',
                FOREIGN KEY(customer_id) REFERENCES customers(id),
                FOREIGN KEY(user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS order_items(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price INTEGER NOT NULL,
                FOREIGN KEY(order_id) REFERENCES orders(id),
                FOREIGN KEY(product_id) REFERENCES products(id)
            );

            CREATE TABLE IF NOT EXISTS reviews(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                customer_id INTEGER NOT NULL,
                rating INTEGER NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(product_id) REFERENCES products(id),
                FOREIGN KEY(customer_id) REFERENCES customers(id)
            );
            """
        )

        if conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] > 0:
            return

        customers = [
            ("Nguyen Minh Anh", "minhanh@example.com", "Sinh vien"),
            ("Tran Quoc Bao", "bao@example.com", "Lap trinh vien"),
            ("Le Hoang Linh", "linh@example.com", "Van phong"),
            ("Khach Demo", "customer@example.com", "Demo"),
        ]
        conn.executemany("INSERT INTO customers(name,email,segment) VALUES(?,?,?)", customers)

        users = [
            ("admin", "admin123", "admin", "Quan tri vien", None),
            ("staff", "staff123", "staff", "Nhan vien ban hang", None),
            ("customer", "customer123", "customer", "Khach Demo", 4),
        ]
        conn.executemany("INSERT INTO users(username,password,role,full_name,customer_id) VALUES(?,?,?,?,?)", users)

        products = [
            ("Laptop Dell Inspiron 15", "Laptop", 15990000, 20, 5, "laptop dell sinh vien lap trinh pin tot", "Laptop hoc lap trinh, SSD 512GB."),
            ("Laptop ASUS Vivobook OLED", "Laptop", 18990000, 15, 5, "laptop asus oled thiet ke hoc tap", "Man hinh dep, phu hop sinh vien."),
            ("MacBook Air M2", "Laptop", 24990000, 8, 4, "macbook apple lap trinh pin trau", "May mong nhe, pin lau."),
            ("Ban phim co Keychron K2", "Phu kien", 2190000, 35, 10, "ban phim co bluetooth coder gaming", "Ban phim co khong day."),
            ("Chuot Logitech MX Master", "Phu kien", 2490000, 22, 8, "chuot logitech van phong thiet ke", "Chuot cong thai hoc."),
            ("Tai nghe Bluetooth Sony", "Am thanh", 2990000, 26, 8, "tai nghe bluetooth chong on hoc online", "Tai nghe pin tot, chong on."),
            ("Ao thun nam oversize den", "Thoi trang", 199000, 90, 20, "ao thun nam oversize den cotton", "Ao cotton form rong."),
            ("Giay sneaker trang basic", "Thoi trang", 690000, 45, 12, "giay sneaker trang di hoc di choi", "Giay sneaker toi gian."),
            ("Binh nuoc giu nhiet 750ml", "Gia dung", 249000, 10, 15, "binh nuoc giu nhiet hoc sinh van phong", "Giu nong lanh lau."),
            ("Den ban LED thong minh", "Gia dung", 450000, 18, 8, "den ban led hoc tap cam ung", "Nhieu muc anh sang."),
        ]
        conn.executemany(
            "INSERT INTO products(name,category,price,stock,reorder_level,tags,description) VALUES(?,?,?,?,?,?,?)",
            products,
        )

        sample_orders = [
            (1, 2, "2026-01-12", [(1, 1), (4, 1)]),
            (2, 2, "2026-02-18", [(2, 1), (5, 1)]),
            (3, 2, "2026-03-20", [(6, 2), (10, 1)]),
            (4, 2, "2026-04-15", [(7, 5), (8, 1)]),
            (4, 2, "2026-05-10", [(1, 1), (6, 1)]),
        ]
        for customer_id, user_id, order_date, items in sample_orders:
            cur = conn.execute(
                "INSERT INTO orders(customer_id,user_id,order_date,status,payment) VALUES(?,?,?,?,?)",
                (customer_id, user_id, order_date, "Hoan thanh", "COD"),
            )
            for product_id, quantity in items:
                p = conn.execute("SELECT price FROM products WHERE id=?", (product_id,)).fetchone()
                conn.execute(
                    "INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES(?,?,?,?)",
                    (cur.lastrowid, product_id, quantity, p["price"]),
                )
                conn.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product_id))

        reviews = [
            (1, 1, 5, "May dep, chay nhanh, pin ben", "2026-05-01"),
            (2, 2, 4, "San pham tot nhung giao hang cham", "2026-05-05"),
            (8, 4, 2, "Giay dep nhung size chat va giao cham", "2026-05-12"),
        ]
        conn.executemany(
            "INSERT INTO reviews(product_id,customer_id,rating,content,created_at) VALUES(?,?,?,?,?)",
            reviews,
        )


def norm(text):
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def tokens(text):
    stop = set("toi can muon mua cho de va voi duoi tren san pham hang gia la co khong trieu hoc".split())
    return [w for w in re.findall(r"[a-z0-9]+", norm(text)) if len(w) > 1 and w not in stop]


def budget(text):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(trieu|tr|m)", norm(text))
    if m:
        return int(float(m.group(1).replace(",", ".")) * 1000000)
    return None


def score_text(query, doc):
    a = Counter(tokens(query))
    b = Counter(tokens(doc))
    if not a or not b:
        return 0
    common = set(a) & set(b)
    top = sum(a[x] * b[x] for x in common)
    bot = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return top / bot if bot else 0


def search_products(query, limit=6):
    max_price = budget(query)
    result = []
    for p in rows("SELECT * FROM products"):
        doc = f"{p['name']} {p['category']} {p['tags']} {p['description']}"
        s = score_text(query, doc)
        if max_price and p["price"] <= max_price:
            s += 0.45
        if max_price and "duoi" in norm(query) and p["price"] > max_price:
            s -= 0.5
        if p["stock"] <= 0:
            s -= 0.3
        if s > 0:
            p["ai_score"] = round(s, 3)
            p["reason"] = "Phu hop voi nhu cau va ngan sach ban nhap."
            result.append(p)
    result.sort(key=lambda x: x["ai_score"], reverse=True)
    return result[:limit]


def recommend(customer_id, limit=6):
    bought = rows(
        """
        SELECT DISTINCT p.category, p.tags
        FROM orders o
        JOIN order_items i ON i.order_id=o.id
        JOIN products p ON p.id=i.product_id
        WHERE o.customer_id=?
        """,
        (customer_id,),
    )
    profile = " ".join([f"{x['category']} {x['tags']}" for x in bought])
    if not profile:
        profile = row("SELECT segment FROM customers WHERE id=?", (customer_id,))["segment"]
    products = rows(
        """
        SELECT * FROM products
        WHERE id NOT IN (
            SELECT product_id FROM order_items i JOIN orders o ON o.id=i.order_id WHERE o.customer_id=?
        )
        """,
        (customer_id,),
    )
    result = []
    for p in products:
        doc = f"{p['name']} {p['category']} {p['tags']} {p['description']}"
        s = score_text(profile, doc)
        if s == 0:
            s = 0.1
        p["ai_score"] = round(s, 3)
        p["reason"] = "Khach hang co hanh vi/nhu cau gan giong thuong mua san pham nay."
        result.append(p)
    result.sort(key=lambda x: (x["ai_score"], x["stock"]), reverse=True)
    return result[:limit]


def sentiment(text):
    pos_words = "dep tot nhanh ben thich hay ok ngon re chat luong".split()
    neg_words = "cham te loi hong xau chat dat that vong".split()
    t = tokens(text)
    pos = sum(1 for x in t if x in pos_words)
    neg = sum(1 for x in t if x in neg_words)
    total = max(pos + neg, 1)
    positive = round(pos / total * 100)
    negative = round(neg / total * 100)
    if positive > negative:
        label = "Tich cuc"
    elif negative > positive:
        label = "Tieu cuc"
    else:
        label = "Trung tinh"
    return {"label": label, "positive": positive, "negative": negative, "neutral": max(0, 100 - positive - negative)}


def grouped_orders(user):
    where = ""
    params = []
    if user["role"] == "customer":
        where = "WHERE o.customer_id=?"
        params.append(user["customer_id"])
    data = rows(
        f"""
        SELECT o.id,o.order_date,o.status,o.payment,c.name customer_name,
               p.name product_name,i.quantity,i.unit_price
        FROM orders o
        JOIN customers c ON c.id=o.customer_id
        JOIN order_items i ON i.order_id=o.id
        JOIN products p ON p.id=i.product_id
        {where}
        ORDER BY o.id DESC
        """,
        params,
    )
    grouped = {}
    for r in data:
        grouped.setdefault(
            r["id"],
            {
                "id": r["id"],
                "order_date": r["order_date"],
                "status": r["status"],
                "payment": r["payment"],
                "customer_name": r["customer_name"],
                "items": [],
                "total": 0,
            },
        )
        grouped[r["id"]]["items"].append({"name": r["product_name"], "quantity": r["quantity"]})
        grouped[r["id"]]["total"] += r["quantity"] * r["unit_price"]
    return list(grouped.values())


def analytics():
    order_data = grouped_orders({"role": "admin", "customer_id": None})
    total = sum(o["total"] for o in order_data)
    by_month = defaultdict(int)
    top = defaultdict(int)
    category = defaultdict(int)
    raw = rows(
        """
        SELECT o.order_date,p.name,p.category,i.quantity,i.unit_price
        FROM orders o JOIN order_items i ON i.order_id=o.id JOIN products p ON p.id=i.product_id
        """
    )
    for r in raw:
        money = r["quantity"] * r["unit_price"]
        by_month[r["order_date"][:7]] += money
        top[r["name"]] += money
        category[r["category"]] += money
    month_values = list(by_month.values()) or [0]
    forecast = int(sum(month_values[-3:]) / min(len(month_values), 3))
    return {
        "total": total,
        "orders": len(order_data),
        "avg": int(total / len(order_data)) if order_data else 0,
        "forecast": forecast,
        "by_month": [{"label": k, "value": v} for k, v in sorted(by_month.items())],
        "top": [{"label": k[:18], "value": v} for k, v in sorted(top.items(), key=lambda x: x[1], reverse=True)[:6]],
        "category": [{"label": k, "value": v} for k, v in sorted(category.items(), key=lambda x: x[1], reverse=True)],
    }


def inventory():
    result = []
    for p in rows("SELECT * FROM products ORDER BY stock ASC"):
        sold = row("SELECT COALESCE(SUM(quantity),0) qty FROM order_items WHERE product_id=?", (p["id"],))["qty"]
        forecast_7 = max(1, int(sold / 30 * 7))
        if p["stock"] <= p["reorder_level"] or p["stock"] < forecast_7:
            result.append(
                {
                    "name": p["name"],
                    "stock": p["stock"],
                    "forecast_7": forecast_7,
                    "suggest": max(p["reorder_level"] * 2, forecast_7 + 10),
                }
            )
    return result


def generate_product_content(seed):
    seed = (seed or "").strip()
    if not seed:
        seed = "San pham moi"
    clean = seed.title()
    key = normalize(seed)
    hashtags = ["#AIShop", "#MuaSamThongMinh", "#HangMoiVe"]
    benefits = ["thiet ke hien dai", "de su dung", "gia hop ly"]
    category = "San pham"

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
        "name": f"{clean} chinh hang",
        "category": category,
        "description": f"{clean} la lua chon phu hop cho khach hang can {benefits[0]}, {benefits[1]} va {benefits[2]}. San pham duoc AI Shop goi y dua tren nhu cau mua sam pho bien.",
        "hashtags": " ".join(hashtags),
        "ad_copy": f"Trai nghiem ngay {clean} tai AI Shop. Hang san co, gia tot, tu van nhanh va goi y san pham bang AI.",
        "tags": f"{normalize(seed)} {category.lower()} {' '.join(benefits)}",
    }


def create_sale(data, user):
    items = data.get("items", [])
    if not items:
        raise ValueError("Gio hang dang trong")
    customer_id = int(data["customer_id"])
    with connect_db() as conn:
        cur = conn.execute(
            "INSERT INTO orders(customer_id,user_id,order_date,status,payment) VALUES(?,?,?,?,?)",
            (customer_id, user["id"], today(), "Hoan thanh", data.get("payment", "COD")),
        )
        order_id = cur.lastrowid
        for item in items:
            product_id = int(item["product_id"])
            quantity = int(item["quantity"])
            p = conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
            if not p:
                raise ValueError("Khong tim thay san pham")
            if p["stock"] < quantity:
                raise ValueError(f"Khong du ton kho: {p['name']}")
            conn.execute(
                "INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES(?,?,?,?)",
                (order_id, product_id, quantity, p["price"]),
            )
            conn.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product_id))
    return {"ok": True, "order_id": order_id}


def role_ok(user, roles):
    return user and user["role"] in roles


class App(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def current_user(self):
        cookie = self.headers.get("Cookie", "")
        token = ""
        for part in cookie.split(";"):
            part = part.strip()
            if part.startswith("token="):
                token = part.split("=", 1)[1]
        return SESSIONS.get(token)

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

    def do_GET(self):
        path = urlparse(self.path).path
        user = self.current_user()
        try:
            if path == "/":
                raw = HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if path == "/api/me":
                return self.send_json({"user": user})
            if not user:
                return self.send_json({"error": "Chua dang nhap"}, 401)
            if path == "/api/products":
                return self.send_json(rows("SELECT * FROM products ORDER BY id DESC"))
            if path == "/api/customers":
                if user["role"] == "customer":
                    return self.send_json([row("SELECT * FROM customers WHERE id=?", (user["customer_id"],))])
                return self.send_json(rows("SELECT * FROM customers ORDER BY id DESC"))
            if path == "/api/orders":
                return self.send_json(grouped_orders(user))
            if path == "/api/users":
                if not role_ok(user, ["admin"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(rows("SELECT id,username,role,full_name,customer_id FROM users ORDER BY id DESC"))
            if path == "/api/analytics":
                if not role_ok(user, ["admin", "staff"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(analytics())
            if path == "/api/inventory":
                if not role_ok(user, ["admin", "staff"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(inventory())
            if path == "/api/reviews":
                data = rows(
                    "SELECT r.*,p.name product_name,c.name customer_name FROM reviews r JOIN products p ON p.id=r.product_id JOIN customers c ON c.id=r.customer_id ORDER BY r.id DESC"
                )
                if user["role"] == "customer":
                    data = [x for x in data if x["customer_id"] == user["customer_id"]]
                for x in data:
                    x["sentiment"] = sentiment(x["content"])
                return self.send_json(data)
            self.send_json({"error": "Not found"}, 404)
        except Exception as e:
            self.send_json({"error": str(e)}, 400)

    def do_POST(self):
        path = urlparse(self.path).path
        data = self.read_json()
        user = self.current_user()
        try:
            if path == "/api/login":
                account = row(
                    "SELECT id,username,role,full_name,customer_id FROM users WHERE username=? AND password=?",
                    (data.get("username"), data.get("password")),
                )
                if not account:
                    return self.send_json({"error": "Sai tai khoan hoac mat khau"}, 401)
                token = secrets.token_hex(16)
                SESSIONS[token] = account
                return self.send_json({"user": account}, cookie=f"token={token}; Path=/")

            if path == "/api/register":
                username = data.get("username", "").strip()
                password = data.get("password", "").strip()
                name = data.get("name", "").strip()
                email = data.get("email", "").strip()
                if not username or not password or not name or not email:
                    return self.send_json({"error": "Nhap du ho ten, email, username, password"}, 400)
                with connect_db() as conn:
                    if conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
                        return self.send_json({"error": "Username da ton tai"}, 400)
                    if conn.execute("SELECT id FROM customers WHERE email=?", (email,)).fetchone():
                        return self.send_json({"error": "Email da ton tai"}, 400)
                    c = conn.execute(
                        "INSERT INTO customers(name,email,segment) VALUES(?,?,?)",
                        (name, email, data.get("segment", "Khach online")),
                    )
                    u = conn.execute(
                        "INSERT INTO users(username,password,role,full_name,customer_id) VALUES(?,?,?,?,?)",
                        (username, password, "customer", name, c.lastrowid),
                    )
                    account = dict(
                        conn.execute(
                            "SELECT id,username,role,full_name,customer_id FROM users WHERE id=?",
                            (u.lastrowid,),
                        ).fetchone()
                    )
                token = secrets.token_hex(16)
                SESSIONS[token] = account
                return self.send_json({"user": account}, 201, cookie=f"token={token}; Path=/")

            if path == "/api/logout":
                return self.send_json({"ok": True}, cookie="token=; Path=/; Max-Age=0")
            if not user:
                return self.send_json({"error": "Chua dang nhap"}, 401)

            if path == "/api/products":
                if not role_ok(user, ["admin", "staff"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                with connect_db() as conn:
                    conn.execute(
                        "INSERT INTO products(name,category,price,stock,reorder_level,tags,description) VALUES(?,?,?,?,?,?,?)",
                        (
                            data["name"],
                            data.get("category", "San pham"),
                            int(data.get("price", 0)),
                            int(data.get("stock", 0)),
                            int(data.get("reorder_level", 10)),
                            data.get("tags", ""),
                            data.get("description", ""),
                        ),
                    )
                return self.send_json({"ok": True}, 201)
            if path == "/api/customers":
                if not role_ok(user, ["admin", "staff"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                with connect_db() as conn:
                    conn.execute(
                        "INSERT INTO customers(name,email,segment) VALUES(?,?,?)",
                        (data["name"], data["email"], data.get("segment", "Moi")),
                    )
                return self.send_json({"ok": True}, 201)
            if path == "/api/users":
                if not role_ok(user, ["admin"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                with connect_db() as conn:
                    conn.execute(
                        "INSERT INTO users(username,password,role,full_name,customer_id) VALUES(?,?,?,?,?)",
                        (data["username"], data["password"], data["role"], data["full_name"], data.get("customer_id") or None),
                    )
                return self.send_json({"ok": True}, 201)
            if path == "/api/sale":
                if not role_ok(user, ["admin", "staff"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(create_sale(data, user), 201)
            if path == "/api/search":
                return self.send_json(search_products(data.get("query", "")))
            if path == "/api/recommend":
                customer_id = user["customer_id"] if user["role"] == "customer" else int(data.get("customer_id"))
                return self.send_json(recommend(customer_id))
            if path == "/api/chat":
                query = data.get("message", "")
                found = search_products(query, 3)
                answer = "Minh goi y cac san pham phu hop duoi day."
                if "bao hanh" in norm(query):
                    answer = "Shop co chinh sach bao hanh theo tung san pham."
                if "van chuyen" in norm(query) or "ship" in norm(query):
                    answer = "Phi van chuyen tuy dia chi, don POS trong demo dat mac dinh 0 VND."
                return self.send_json({"answer": answer, "products": found})
            if path == "/api/content":
                if not role_ok(user, ["admin", "staff"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(generate_product_content(data.get("seed", "")))
            if path == "/api/reviews":
                customer_id = user["customer_id"] if user["role"] == "customer" else int(data.get("customer_id"))
                with connect_db() as conn:
                    conn.execute(
                        "INSERT INTO reviews(product_id,customer_id,rating,content,created_at) VALUES(?,?,?,?,?)",
                        (int(data["product_id"]), customer_id, int(data.get("rating", 5)), data["content"], today()),
                    )
                return self.send_json({"ok": True}, 201)
            self.send_json({"error": "Not found"}, 404)
        except Exception as e:
            self.send_json({"error": str(e)}, 400)


HTML = r"""
<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Smart AI Shop</title>
<style>
:root{--bg:#f6f3ff;--panel:#ffffff;--line:#ece7fb;--text:#161421;--muted:#777286;--primary:#7c4dff;--primary2:#5b8cff;--green:#17a673;--red:#ef5350}
*{box-sizing:border-box}body{font-family:Inter,Segoe UI,Arial,sans-serif;margin:0;background:radial-gradient(circle at 18% 0,#eee8ff 0,#f8f7ff 34%,#f5f6fb 70%);color:var(--text)}
header{position:fixed;left:18px;top:18px;bottom:18px;width:210px;background:rgba(255,255,255,.86);backdrop-filter:blur(18px);border:1px solid rgba(124,77,255,.12);border-radius:28px;padding:18px 14px;box-shadow:0 24px 70px #3e2d7d1c;z-index:5}
main{margin-left:250px;padding:18px 28px 36px;max-width:1480px}.app-title{display:flex;gap:10px;align-items:center;margin-bottom:18px}.logo{width:42px;height:42px;border-radius:16px;background:linear-gradient(145deg,var(--primary),#ad7cff);display:grid;place-items:center;color:#fff;font-weight:900;box-shadow:0 12px 24px #7c4dff38}
h1{font-size:17px;line-height:1.15;margin:0}h2{font-size:22px;margin:0 0 14px}.muted{color:var(--muted);font-size:13px;line-height:1.5}.tabs{display:flex;flex-direction:column;gap:9px;margin-top:16px}
button{border:0;border-radius:14px;background:linear-gradient(135deg,var(--primary),#8f63ff);color:white;font-weight:800;padding:11px 14px;cursor:pointer;box-shadow:0 12px 22px #7c4dff22;transition:.16s ease}button:hover{transform:translateY(-1px);box-shadow:0 16px 28px #7c4dff2d}
button.secondary{background:#fff;color:var(--primary);border:1px solid var(--line);box-shadow:none}.tab{background:transparent;color:#514a63;border:0;box-shadow:none;text-align:left;padding:12px 13px;border-radius:15px}.tab:before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:#c6b7ff;margin-right:10px}.tab.active{background:#eee8ff;color:#5f35e8;box-shadow:inset 0 0 0 1px #e2d8ff}
.topbar{height:64px;background:rgba(255,255,255,.78);border:1px solid rgba(124,77,255,.10);border-radius:24px;display:flex;align-items:center;gap:14px;padding:0 16px;margin-bottom:18px;box-shadow:0 18px 50px #30215f12;backdrop-filter:blur(14px)}.topbar .search{flex:1;position:relative}.topbar input{height:44px;border:0;background:#f7f5ff;padding-left:18px}.icon-btn{min-width:42px;height:42px;border-radius:15px;background:#f7f5ff;color:#6d5ee8;display:grid;place-items:center;font-weight:900;font-size:12px;padding:0 10px}
.section{display:none}.section.active{display:block}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:18px}.grid-wide{display:grid;grid-template-columns:2fr 1fr;gap:18px}.card{background:rgba(255,255,255,.92);border:1px solid rgba(124,77,255,.10);border-radius:24px;padding:20px;margin:0;box-shadow:0 22px 60px #2d23571a}.glass{background:linear-gradient(135deg,#7c4dff,#5b8cff);color:#fff;overflow:hidden;position:relative}.glass:after{content:"AI";position:absolute;right:22px;bottom:-28px;font-size:110px;font-weight:900;color:#ffffff18}
.hero{min-height:230px;display:grid;grid-template-columns:1.3fr .7fr;align-items:center;gap:16px;background:linear-gradient(135deg,#f4efff,#eaf3ff);border:1px solid #eee8ff;border-radius:28px;padding:28px;margin-bottom:20px;overflow:hidden}.hero h2{font-size:34px;line-height:1.1}.robot{height:180px;border-radius:28px;background:radial-gradient(circle at 50% 28%,#ffffff 0,#dce9ff 34%,#b9ccff 66%,#8f63ff 100%);display:grid;place-items:center;font-size:38px;font-weight:900;color:#fff;box-shadow:inset 0 0 40px #fff8;text-shadow:0 8px 22px #4c2fc777}
input,select,textarea{width:100%;margin:7px 0;padding:12px 13px;border:1px solid #e3ddf5;border-radius:14px;background:#fbfaff;color:var(--text);outline:none}input:focus,select:focus,textarea:focus{border-color:#a78bfa;box-shadow:0 0 0 4px #8b5cf61c}textarea{min-height:90px}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{border-bottom:1px solid #f0ecfb;padding:11px 8px;text-align:left;vertical-align:top}.metric{font-size:30px;font-weight:900;margin-top:8px}.metric-card:nth-child(1){background:linear-gradient(135deg,#7c4dff,#8f63ff);color:#fff}.metric-card:nth-child(1) .muted{color:#eee7ff}.metric-card{min-height:132px}.pill{display:inline-flex;align-items:center;border-radius:999px;background:#eee8ff;color:#6f45ed;padding:4px 9px;font-size:12px;font-weight:800}
.danger{color:#b42318}.chat{height:300px;overflow:auto;background:#fbfaff;border:1px solid #e6def8;border-radius:18px;padding:14px;white-space:pre-line;line-height:1.6}.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}canvas{width:100%;height:260px;border:0;border-radius:20px;background:linear-gradient(180deg,#fff,#fbfaff)}
.product-grid,.ai-result{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px}.product-card{border:1px solid #eee8ff;border-radius:20px;background:#fff;padding:14px;box-shadow:0 12px 30px #2f24570f}.thumb{height:118px;border-radius:16px;background:linear-gradient(135deg,#f0edff,#e8f2ff);display:grid;place-items:center;font-size:20px;font-weight:900;color:#6f45ed;margin-bottom:10px}.price{font-weight:900;color:#111827}.stock{color:#17a673;font-weight:800;font-size:13px}.login-shell{min-height:calc(100vh - 36px);display:grid;place-items:center}.login-card{max-width:980px;width:100%;display:grid;grid-template-columns:1.1fr .9fr;gap:18px}.login-brand{padding:34px;border-radius:30px;background:linear-gradient(135deg,#7c4dff,#5b8cff);color:#fff;position:relative;overflow:hidden}.login-brand h2{font-size:36px}.login-brand:after{content:"";position:absolute;right:-50px;bottom:-80px;width:230px;height:230px;border-radius:50%;background:#ffffff22}
@media(max-width:900px){header{position:static;width:auto;margin:12px;border-radius:22px}.tabs{flex-direction:row;overflow:auto}main{margin-left:0;padding:12px}.grid-wide,.hero,.login-card{grid-template-columns:1fr}.topbar{height:auto;flex-wrap:wrap;padding:12px}.topbar .search{min-width:100%}}
</style>
</head>
<body>
<header>
  <div class="app-title">
    <div class="logo">AI</div>
    <div>
      <h1>AI Shop</h1>
      <div class="muted">Smart commerce</div>
    </div>
  </div>
  <div id="account" class="row" style="margin-top:10px"></div>
  <div id="tabs" class="tabs"></div>
</header>
<main>
<div id="appTopbar" class="topbar" style="display:none">
  <div class="search"><input id="globalSearch" placeholder="Tim kiem san pham voi AI..." onkeydown="if(event.key==='Enter'){searchText.value=this.value;openTab('ai');aiSearch()}"></div>
  <div class="icon-btn">AI</div>
  <div class="icon-btn">VIP</div>
  <div class="icon-btn">USER</div>
</div>
<section id="loginBox" class="section active">
  <div class="login-shell">
  <div class="login-card">
    <div class="login-brand">
      <div class="pill" style="background:#ffffff22;color:#fff">AI SHOPPING</div>
      <h2>Mua sam thong minh cung tro ly AI</h2>
      <p>Dang nhap de quan ly shop, ban hang, xem doanh thu, bieu do, AI goi y san pham va chatbot tu van 24/7.</p>
      <div class="robot">AI</div>
    </div>
    <div class="card">
      <h2>Dang nhap</h2>
      <p class="muted">admin/admin123 | staff/staff123 | customer/customer123</p>
      <input id="loginUser" value="admin" placeholder="username">
      <input id="loginPass" value="admin123" type="password" placeholder="password">
      <button onclick="doLogin()">Dang nhap</button>
      <p id="loginError" class="danger"></p>
    </div>
    <div class="card">
      <h2>Dang ky tai khoan</h2>
      <input id="regName" placeholder="Ho ten">
      <input id="regEmail" placeholder="Email">
      <input id="regUser" placeholder="Username">
      <input id="regPass" type="password" placeholder="Password">
      <input id="regSegment" placeholder="Nhu cau: Sinh vien, Van phong, Gaming...">
      <button onclick="doRegister()">Dang ky va dang nhap</button>
      <p id="registerError" class="danger"></p>
    </div>
  </div>
  </div>
</section>

<section id="dashboard" class="section">
  <div class="hero">
    <div>
      <div class="pill">AI SHOPPING</div>
      <h2>Dashboard ban hang thong minh</h2>
      <p class="muted">Theo doi doanh thu, don hang, san pham ban chay va du doan AI trong mot giao dien hien dai.</p>
      <button onclick="openTab('sales')">Ban hang ngay</button>
      <button class="secondary" onclick="openTab('ai')">Hoi tro ly AI</button>
    </div>
    <div class="robot">SHOP</div>
  </div>
  <div class="grid" id="metrics"></div>
  <div class="grid-wide">
    <div class="card"><h2>Doanh thu theo thang</h2><canvas id="monthChart" width="600" height="240"></canvas></div>
    <div class="card glass"><h2>Tong quan AI</h2><p>Du doan doanh thu, canh bao ton kho va goi y san pham dua tren du lieu ban hang.</p><div id="aiSummary" class="metric">Ready</div></div>
  </div>
  <div class="grid">
    <div class="card"><h2>Top san pham ban chay</h2><canvas id="topChart" width="600" height="240"></canvas></div>
    <div class="card"><h2>Doanh thu theo danh muc</h2><canvas id="catChart" width="600" height="240"></canvas></div>
  </div>
</section>

<section id="sales" class="section">
  <div class="grid">
    <div class="card">
      <h2>Ban hang POS</h2>
      <select id="saleCustomer"></select>
      <select id="saleProduct"></select>
      <input id="saleQty" type="number" min="1" value="1">
      <select id="salePayment"><option>COD</option><option>Momo</option><option>The ngan hang</option></select>
      <button onclick="addCart()">Them vao gio</button>
      <div id="cartBox" class="card">Gio hang trong</div>
      <button onclick="checkout()">Thanh toan</button>
    </div>
    <div class="card"><h2>Don hang</h2><table><tbody id="orderRows"></tbody></table></div>
  </div>
</section>

<section id="products" class="section">
  <div class="grid">
    <div class="card">
      <h2>Them san pham</h2>
      <input id="pName" placeholder="Ten san pham">
      <input id="pCategory" placeholder="Danh muc">
      <input id="pPrice" type="number" placeholder="Gia">
      <input id="pStock" type="number" placeholder="Ton kho">
      <input id="pTags" placeholder="Tags AI">
      <textarea id="pDesc" placeholder="Mo ta"></textarea>
      <button onclick="addProduct()">Them san pham</button>
    </div>
    <div class="card"><h2>Danh sach san pham</h2><div id="productRows" class="product-grid"></div></div>
  </div>
</section>

<section id="customers" class="section">
  <div class="grid">
    <div class="card">
      <h2>Them khach hang</h2>
      <input id="cName" placeholder="Ho ten">
      <input id="cEmail" placeholder="Email">
      <input id="cSegment" placeholder="Nhom khach">
      <button onclick="addCustomer()">Them khach</button>
    </div>
    <div class="card"><h2>Danh sach khach</h2><table><tbody id="customerRows"></tbody></table></div>
  </div>
</section>

<section id="ai" class="section">
  <div class="grid">
    <div class="card">
      <h2>AI chatbot ban hang</h2>
      <div id="chatBox" class="chat">AI: Ban can tim san pham gi?</div>
      <input id="chatInput" placeholder="VD: laptop duoi 20 trieu de hoc lap trinh">
      <button onclick="sendChat()">Gui</button>
    </div>
    <div class="card">
      <h2>Tim kiem ngon ngu tu nhien</h2>
      <input id="searchText" value="laptop pin trau duoi 20 trieu">
      <button onclick="aiSearch()">Tim bang AI</button>
      <div id="searchResult" class="ai-result"></div>
    </div>
    <div class="card">
      <h2>AI goi y san pham</h2>
      <select id="recCustomer"></select>
      <button onclick="loadRecommend()">Goi y</button>
      <div id="recommendResult" class="ai-result"></div>
    </div>
    <div class="card">
      <h2>AI sinh mo ta san pham</h2>
      <input id="contentSeed" value="Ao thun nam mau den" placeholder="Nhap y tuong san pham">
      <button onclick="genContent()">Sinh noi dung</button>
      <pre id="contentOut" style="white-space:pre-wrap;line-height:1.6;background:#fbfaff;border:1px solid #e6def8;border-radius:16px;padding:14px"></pre>
    </div>
  </div>
</section>

<section id="operations" class="section">
  <div class="grid">
    <div class="card"><h2>Canh bao ton kho</h2><table><tbody id="inventoryRows"></tbody></table></div>
    <div class="card">
      <h2>Phan tich review</h2>
      <select id="reviewProduct"></select>
      <select id="reviewCustomer"></select>
      <input id="reviewRating" type="number" min="1" max="5" value="5">
      <textarea id="reviewContent">San pham dep nhung giao hang cham</textarea>
      <button onclick="addReview()">Them review</button>
      <table><tbody id="reviewRows"></tbody></table>
    </div>
  </div>
</section>

<section id="users" class="section">
  <div class="grid">
    <div class="card">
      <h2>Them user</h2>
      <input id="uUsername" placeholder="username">
      <input id="uPassword" placeholder="password">
      <input id="uFullName" placeholder="Ho ten">
      <select id="uRole"><option>admin</option><option>staff</option><option>customer</option></select>
      <select id="uCustomer"></select>
      <button onclick="addUser()">Them user</button>
    </div>
    <div class="card"><h2>Danh sach user</h2><table><tbody id="userRows"></tbody></table></div>
  </div>
</section>
</main>

<script>
let ME=null, PRODUCTS=[], CUSTOMERS=[], ORDERS=[], CART=[];
const TABS=[
  ["dashboard","Dashboard",["admin","staff"]],
  ["sales","Ban hang",["admin","staff"]],
  ["products","San pham",["admin","staff"]],
  ["customers","Khach hang",["admin","staff"]],
  ["ai","AI goi y",["admin","staff","customer"]],
  ["operations","Van hanh",["admin","staff","customer"]],
  ["users","Phan quyen",["admin"]]
];
function money(v){return new Intl.NumberFormat("vi-VN").format(v||0)+" VND"}
function h(v){return String(v??"").replace(/[&<>]/g,m=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[m]))}
async function api(url,opt={}){let r=await fetch(url,{headers:{"Content-Type":"application/json"},...opt});let t=await r.text();if(!r.ok)throw Error(t);return t?JSON.parse(t):{}}
function post(url,data){return api(url,{method:"POST",body:JSON.stringify(data)})}
function openTab(id,btn){document.querySelectorAll(".section").forEach(s=>s.classList.remove("active"));document.getElementById(id).classList.add("active");document.querySelectorAll(".tab").forEach(t=>t.classList.remove("active"));let b=btn||document.querySelector(`.tab[data-tab="${id}"]`);if(b)b.classList.add("active")}
function showUser(){loginBox.classList.remove("active");appTopbar.style.display="flex";account.innerHTML=`<span><b>${h(ME.full_name)}</b><br><span class="pill">${ME.role}</span></span><button class="secondary" onclick="logout()">Dang xuat</button>`}
function buildTabs(){let allowed=TABS.filter(t=>t[2].includes(ME.role));tabs.innerHTML=allowed.map((t,i)=>`<button data-tab="${t[0]}" class="tab ${i?'':'active'}" onclick="openTab('${t[0]}',this)">${t[1]}</button>`).join("");openTab(allowed[0][0],document.querySelector(".tab"))}
async function doLogin(){try{let r=await post("/api/login",{username:loginUser.value,password:loginPass.value});ME=r.user;showUser();buildTabs();await loadAll()}catch(e){loginError.innerText="Sai tai khoan hoac mat khau"}}
async function doRegister(){try{let r=await post("/api/register",{name:regName.value,email:regEmail.value,username:regUser.value,password:regPass.value,segment:regSegment.value});ME=r.user;showUser();buildTabs();await loadAll()}catch(e){try{registerError.innerText=JSON.parse(e.message).error}catch(_){registerError.innerText="Dang ky that bai"}}}
async function logout(){await post("/api/logout",{});location.reload()}
function productOptions(){return PRODUCTS.map(p=>`<option value="${p.id}">${h(p.name)} - ton ${p.stock}</option>`).join("")}
function customerOptions(){return CUSTOMERS.map(c=>`<option value="${c.id}">${h(c.name)} - ${h(c.segment)}</option>`).join("")}
function productIcon(p){let c=(p.category||"").toLowerCase();if(c.includes("laptop"))return "LAPTOP";if(c.includes("phu"))return "PHU KIEN";if(c.includes("am"))return "AUDIO";if(c.includes("thoi"))return "FASHION";if(c.includes("gia"))return "HOME";return "SHOP"}
function productCard(p){return `<div class="product-card"><div class="thumb">${productIcon(p)}</div><b>${h(p.name)}</b><div class="muted">${h(p.category||"San pham")}</div><div class="price">${money(p.price)}</div><div class="stock">Ton kho: ${p.stock??"-"}</div>${p.reason?`<p class="muted">${h(p.reason)}</p>`:""}${p.ai_score?`<span class="pill">AI score ${p.ai_score}</span>`:""}</div>`}
async function loadAll(){
  PRODUCTS=await api("/api/products"); CUSTOMERS=await api("/api/customers"); ORDERS=await api("/api/orders");
  productRows.innerHTML=PRODUCTS.map(productCard).join("");
  customerRows.innerHTML=CUSTOMERS.map(c=>`<tr><td>${h(c.name)}</td><td>${h(c.email)}</td><td>${h(c.segment)}</td></tr>`).join("");
  saleProduct.innerHTML=reviewProduct.innerHTML=productOptions();
  saleCustomer.innerHTML=recCustomer.innerHTML=reviewCustomer.innerHTML=uCustomer.innerHTML=customerOptions();
  orderRows.innerHTML=ORDERS.map(o=>`<tr><td>#${o.id}<br>${o.order_date}</td><td>${h(o.customer_name)}</td><td>${o.items.map(i=>h(i.name)+" x "+i.quantity).join("<br>")}</td><td>${money(o.total)}</td></tr>`).join("");
  let reviews=await api("/api/reviews"); reviewRows.innerHTML=reviews.map(r=>`<tr><td>${h(r.product_name)}</td><td>${h(r.content)}</td><td>${r.sentiment.label}<br>+${r.sentiment.positive}% -${r.sentiment.negative}%</td></tr>`).join("");
  if(ME.role!="customer"){await loadAnalytics(); inventoryRows.innerHTML=(await api("/api/inventory")).map(x=>`<tr><td>${h(x.name)}</td><td>Ton ${x.stock}</td><td>7 ngay: ${x.forecast_7}</td><td>Nhap them: <b>${x.suggest}</b></td></tr>`).join("")}
  if(ME.role=="admin"){let users=await api("/api/users"); userRows.innerHTML=users.map(u=>`<tr><td>${h(u.username)}</td><td>${h(u.full_name)}</td><td><span class="pill">${u.role}</span></td></tr>`).join("")}
}
async function loadAnalytics(){let a=await api("/api/analytics");metrics.innerHTML=[["Tong doanh thu",money(a.total),"+18.5%"],["Don hang",a.orders,"+12.7%"],["Trung binh don",money(a.avg),"+8.2%"],["AI du doan",money(a.forecast),"+20.5%"]].map(x=>`<div class="card metric-card"><div class="muted">${x[0]} <span class="pill">${x[2]}</span></div><div class="metric">${x[1]}</div><div class="muted">So voi thang truoc</div></div>`).join("");aiSummary.innerText=money(a.forecast);drawChart(monthChart,a.by_month);drawChart(topChart,a.top);drawChart(catChart,a.category)}
function drawChart(canvas,data){let ctx=canvas.getContext("2d"),w=canvas.width,h=canvas.height;ctx.clearRect(0,0,w,h);ctx.strokeStyle="#eee8ff";ctx.lineWidth=1;for(let y=35;y<h-30;y+=38){ctx.beginPath();ctx.moveTo(20,y);ctx.lineTo(w-20,y);ctx.stroke()}let max=Math.max(...data.map(x=>x.value),1),bw=(w-46)/Math.max(data.length,1);data.forEach((x,i)=>{let bh=(h-70)*x.value/max,px=24+i*bw,py=h-36-bh,bar=Math.max(22,bw-16);let g=ctx.createLinearGradient(0,py,0,h);g.addColorStop(0,"#7c4dff");g.addColorStop(1,"#d9ccff");ctx.fillStyle=g;ctx.roundRect(px,py,bar,bh,12);ctx.fill();ctx.fillStyle="#6f45ed";ctx.font="bold 12px Segoe UI";ctx.fillText(String(x.label).slice(0,10),px,h-12)})}
async function addProduct(){await post("/api/products",{name:pName.value,category:pCategory.value,price:pPrice.value,stock:pStock.value,reorder_level:10,tags:pTags.value,description:pDesc.value});await loadAll()}
async function addCustomer(){await post("/api/customers",{name:cName.value,email:cEmail.value,segment:cSegment.value});await loadAll()}
function addCart(){let p=PRODUCTS.find(x=>x.id==saleProduct.value),q=Number(saleQty.value||1);let old=CART.find(x=>x.product_id==p.id);if(old)old.quantity+=q;else CART.push({product_id:p.id,quantity:q,name:p.name,price:p.price});renderCart()}
function renderCart(){cartBox.innerHTML=CART.length?CART.map(x=>`${h(x.name)} x ${x.quantity} = ${money(x.price*x.quantity)}`).join("<br>")+"<hr><b>Tong: "+money(CART.reduce((s,x)=>s+x.price*x.quantity,0))+"</b>":"Gio hang trong"}
async function checkout(){if(!CART.length)return alert("Gio hang trong");await post("/api/sale",{customer_id:saleCustomer.value,payment:salePayment.value,items:CART});CART=[];renderCart();await loadAll();alert("Da ban hang thanh cong")}
async function sendChat(){let m=chatInput.value;chatBox.innerText+="\nBan: "+m;let r=await post("/api/chat",{message:m});chatBox.innerText+="\nAI: "+r.answer+"\n"+r.products.map(p=>p.name+" - "+money(p.price)).join("\n")}
async function aiSearch(){let r=await post("/api/search",{query:searchText.value});searchResult.innerHTML=r.map(productCard).join("")}
async function loadRecommend(){let r=await post("/api/recommend",{customer_id:recCustomer.value});recommendResult.innerHTML=r.map(productCard).join("")}
async function genContent(){
  let r=await post("/api/content",{seed:contentSeed.value});
  contentOut.innerText=
    "Ten san pham: " + r.name + "\n\n" +
    "Danh muc: " + r.category + "\n\n" +
    "Mo ta:\n" + r.description + "\n\n" +
    "Hashtag:\n" + r.hashtags + "\n\n" +
    "Noi dung quang cao:\n" + r.ad_copy + "\n\n" +
    "Tags AI:\n" + r.tags;
}
async function addReview(){await post("/api/reviews",{product_id:reviewProduct.value,customer_id:reviewCustomer.value,rating:reviewRating.value,content:reviewContent.value});await loadAll()}
async function addUser(){await post("/api/users",{username:uUsername.value,password:uPassword.value,full_name:uFullName.value,role:uRole.value,customer_id:uRole.value=="customer"?uCustomer.value:null});await loadAll()}
async function boot(){let r=await api("/api/me");if(r.user){ME=r.user;showUser();buildTabs();await loadAll()}}
boot();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    init_db()
    print("Dang chay Smart AI Shop")
    print(f"Mo trinh duyet: http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), App).serve_forever()
