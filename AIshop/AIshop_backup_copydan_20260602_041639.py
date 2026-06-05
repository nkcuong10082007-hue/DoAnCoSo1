from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from http import HTTPStatus
from datetime import date, datetime, timedelta
from collections import Counter, defaultdict
import json
import math
import re
import secrets
import sqlite3


HOST = "127.0.0.1"
PORT = 8000
DB = "ai_shop_final.db"
SESSIONS = {}


def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def all_rows(sql, params=()):
    with db() as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def one_row(sql, params=()):
    with db() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None


def money(value):
    return f"{int(value):,}".replace(",", ".") + " VND"


def today():
    return date.today().isoformat()


def init_db():
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                segment TEXT NOT NULL DEFAULT 'Moi'
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL,
                full_name TEXT NOT NULL,
                customer_id INTEGER,
                FOREIGN KEY(customer_id) REFERENCES customers(id)
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price INTEGER NOT NULL,
                stock INTEGER NOT NULL,
                reorder_level INTEGER NOT NULL DEFAULT 10,
                warranty_months INTEGER NOT NULL DEFAULT 12,
                tags TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                user_id INTEGER,
                order_date TEXT NOT NULL,
                status TEXT NOT NULL,
                shipping_fee INTEGER NOT NULL DEFAULT 0,
                payment_method TEXT NOT NULL DEFAULT 'COD',
                address TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                FOREIGN KEY(customer_id) REFERENCES customers(id),
                FOREIGN KEY(user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price INTEGER NOT NULL,
                FOREIGN KEY(order_id) REFERENCES orders(id),
                FOREIGN KEY(product_id) REFERENCES products(id)
            );

            CREATE TABLE IF NOT EXISTS reviews (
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

        if conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]:
            return

        customers = [
            ("Nguyen Minh Anh", "minhanh@example.com", "Sinh vien"),
            ("Tran Quoc Bao", "bao@example.com", "Lap trinh vien"),
            ("Le Hoang Linh", "linh@example.com", "Van phong"),
            ("Do Nhat Ha", "ha@example.com", "Thoi trang"),
            ("Khach Demo", "customer@example.com", "Demo"),
        ]
        conn.executemany("INSERT INTO customers(name,email,segment) VALUES(?,?,?)", customers)

        products = [
            ("Laptop Dell Inspiron 15", "Laptop", 15990000, 25, 8, 24, "laptop dell lap trinh sinh vien pin ben i5", "Laptop hoc tap va lap trinh, SSD 512GB."),
            ("Laptop ASUS Vivobook OLED", "Laptop", 18990000, 18, 6, 24, "laptop asus oled do hoa hoc tap pin trau", "Man hinh OLED dep, phu hop hoc tap va thiet ke."),
            ("MacBook Air M2 13 inch", "Laptop", 24990000, 10, 5, 12, "macbook apple lap trinh mong nhe pin trau", "May mong nhe, pin lau, hop lap trinh."),
            ("Ban phim co Keychron K2", "Phu kien", 2190000, 40, 12, 12, "ban phim co bluetooth keychron code gaming", "Ban phim co khong day cho coder."),
            ("Chuot Logitech MX Master 3S", "Phu kien", 2490000, 20, 10, 12, "chuot logitech van phong thiet ke bluetooth", "Chuot cong thai hoc, lam viec dai gio."),
            ("Tai nghe Bluetooth Sony", "Am thanh", 2990000, 28, 10, 12, "tai nghe bluetooth chong on hoc online", "Tai nghe chong on, pin tot."),
            ("Ao thun nam oversize den", "Thoi trang", 199000, 85, 25, 1, "ao thun nam oversize den cotton streetwear", "Ao cotton form rong, de phoi do."),
            ("Giay sneaker trang basic", "Thoi trang", 690000, 45, 15, 3, "giay sneaker trang di hoc di choi", "Giay sneaker toi gian."),
            ("Binh nuoc giu nhiet 750ml", "Gia dung", 249000, 12, 20, 6, "binh nuoc giu nhiet van phong hoc sinh", "Giu nong lanh lau."),
            ("Den ban LED thong minh", "Gia dung", 450000, 18, 12, 12, "den ban led hoc tap cam ung", "Den hoc tap nhieu muc sang."),
        ]
        conn.executemany(
            "INSERT INTO products(name,category,price,stock,reorder_level,warranty_months,tags,description) VALUES(?,?,?,?,?,?,?,?)",
            products,
        )

        users = [
            ("admin", "admin123", "admin", "Quan tri vien", None),
            ("staff", "staff123", "staff", "Nhan vien ban hang", None),
            ("customer", "customer123", "customer", "Khach Demo", 5),
        ]
        conn.executemany("INSERT INTO users(username,password,role,full_name,customer_id) VALUES(?,?,?,?,?)", users)

        seed_orders = [
            (1, 2, "2026-01-12", "Hoan thanh", 25000, "COD", "TP.HCM", [(1, 1), (4, 1)]),
            (2, 2, "2026-02-18", "Hoan thanh", 0, "Momo", "Ha Noi", [(2, 1), (5, 1)]),
            (3, 2, "2026-03-20", "Hoan thanh", 25000, "The ngan hang", "Da Nang", [(6, 2), (10, 1)]),
            (4, 2, "2026-04-15", "Hoan thanh", 15000, "COD", "TP.HCM", [(7, 5), (8, 1)]),
            (5, 2, "2026-05-10", "Hoan thanh", 0, "Momo", "Can Tho", [(1, 1), (6, 1)]),
            (5, 2, "2026-05-28", "Hoan thanh", 35000, "COD", "Dia chi bat thuong", [(3, 2)]),
        ]
        for customer_id, user_id, order_date, status, fee, pay, address, items in seed_orders:
            cur = conn.execute(
                "INSERT INTO orders(customer_id,user_id,order_date,status,shipping_fee,payment_method,address,note) VALUES(?,?,?,?,?,?,?,?)",
                (customer_id, user_id, order_date, status, fee, pay, address, ""),
            )
            order_id = cur.lastrowid
            for product_id, quantity in items:
                product = conn.execute("SELECT price FROM products WHERE id=?", (product_id,)).fetchone()
                conn.execute(
                    "INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES(?,?,?,?)",
                    (order_id, product_id, quantity, product["price"]),
                )
                conn.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product_id))

        reviews = [
            (1, 1, 5, "May dep, chay nhanh, pin ben", "2026-05-02"),
            (2, 2, 4, "San pham tot nhung giao hang cham", "2026-05-05"),
            (8, 4, 2, "Giay dep nhung size hoi chat va giao cham", "2026-05-12"),
            (7, 5, 1, "spam spam link khuyen mai re nhat", "2026-05-28"),
        ]
        conn.executemany(
            "INSERT INTO reviews(product_id,customer_id,rating,content,created_at) VALUES(?,?,?,?,?)",
            reviews,
        )


def normalize(text):
    text = (text or "").lower()
    src = "áàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵđ"
    dst = "aaaaaaaaaaaaaaaaaeeeeeeeeeeeiiiiiooooooooooooooooouuuuuuuuuuuyyyyyd"
    return re.sub(r"\s+", " ", text.translate(str.maketrans(src, dst))).strip()


def tokens(text):
    stop = set("toi can muon mua cho de va voi duoi tren mot cai san pham hang gia la co khong trieu hoc".split())
    return [w for w in re.findall(r"[a-z0-9]+", normalize(text)) if len(w) > 1 and w not in stop]


def parse_budget(text):
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*(trieu|tr|m)", normalize(text))
    if match:
        return int(float(match.group(1).replace(",", ".")) * 1_000_000)
    return None


def product_doc(product):
    return " ".join([product["name"], product["category"], product["tags"], product["description"]])


def text_score(query, document):
    a, b = Counter(tokens(query)), Counter(tokens(document))
    if not a or not b:
        return 0
    common = set(a) & set(b)
    top = sum(a[x] * b[x] for x in common)
    bot = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return top / bot if bot else 0


def search_products(query, limit=6):
    budget = parse_budget(query)
    strict_budget = any(x in normalize(query) for x in ["duoi", "toi da", "khong qua"])
    result = []
    for product in all_rows("SELECT * FROM products ORDER BY id DESC"):
        score = text_score(query, product_doc(product))
        if tokens(query) and score == 0:
            continue
        if budget:
            if product["price"] <= budget:
                score += 0.35
            elif strict_budget:
                continue
        if product["stock"] > 0:
            score += 0.08
        if score > 0:
            product["score"] = round(score, 3)
            product["reason"] = "Phu hop nhu cau, con hang"
            if budget and product["price"] <= budget:
                product["reason"] += ", nam trong ngan sach"
            result.append(product)
    return sorted(result, key=lambda x: x["score"], reverse=True)[:limit]


def recommend_products(customer_id, limit=6):
    products = all_rows("SELECT * FROM products")
    purchased = set(
        row["product_id"]
        for row in all_rows(
            "SELECT oi.product_id FROM orders o JOIN order_items oi ON oi.order_id=o.id WHERE o.customer_id=? AND o.status!='Da huy'",
            (customer_id,),
        )
    )
    if not purchased:
        return sorted(products, key=lambda p: (p["stock"], -p["price"]), reverse=True)[:limit]

    purchased_products = [p for p in products if p["id"] in purchased]
    profile = " ".join(product_doc(p) for p in purchased_products)
    category_count = Counter(p["category"] for p in purchased_products)

    customer_products = defaultdict(set)
    for row in all_rows("SELECT o.customer_id, oi.product_id FROM orders o JOIN order_items oi ON oi.order_id=o.id WHERE o.status!='Da huy'"):
        customer_products[row["customer_id"]].add(row["product_id"])

    similar_bought = set()
    for other_customer, product_ids in customer_products.items():
        if other_customer != customer_id and purchased & product_ids:
            similar_bought |= product_ids

    scored = []
    for product in products:
        if product["id"] in purchased:
            continue
        score = text_score(profile, product_doc(product))
        score += category_count.get(product["category"], 0) * 0.25
        if product["id"] in similar_bought:
            score += 0.4
        if product["stock"] <= 0:
            score -= 1
        product["score"] = round(score, 3)
        product["reason"] = "Khach hang tuong tu da mua" if product["id"] in similar_bought else "Co the ban se thich"
        scored.append(product)
    return sorted(scored, key=lambda x: x["score"], reverse=True)[:limit]


def sentiment(text):
    t = normalize(text)
    positive_words = ["dep", "tot", "hay", "nhanh", "ben", "dang", "mem", "hop ly", "thich", "lau", "ro"]
    negative_words = ["cham", "kem", "loi", "that vong", "spam", "hong", "xau", "mat ket noi", "chat"]
    pos = sum(word in t for word in positive_words)
    neg = sum(word in t for word in negative_words)
    if pos + neg == 0:
        return {"label": "Trung tinh", "positive": 10, "negative": 10, "neutral": 80}
    positive = round(pos / (pos + neg) * 100)
    negative = 100 - positive
    return {
        "label": "Tich cuc" if positive >= negative else "Tieu cuc",
        "positive": positive,
        "negative": negative,
        "neutral": 0,
    }


def order_rows():
    return all_rows(
        """
        SELECT o.id order_id,o.customer_id,o.user_id,c.name customer_name,u.full_name staff_name,
               o.order_date,o.status,o.shipping_fee,o.payment_method,o.address,o.note,
               p.id product_id,p.name product_name,p.category,oi.quantity,oi.unit_price
        FROM orders o
        JOIN customers c ON c.id=o.customer_id
        LEFT JOIN users u ON u.id=o.user_id
        JOIN order_items oi ON oi.order_id=o.id
        JOIN products p ON p.id=oi.product_id
        ORDER BY o.order_date DESC,o.id DESC
        """
    )


def grouped_orders(current_user=None):
    grouped = {}
    for row in order_rows():
        if current_user and current_user["role"] == "customer" and row["customer_id"] != current_user["customer_id"]:
            continue
        order = grouped.setdefault(
            row["order_id"],
            {
                "id": row["order_id"],
                "customer_id": row["customer_id"],
                "customer_name": row["customer_name"],
                "staff_name": row["staff_name"] or "System",
                "order_date": row["order_date"],
                "status": row["status"],
                "shipping_fee": row["shipping_fee"],
                "payment_method": row["payment_method"],
                "address": row["address"],
                "note": row["note"],
                "items": [],
                "subtotal": 0,
                "total": row["shipping_fee"],
            },
        )
        line_total = row["quantity"] * row["unit_price"]
        order["items"].append(
            {
                "product_id": row["product_id"],
                "name": row["product_name"],
                "category": row["category"],
                "quantity": row["quantity"],
                "unit_price": row["unit_price"],
                "line_total": line_total,
            }
        )
        order["subtotal"] += line_total
        order["total"] += line_total
    return list(grouped.values())


def analytics():
    orders = grouped_orders()
    active = [order for order in orders if order["status"] != "Da huy"]
    total_revenue = sum(order["total"] for order in active)
    today_revenue = sum(order["total"] for order in active if order["order_date"] == today())
    current_month = today()[:7]
    month_revenue = sum(order["total"] for order in active if order["order_date"][:7] == current_month)
    avg_order = int(total_revenue / len(active)) if active else 0

    by_day = defaultdict(int)
    by_month = defaultdict(int)
    by_category = defaultdict(int)
    top_products = defaultdict(int)
    for row in order_rows():
        if row["status"] == "Da huy":
            continue
        revenue = row["quantity"] * row["unit_price"]
        by_day[row["order_date"]] += revenue
        by_month[row["order_date"][:7]] += revenue
        by_category[row["category"]] += revenue
        top_products[row["product_name"]] += row["quantity"]

    return {
        "total_revenue": total_revenue,
        "today_revenue": today_revenue,
        "month_revenue": month_revenue,
        "avg_order": avg_order,
        "orders": len(active),
        "by_day": [{"label": k, "value": v} for k, v in sorted(by_day.items())],
        "by_month": [{"label": k, "value": v} for k, v in sorted(by_month.items())],
        "by_category": [{"label": k, "value": v} for k, v in sorted(by_category.items())],
        "top_products": [{"label": k, "value": v} for k, v in sorted(top_products.items(), key=lambda x: x[1], reverse=True)[:8]],
    }


def forecast():
    series = analytics()["by_month"]
    if not series:
        return {"next_month": "", "predicted_revenue": 0, "confidence": "Thap"}
    y = [x["value"] for x in series]
    x = list(range(1, len(y) + 1))
    xm = sum(x) / len(x)
    ym = sum(y) / len(y)
    den = sum((i - xm) ** 2 for i in x) or 1
    slope = sum((x[i] - xm) * (y[i] - ym) for i in range(len(x))) / den
    pred = max(0, int((ym - slope * xm) + slope * (len(x) + 1)))
    return {"next_month": "thang tiep theo", "predicted_revenue": pred, "confidence": "Trung binh"}


def inventory_alerts():
    sold = defaultdict(int)
    for row in order_rows():
        if row["status"] != "Da huy":
            sold[row["product_id"]] += row["quantity"]
    result = []
    for product in all_rows("SELECT * FROM products ORDER BY stock ASC"):
        forecast_7_days = math.ceil(sold[product["id"]] / 30 * 7)
        suggested = max(0, forecast_7_days + product["reorder_level"] - product["stock"])
        if product["stock"] <= product["reorder_level"] or suggested:
            result.append(
                {
                    "product_id": product["id"],
                    "name": product["name"],
                    "stock": product["stock"],
                    "forecast_7_days": forecast_7_days,
                    "suggested_import": suggested,
                    "level": "Can nhap gap" if suggested else "Sap het",
                }
            )
    return result


def fraud_alerts():
    alerts = []
    for order in grouped_orders():
        reasons = []
        if order["total"] > 35_000_000:
            reasons.append("don hang gia tri cao")
        if sum(item["quantity"] for item in order["items"]) >= 6:
            reasons.append("mua so luong bat thuong")
        if reasons:
            alerts.append({"type": "Don hang", "target": "#" + str(order["id"]), "score": 75, "reasons": ", ".join(reasons)})
    for review in all_rows("SELECT r.*,c.name customer_name,p.name product_name FROM reviews r JOIN customers c ON c.id=r.customer_id JOIN products p ON p.id=r.product_id"):
        text = normalize(review["content"])
        if "spam" in text or "link" in text:
            alerts.append({"type": "Review", "target": review["customer_name"], "score": 85, "reasons": "review co dau hieu spam"})
    return alerts


def chatbot(message):
    text = normalize(message)
    if "ship" in text or "van chuyen" in text or "giao hang" in text:
        return {"answer": "Phi ship 15.000-35.000 VND, mien phi voi don tu 1.000.000 VND.", "products": []}
    if "bao hanh" in text or "doi tra" in text:
        return {"answer": "San pham dien tu bao hanh 12-24 thang, doi tra trong 7 ngay neu loi.", "products": []}
    found = search_products(message)
    if found:
        return {"answer": "Minh tim thay san pham phu hop:", "products": found}
    return {"answer": "Ban hay noi ro nhu cau, ngan sach hoac ten san pham nhe.", "products": []}


def create_order(data, current_user):
    customer_id = int(data.get("customer_id") or 0)
    if current_user["role"] == "customer":
        customer_id = current_user["customer_id"]
    items = data.get("items") or []
    if not customer_id or not items:
        raise ValueError("Don hang can khach hang va san pham")

    status = data.get("status", "Hoan thanh")
    order_date = data.get("order_date") or today()
    shipping_fee = int(data.get("shipping_fee") or 0)
    payment_method = data.get("payment_method", "COD")
    address = data.get("address", "TP.HCM")
    note = data.get("note", "")

    with db() as conn:
        cur = conn.execute(
            "INSERT INTO orders(customer_id,user_id,order_date,status,shipping_fee,payment_method,address,note) VALUES(?,?,?,?,?,?,?,?)",
            (customer_id, current_user["id"], order_date, status, shipping_fee, payment_method, address, note),
        )
        order_id = cur.lastrowid
        for item in items:
            product_id = int(item["product_id"])
            quantity = max(1, int(item["quantity"]))
            product = conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
            if not product:
                raise ValueError("Khong tim thay san pham")
            if product["stock"] < quantity:
                raise ValueError("Khong du ton kho: " + product["name"])
            conn.execute(
                "INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES(?,?,?,?)",
                (order_id, product_id, quantity, product["price"]),
            )
            if status != "Da huy":
                conn.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product_id))
    return {"ok": True, "order_id": order_id}


def create_sale(data, current_user):
    data["status"] = "Hoan thanh"
    data["payment_method"] = data.get("payment_method", "COD")
    data["note"] = "POS sale"
    return create_order(data, current_user)


def allowed(user, roles):
    return user and user["role"] in roles


class App(BaseHTTPRequestHandler):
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

    def send_html(self):
        raw = HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlparse(self.path).path
        user = self.current_user()
        try:
            if path == "/":
                return self.send_html()
            if path == "/api/me":
                return self.send_json({"user": user})
            if not user:
                return self.send_json({"error": "Chua dang nhap"}, 401)
            if path == "/api/products":
                return self.send_json(all_rows("SELECT * FROM products ORDER BY id DESC"))
            if path == "/api/customers":
                if user["role"] == "customer":
                    return self.send_json([one_row("SELECT * FROM customers WHERE id=?", (user["customer_id"],))])
                return self.send_json(all_rows("SELECT * FROM customers ORDER BY id DESC"))
            if path == "/api/users":
                if not allowed(user, ["admin"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(all_rows("SELECT id,username,role,full_name,customer_id FROM users ORDER BY id DESC"))
            if path == "/api/orders":
                return self.send_json(grouped_orders(user))
            if path == "/api/reviews":
                reviews = all_rows(
                    "SELECT r.*,p.name product_name,c.name customer_name FROM reviews r JOIN products p ON p.id=r.product_id JOIN customers c ON c.id=r.customer_id ORDER BY r.id DESC"
                )
                if user["role"] == "customer":
                    reviews = [r for r in reviews if r["customer_id"] == user["customer_id"]]
                for review in reviews:
                    review["sentiment"] = sentiment(review["content"])
                return self.send_json(reviews)
            if path == "/api/analytics":
                if not allowed(user, ["admin", "staff"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                data = analytics()
                data["forecast"] = forecast()
                return self.send_json(data)
            if path == "/api/inventory":
                if not allowed(user, ["admin", "staff"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(inventory_alerts())
            if path == "/api/fraud":
                if not allowed(user, ["admin"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(fraud_alerts())
            self.send_error(404)
        except Exception as exc:
            self.send_json({"error": str(exc)}, 400)

    def do_POST(self):
        path = urlparse(self.path).path
        data = self.read_json()
        user = self.current_user()
        try:
            if path == "/api/login":
                account = one_row(
                    "SELECT id,username,role,full_name,customer_id FROM users WHERE username=? AND password=?",
                    (data.get("username"), data.get("password")),
                )
                if not account:
                    return self.send_json({"error": "Sai tai khoan hoac mat khau"}, 401)
                token = secrets.token_hex(16)
                SESSIONS[token] = account
                return self.send_json({"user": account}, cookie=f"token={token}; Path=/")
            if path == "/api/register":
                username = str(data.get("username", "")).strip()
                password = str(data.get("password", "")).strip()
                full_name = str(data.get("full_name", "")).strip()
                email = str(data.get("email", "")).strip()
                segment = str(data.get("segment", "Khach online")).strip() or "Khach online"
                if not username or not password or not full_name or not email:
                    return self.send_json({"error": "Vui long nhap day du thong tin"}, 400)
                if len(password) < 4:
                    return self.send_json({"error": "Mat khau can it nhat 4 ky tu"}, 400)
                with db() as conn:
                    if conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
                        return self.send_json({"error": "Username da ton tai"}, 400)
                    if conn.execute("SELECT id FROM customers WHERE email=?", (email,)).fetchone():
                        return self.send_json({"error": "Email da ton tai"}, 400)
                    cur_customer = conn.execute(
                        "INSERT INTO customers(name,email,segment) VALUES(?,?,?)",
                        (full_name, email, segment),
                    )
                    cur_user = conn.execute(
                        "INSERT INTO users(username,password,role,full_name,customer_id) VALUES(?,?,?,?,?)",
                        (username, password, "customer", full_name, cur_customer.lastrowid),
                    )
                    account = dict(
                        conn.execute(
                            "SELECT id,username,role,full_name,customer_id FROM users WHERE id=?",
                            (cur_user.lastrowid,),
                        ).fetchone()
                    )
                token = secrets.token_hex(16)
                SESSIONS[token] = account
                return self.send_json({"user": account}, 201, cookie=f"token={token}; Path=/")
            if path == "/api/logout":
                return self.send_json({"ok": True}, cookie="token=; Path=/; Max-Age=0")
            if not user:
                return self.send_json({"error": "Chua dang nhap"}, 401)

            with db() as conn:
                if path == "/api/products":
                    if not allowed(user, ["admin", "staff"]):
                        return self.send_json({"error": "Khong co quyen"}, 403)
                    cur = conn.execute(
                        "INSERT INTO products(name,category,price,stock,reorder_level,warranty_months,tags,description) VALUES(?,?,?,?,?,?,?,?)",
                        (
                            data["name"],
                            data.get("category", "San pham"),
                            int(data.get("price", 0)),
                            int(data.get("stock", 0)),
                            int(data.get("reorder_level", 10)),
                            int(data.get("warranty_months", 12)),
                            data.get("tags", ""),
                            data.get("description", ""),
                        ),
                    )
                    return self.send_json(one_row("SELECT * FROM products WHERE id=?", (cur.lastrowid,)), 201)
                if path == "/api/customers":
                    if not allowed(user, ["admin", "staff"]):
                        return self.send_json({"error": "Khong co quyen"}, 403)
                    cur = conn.execute(
                        "INSERT INTO customers(name,email,segment) VALUES(?,?,?)",
                        (data["name"], data["email"], data.get("segment", "Moi")),
                    )
                    return self.send_json(one_row("SELECT * FROM customers WHERE id=?", (cur.lastrowid,)), 201)
                if path == "/api/users":
                    if not allowed(user, ["admin"]):
                        return self.send_json({"error": "Khong co quyen"}, 403)
                    cur = conn.execute(
                        "INSERT INTO users(username,password,role,full_name,customer_id) VALUES(?,?,?,?,?)",
                        (data["username"], data["password"], data["role"], data.get("full_name", data["username"]), data.get("customer_id") or None),
                    )
                    return self.send_json(one_row("SELECT id,username,role,full_name,customer_id FROM users WHERE id=?", (cur.lastrowid,)), 201)
                if path == "/api/reviews":
                    customer_id = int(data.get("customer_id") or 0)
                    if user["role"] == "customer":
                        customer_id = user["customer_id"]
                    cur = conn.execute(
                        "INSERT INTO reviews(product_id,customer_id,rating,content,created_at) VALUES(?,?,?,?,?)",
                        (
                            int(data["product_id"]),
                            customer_id,
                            int(data.get("rating", 5)),
                            data["content"],
                            data.get("created_at", today()),
                        ),
                    )
                    return self.send_json({"ok": True, "id": cur.lastrowid}, 201)

            if path == "/api/orders":
                return self.send_json(create_order(data, user), 201)
            if path == "/api/sales":
                if not allowed(user, ["admin", "staff"]):
                    return self.send_json({"error": "Khong co quyen"}, 403)
                return self.send_json(create_sale(data, user), 201)
            if path == "/api/chat":
                return self.send_json(chatbot(data.get("message", "")))
            if path == "/api/search":
                return self.send_json(search_products(data.get("query", "")))
            if path == "/api/recommend":
                customer_id = int(data.get("customer_id") or 0)
                if user["role"] == "customer":
                    customer_id = user["customer_id"]
                return self.send_json(recommend_products(customer_id))
            if path == "/api/sentiment":
                return self.send_json(sentiment(data.get("text", "")))
            if path == "/api/content":
                seed = data.get("seed", "San pham moi")
                return self.send_json(
                    {
                        "title": seed.title() + " Chinh Hang",
                        "description": seed + " chat luong, gia hop ly, phu hop su dung hang ngay.",
                        "hashtags": "#shopai #chinhhang #giare",
                        "ad": "Dat mua " + seed + " ngay hom nay de nhan uu dai.",
                    }
                )
            self.send_error(404)
        except Exception as exc:
            self.send_json({"error": str(exc)}, 400)

    def log_message(self, *args):
        pass


HTML = r"""
<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Smart AI Shop Final</title>
  <style>
    body{font-family:Segoe UI,Arial;margin:0;background:#f5f7fb;color:#182230}
    header{background:#fff;border-bottom:1px solid #d7dde8;padding:16px 24px;position:sticky;top:0;z-index:5}
    main{max-width:1240px;margin:auto;padding:22px}
    h1,h2,h3{margin:0 0 8px}.muted{color:#667085}.tabs{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
    button{border:0;border-radius:8px;padding:10px 12px;background:#0f766e;color:#fff;font-weight:700;cursor:pointer}
    button.secondary,.tab{background:#fff;color:#182230;border:1px solid #d7dde8}.tab.active{background:#0f766e;color:#fff}
    .card{background:#fff;border:1px solid #d7dde8;border-radius:8px;padding:16px;margin:14px 0;box-shadow:0 10px 28px #10182814}
    .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px}.section{display:none}.section.active{display:block}
    input,select,textarea{width:100%;box-sizing:border-box;padding:10px;border:1px solid #d7dde8;border-radius:8px;margin:6px 0 10px;font:inherit}
    textarea{min-height:80px}table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:9px;border-bottom:1px solid #edf0f5;text-align:left;vertical-align:top}
    .metric{font-size:26px;font-weight:850}.pill{display:inline-block;border-radius:999px;background:#e7f7f4;color:#0f766e;padding:3px 8px;font-size:12px;font-weight:700}
    .chat{height:270px;overflow:auto;border:1px solid #d7dde8;background:#fbfcfe;border-radius:8px;padding:10px;white-space:pre-line}
    canvas{width:100%;height:260px;border:1px solid #edf0f5;border-radius:8px;background:#fff}
    .hide{display:none!important}.danger{color:#b42318}.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
  </style>
</head>
<body>
<header>
  <h1>Smart AI Shop Management System</h1>
  <div class="muted">Bán hàng, doanh thu, biểu đồ, recommendation, chatbot, tồn kho, gian lận, phân quyền user.</div>
  <div id="account" class="row" style="margin-top:10px"></div>
  <div id="tabs" class="tabs"></div>
</header>

<main>
  <section id="login" class="section active">
    <div class="grid" style="max-width:980px;margin:40px auto">
    <div class="card">
      <h2>Đăng nhập</h2>
      <p class="muted">Admin: admin/admin123 | Nhân viên: staff/staff123 | Khách: customer/customer123</p>
      <input id="loginUser" placeholder="username" value="admin">
      <input id="loginPass" placeholder="password" type="password" value="admin123">
      <button onclick="login()">Đăng nhập</button>
      <p id="loginError" class="danger"></p>
    </div>
    <div class="card">
      <h2>Dang ky tai khoan khach hang</h2>
      <input id="regName" placeholder="Ho ten">
      <input id="regEmail" placeholder="Email">
      <input id="regUsername" placeholder="Username">
      <input id="regPassword" placeholder="Password" type="password">
      <input id="regSegment" placeholder="Nhu cau, vi du: Sinh vien, Van phong, Gaming">
      <button onclick="registerAccount()">Dang ky va dang nhap</button>
      <p id="registerError" class="danger"></p>
    </div>
    </div>
  </section>

  <section id="dashboard" class="section">
    <div class="grid" id="metrics"></div>
    <div class="grid">
      <div class="card"><h2>Doanh thu theo tháng</h2><canvas id="monthChart" width="680" height="260"></canvas></div>
      <div class="card"><h2>Top sản phẩm bán chạy</h2><canvas id="topChart" width="680" height="260"></canvas></div>
      <div class="card"><h2>Doanh thu theo danh mục</h2><canvas id="categoryChart" width="680" height="260"></canvas></div>
    </div>
  </section>

  <section id="sales" class="section">
    <div class="grid">
      <div class="card">
        <h2>Bán hàng POS</h2>
        <select id="saleCustomer"></select>
        <select id="saleProduct"></select>
        <input id="saleQty" type="number" value="1" min="1">
        <select id="salePayment"><option>COD</option><option>Momo</option><option>The ngan hang</option></select>
        <button onclick="addCart()">Thêm vào giỏ</button>
        <div id="cartBox" class="card"></div>
        <button onclick="checkout()">Thanh toán</button>
      </div>
      <div class="card">
        <h2>Đơn hàng</h2>
        <table><thead><tr><th>Mã</th><th>Khách</th><th>Sản phẩm</th><th>Tổng</th></tr></thead><tbody id="orderRows"></tbody></table>
      </div>
    </div>
  </section>

  <section id="products" class="section">
    <div class="grid">
      <div class="card">
        <h2>Thêm sản phẩm</h2>
        <input id="pName" placeholder="Tên sản phẩm">
        <input id="pCategory" placeholder="Danh mục">
        <input id="pPrice" type="number" placeholder="Giá">
        <input id="pStock" type="number" placeholder="Tồn kho">
        <input id="pTags" placeholder="Tags AI">
        <textarea id="pDescription" placeholder="Mô tả"></textarea>
        <button onclick="addProduct()">Thêm sản phẩm</button>
      </div>
      <div class="card">
        <h2>Danh sách sản phẩm</h2>
        <table><thead><tr><th>Tên</th><th>Giá</th><th>Tồn</th></tr></thead><tbody id="productRows"></tbody></table>
      </div>
    </div>
  </section>

  <section id="customers" class="section">
    <div class="grid">
      <div class="card">
        <h2>Thêm khách hàng</h2>
        <input id="cName" placeholder="Tên khách">
        <input id="cEmail" placeholder="Email">
        <input id="cSegment" placeholder="Nhóm khách">
        <button onclick="addCustomer()">Thêm khách hàng</button>
      </div>
      <div class="card"><h2>Khách hàng</h2><table><tbody id="customerRows"></tbody></table></div>
    </div>
  </section>

  <section id="ai" class="section">
    <div class="grid">
      <div class="card">
        <h2>AI Chatbot</h2>
        <div class="chat" id="chatBox">AI: Xin chào, hãy hỏi tôi về sản phẩm.</div>
        <input id="chatInput" value="Tôi cần laptop dưới 20 triệu để học lập trình">
        <button onclick="sendChat()">Gửi</button>
      </div>
      <div class="card">
        <h2>Tìm kiếm tự nhiên</h2>
        <input id="searchText" value="tai nghe bluetooth học online dưới 3 triệu">
        <button onclick="aiSearch()">Tìm kiếm</button>
        <div id="searchResult"></div>
      </div>
      <div class="card">
        <h2>Gợi ý sản phẩm</h2>
        <select id="recCustomer"></select>
        <button onclick="loadRecommend()">Gợi ý</button>
        <div id="recommendResult"></div>
      </div>
      <div class="card">
        <h2>Sinh nội dung sản phẩm</h2>
        <input id="contentSeed" value="Áo thun nam màu đen">
        <button onclick="genContent()">Sinh nội dung</button>
        <pre id="contentOut"></pre>
      </div>
    </div>
  </section>

  <section id="operations" class="section">
    <div class="grid">
      <div class="card"><h2>Cảnh báo tồn kho</h2><table><tbody id="inventoryRows"></tbody></table></div>
      <div class="card"><h2>Phát hiện gian lận</h2><table><tbody id="fraudRows"></tbody></table></div>
      <div class="card">
        <h2>Phân tích review</h2>
        <select id="reviewProduct"></select>
        <select id="reviewCustomer"></select>
        <input id="reviewRating" type="number" min="1" max="5" value="5">
        <textarea id="reviewContent">Sản phẩm đẹp nhưng giao hàng chậm</textarea>
        <button onclick="addReview()">Thêm review</button>
        <table><tbody id="reviewRows"></tbody></table>
      </div>
    </div>
  </section>

  <section id="users" class="section">
    <div class="grid">
      <div class="card">
        <h2>Thêm user</h2>
        <input id="uUsername" placeholder="username">
        <input id="uPassword" placeholder="password">
        <input id="uFullName" placeholder="Họ tên">
        <select id="uRole"><option>admin</option><option>staff</option><option>customer</option></select>
        <select id="uCustomer"></select>
        <button onclick="addUser()">Thêm user</button>
      </div>
      <div class="card"><h2>Danh sách user</h2><table><tbody id="userRows"></tbody></table></div>
    </div>
  </section>
</main>

<script>
let ME=null, PRODUCTS=[], CUSTOMERS=[], ORDERS=[], CART=[];
const TABS=[
  ["dashboard","Dashboard",["admin","staff"]],
  ["sales","Bán hàng",["admin","staff"]],
  ["products","Sản phẩm",["admin","staff"]],
  ["customers","Khách hàng",["admin","staff"]],
  ["ai","AI gợi ý",["admin","staff","customer"]],
  ["operations","Vận hành",["admin","staff","customer"]],
  ["users","Phân quyền",["admin"]]
];
function money(v){return new Intl.NumberFormat("vi-VN").format(v||0)+" VND"}
function h(v){return String(v??"").replace(/[&<>]/g,m=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[m]))}
async function api(url,opt={}){let r=await fetch(url,{headers:{"Content-Type":"application/json"},...opt});let t=await r.text();if(!r.ok)throw Error(t);return t?JSON.parse(t):{}}
function post(url,data){return api(url,{method:"POST",body:JSON.stringify(data)})}
function openTab(id,btn){document.querySelectorAll(".section").forEach(s=>s.classList.remove("active"));document.getElementById(id).classList.add("active");document.querySelectorAll(".tab").forEach(t=>t.classList.remove("active"));if(btn)btn.classList.add("active")}
function buildTabs(){tabs.innerHTML=TABS.filter(t=>t[2].includes(ME.role)).map((t,i)=>`<button class="tab ${i?'':'active'}" onclick="openTab('${t[0]}',this)">${t[1]}</button>`).join("");openTab(TABS.filter(t=>t[2].includes(ME.role))[0][0],document.querySelector(".tab"))}
async function login(){try{let r=await post("/api/login",{username:loginUser.value,password:loginPass.value});ME=r.user;loginError.innerText="";login.classList.remove("active");account.innerHTML=`<span>Đang đăng nhập: <b>${h(ME.full_name)}</b> <span class="pill">${ME.role}</span></span><button class="secondary" onclick="logout()">Đăng xuất</button>`;buildTabs();await loadAll()}catch(e){loginError.innerText="Sai tài khoản hoặc mật khẩu"}}
function showLoggedIn(){document.getElementById("login").classList.remove("active");account.innerHTML=`<span>Dang dang nhap: <b>${h(ME.full_name)}</b> <span class="pill">${ME.role}</span></span><button class="secondary" onclick="logout()">Dang xuat</button>`}
async function doLogin(){try{let r=await post("/api/login",{username:loginUser.value,password:loginPass.value});ME=r.user;loginError.innerText="";showLoggedIn();buildTabs();await loadAll()}catch(e){loginError.innerText="Sai tai khoan hoac mat khau"}}
async function registerAccount(){try{let r=await post("/api/register",{full_name:regName.value,email:regEmail.value,username:regUsername.value,password:regPassword.value,segment:regSegment.value});ME=r.user;registerError.innerText="";showLoggedIn();buildTabs();await loadAll()}catch(e){try{registerError.innerText=JSON.parse(e.message).error}catch(_){registerError.innerText="Dang ky that bai"}}}
async function login(){return doLogin()}
async function logout(){await post("/api/logout",{});location.reload()}
async function boot(){let r=await api("/api/me");if(r.user){ME=r.user;login.classList.remove("active");account.innerHTML=`<span>Đang đăng nhập: <b>${h(ME.full_name)}</b> <span class="pill">${ME.role}</span></span><button class="secondary" onclick="logout()">Đăng xuất</button>`;buildTabs();await loadAll()}}
function productOptions(){return PRODUCTS.map(p=>`<option value="${p.id}">${h(p.name)} - tồn ${p.stock}</option>`).join("")}
function customerOptions(){return CUSTOMERS.map(c=>`<option value="${c.id}">${h(c.name)} - ${h(c.segment)}</option>`).join("")}
async function loadAll(){
  PRODUCTS=await api("/api/products"); CUSTOMERS=await api("/api/customers"); ORDERS=await api("/api/orders");
  productRows.innerHTML=PRODUCTS.map(p=>`<tr><td><b>${h(p.name)}</b><br><span class=pill>${h(p.category)}</span></td><td>${money(p.price)}</td><td>${p.stock}</td></tr>`).join("");
  customerRows.innerHTML=CUSTOMERS.map(c=>`<tr><td>${h(c.name)}</td><td>${h(c.email)}</td><td>${h(c.segment)}</td></tr>`).join("");
  saleProduct.innerHTML=reviewProduct.innerHTML=productOptions(); saleCustomer.innerHTML=recCustomer.innerHTML=reviewCustomer.innerHTML=uCustomer.innerHTML=customerOptions();
  orderRows.innerHTML=ORDERS.map(o=>`<tr><td>#${o.id}<br>${o.order_date}</td><td>${h(o.customer_name)}</td><td>${o.items.map(i=>h(i.name)+" x "+i.quantity).join("<br>")}</td><td>${money(o.total)}</td></tr>`).join("");
  if(ME.role!="customer"){await loadAnalytics(); inventoryRows.innerHTML=(await api("/api/inventory")).map(x=>`<tr><td>${h(x.name)}</td><td>Tồn ${x.stock}</td><td>7 ngày: ${x.forecast_7_days}</td><td>Nhập: <b>${x.suggested_import}</b></td></tr>`).join("")}
  try{fraudRows.innerHTML=(await api("/api/fraud")).map(x=>`<tr><td>${x.type}</td><td>${h(x.target)}</td><td>${x.score}</td><td>${h(x.reasons)}</td></tr>`).join("")}catch(e){fraudRows.innerHTML="<tr><td>Chỉ admin xem được gian lận</td></tr>"}
  let reviews=await api("/api/reviews"); reviewRows.innerHTML=reviews.map(r=>`<tr><td>${h(r.product_name)}</td><td>${h(r.content)}</td><td>${r.sentiment.label}: +${r.sentiment.positive}% -${r.sentiment.negative}%</td></tr>`).join("");
  if(ME.role=="admin"){let users=await api("/api/users"); userRows.innerHTML=users.map(u=>`<tr><td>${h(u.username)}</td><td>${h(u.full_name)}</td><td><span class=pill>${u.role}</span></td></tr>`).join("")}
}
async function loadAnalytics(){let a=await api("/api/analytics");metrics.innerHTML=[["Tổng doanh thu",money(a.total_revenue)],["Doanh thu hôm nay",money(a.today_revenue)],["Doanh thu tháng",money(a.month_revenue)],["Đơn hàng",a.orders],["TB mỗi đơn",money(a.avg_order)],["Dự đoán",money(a.forecast.predicted_revenue)]].map(x=>`<div class=card><div class=muted>${x[0]}</div><div class=metric>${x[1]}</div></div>`).join("");drawChart(monthChart,a.by_month,"Doanh thu tháng");drawChart(topChart,a.top_products,"Sản phẩm bán chạy");drawChart(categoryChart,a.by_category,"Danh mục")}
function drawChart(canvas,data,title){let ctx=canvas.getContext("2d"),w=canvas.width,h=canvas.height;ctx.clearRect(0,0,w,h);ctx.fillStyle="#182230";ctx.font="15px Segoe UI";ctx.fillText(title,16,24);let max=Math.max(...data.map(x=>x.value),1),barW=(w-40)/Math.max(data.length,1);data.forEach((x,i)=>{let bh=(h-70)*x.value/max;let px=20+i*barW,py=h-35-bh;ctx.fillStyle="#0f766e";ctx.fillRect(px,py,Math.max(18,barW-10),bh);ctx.fillStyle="#667085";ctx.font="11px Segoe UI";ctx.fillText(String(x.label).slice(0,10),px,h-12)})}
async function addProduct(){await post("/api/products",{name:pName.value,category:pCategory.value,price:pPrice.value,stock:pStock.value,reorder_level:10,warranty_months:12,tags:pTags.value,description:pDescription.value});await loadAll()}
async function addCustomer(){await post("/api/customers",{name:cName.value,email:cEmail.value,segment:cSegment.value});await loadAll()}
function addCart(){let p=PRODUCTS.find(x=>x.id==saleProduct.value),q=Number(saleQty.value||1);let old=CART.find(x=>x.product_id==p.id);if(old)old.quantity+=q;else CART.push({product_id:p.id,quantity:q,name:p.name,price:p.price});renderCart()}
function renderCart(){cartBox.innerHTML=CART.length?CART.map(x=>`${h(x.name)} x ${x.quantity} = ${money(x.price*x.quantity)}`).join("<br>")+"<hr><b>Tổng: "+money(CART.reduce((s,x)=>s+x.price*x.quantity,0))+"</b>":"Giỏ hàng trống"}
async function checkout(){if(!CART.length)return alert("Chưa có sản phẩm");await post("/api/sales",{customer_id:saleCustomer.value,payment_method:salePayment.value,shipping_fee:0,address:"POS",items:CART});CART=[];renderCart();await loadAll();alert("Đã bán hàng thành công")}
async function sendChat(){let m=chatInput.value;chatBox.innerText+="\nBạn: "+m;let r=await post("/api/chat",{message:m});chatBox.innerText+="\nAI: "+r.answer+"\n"+(r.products||[]).map(p=>p.name+" - "+money(p.price)).join("\n")}
async function aiSearch(){let r=await post("/api/search",{query:searchText.value});searchResult.innerHTML=r.map(p=>`<div class=card><b>${h(p.name)}</b><br>${money(p.price)}<br>${h(p.reason)}</div>`).join("")}
async function loadRecommend(){let r=await post("/api/recommend",{customer_id:recCustomer.value});recommendResult.innerHTML=r.map(p=>`<div class=card><b>${h(p.name)}</b><br>${money(p.price)}<br>${h(p.reason)}</div>`).join("")}
async function genContent(){let r=await post("/api/content",{seed:contentSeed.value});contentOut.innerText=JSON.stringify(r,null,2)}
async function addReview(){await post("/api/reviews",{product_id:reviewProduct.value,customer_id:reviewCustomer.value,rating:reviewRating.value,content:reviewContent.value});await loadAll()}
async function addUser(){await post("/api/users",{username:uUsername.value,password:uPassword.value,role:uRole.value,full_name:uFullName.value,customer_id:uRole.value=="customer"?uCustomer.value:null});await loadAll()}
async function boot(){let r=await api("/api/me");if(r.user){ME=r.user;showLoggedIn();buildTabs();await loadAll()}}
boot();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    init_db()
    print(f"Mo trinh duyet: http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), App).serve_forever()
