# -*- coding: utf-8 -*-

import csv
import hashlib
import hmac
import os
import re
import shutil
import sqlite3
import threading
import json
from io import BytesIO
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import Canvas, filedialog, messagebox

import customtkinter as ctk
from PIL import Image

APP_NAME = "AIShop Desktop V5"
BASE_DIR = Path(__file__).resolve().parent
DB = BASE_DIR / "aishop_v5.db"
ASSET_DIR = BASE_DIR / "aishop_assets"
PRODUCT_IMAGE_DIR = ASSET_DIR / "products"
QR_IMAGE_NAME = "qr_payment"
DEFAULT_QR_IMAGE = Path(__file__).with_name("qr_mb.png")
# ====== SEPAY CONFIG ======
# Hãy nhập API của bạn vào đây
SEPAY_API_TOKEN = "ZLR2VZN4GQDEAGXAVHM1JRSKFJFMW6KP0H9NSY5UG9XBOJQRUNIRHXLVTL07WYTB"

# Hãy nhập thông tin tài khoản nhận tiền của bạn vào đây
SEPAY_BANK_CODE = "MBBank"
SEPAY_ACCOUNT_NUMBER = "3335292301"
SEPAY_ACCOUNT_NAME = "NGUYEN DANG THIEN NHAN"

SEPAY_QR_URL = "https://qr.sepay.vn/img"
SEPAY_TRANSACTION_API = "https://userapi.sepay.vn/v2/transactions"
PAYMENTS = ("Tiền mặt", "Chuyển khoản QR")
ORDER_STATUSES = ("Chờ xác nhận", "Đang giao", "Đã giao", "Đã hủy")

BG = "#f6f8fc"
CARD = "#ffffff"
DARK = "#0f172a"
SIDEBAR = "#111827"
PURPLE = "#7c3aed"
PURPLE_DARK = "#6d28d9"
BLUE = "#2563eb"
GREEN = "#059669"
ORANGE = "#ea580c"
RED = "#dc2626"
TEXT = "#111827"
MUTED = "#667085"
LINE = "#e5e7eb"

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today():
    return date.today().isoformat()


def money(value):
    return f"{int(value or 0):,}đ".replace(",", ".")


def normalize(text):
    return re.sub(r"\s+", " ", str(text or "").lower()).strip()


def hash_password(password, salt=None):
    salt = salt or os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        str(password).encode("utf-8"),
        salt.encode("utf-8"),
        120000,
    ).hex()
    return f"pbkdf2${salt}${digest}"


def verify_password(password, stored):
    if not stored or not str(stored).startswith("pbkdf2$"):
        return False
    try:
        _, salt, digest = stored.split("$", 2)
    except ValueError:
        return False
    expected = hash_password(password, salt).split("$", 2)[2]
    return hmac.compare_digest(expected, digest)


def connect():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def rows(sql, params=()):
    with connect() as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def one(sql, params=()):
    with connect() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None


def get_setting(setting_key, default=""):
    with connect() as conn:
        row = conn.execute(
            "SELECT setting_value FROM settings WHERE setting_key=?",
            (setting_key,),
        ).fetchone()
        return row["setting_value"] if row else default


def set_setting(setting_key, setting_value):
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO settings(setting_key, setting_value)
            VALUES(?, ?)
            ON CONFLICT(setting_key)
            DO UPDATE SET setting_value=excluded.setting_value
            """,
            (setting_key, setting_value),
        )


def get_qr_image_path():
    saved = get_setting("qr_image_path", "")
    if saved and Path(saved).exists():
        return Path(saved)
    if DEFAULT_QR_IMAGE.exists():
        return DEFAULT_QR_IMAGE
    return None
def asset_relative(path):
    path = Path(path).resolve()
    return path.relative_to(BASE_DIR.resolve()).as_posix()


def resolve_asset_path(value):
    if not value:
        return None

    value = str(value).replace("\\", "/")
    path = Path(value)

    if path.exists():
        return path

    local_path = BASE_DIR / value
    if local_path.exists():
        return local_path

    # Sửa các đường dẫn kiểu /Users/Admin/... trên Windows
    marker = "aishop_assets/"
    if marker in value:
        rel = value[value.index(marker):]
        local_path = BASE_DIR / rel
        if local_path.exists():
            return local_path

    return None
def to_relative_asset_path(path):
    path = Path(path)
    try:
        return path.resolve().relative_to(BASE_DIR.resolve()).as_posix()
    except ValueError:
        return str(path)


def resolve_asset_path(value):
    if not value:
        return None

    path = Path(value)

    if path.is_absolute() and path.exists():
        return path

    local_path = BASE_DIR / value
    if local_path.exists():
        return local_path

    product_path = PRODUCT_IMAGE_DIR / value
    if product_path.exists():
        return product_path

    return None

def build_payment_code(order_id):
    return f"AISHOPDH{int(order_id):05d}"


def build_sepay_qr_url(amount, payment_code):
    query = urlencode({
        "acc": SEPAY_ACCOUNT_NUMBER,
        "bank": SEPAY_BANK_CODE,
        "amount": int(amount),
        "des": payment_code,
        "template": "compact",
    })
    return f"{SEPAY_QR_URL}?{query}"


def load_remote_image(url, timeout=15):
    request = Request(url, headers={"User-Agent": "AIShopDesktop/1.0"})
    with urlopen(request, timeout=timeout) as response:
        data = response.read()
    return Image.open(BytesIO(data))


def fetch_sepay_transactions(payment_code, amount):
    if not SEPAY_API_TOKEN or SEPAY_API_TOKEN == "HAY_NHAP_API_CUA_BAN_VAO_DAY":
        raise ValueError("Bạn chưa nhập API SePay")

    amount = int(amount)
    short_code = payment_code.replace("AISHOP", "")

    query = urlencode({
        "q": payment_code,
        "amount_in_min": amount,
        "amount_in_max": amount,
        "transfer_type": "in",
        "per_page": 100,
    })

    request = Request(
        f"{SEPAY_TRANSACTION_API}?{query}",
        headers={
            "Authorization": f"Bearer {SEPAY_API_TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "AIShopDesktop/1.0",
        },
    )

    with urlopen(request, timeout=20) as response:
        raw = response.read().decode("utf-8")

    payload = json.loads(raw)
    data = payload.get("data", [])
    if not isinstance(data, list):
        data = []

    matched = []
    for tx in data:
        content = str(tx.get("transaction_content") or "").upper()
        tx_code = str(tx.get("code") or "").upper()
        transfer_type = str(tx.get("transfer_type") or "").lower()

        amount_in = tx.get("amount_in") or 0
        try:
            amount_in = int(float(amount_in))
        except Exception:
            amount_in = 0

        has_code = (
            payment_code.upper() in content
            or short_code.upper() in content
            or payment_code.upper() == tx_code
            or short_code.upper() == tx_code
        )

        if has_code and transfer_type == "in" and amount_in == amount:
            matched.append(tx)

    return matched


def mark_order_paid_if_matched(order_id):
    order = one("SELECT * FROM orders WHERE id=?", (order_id,))
    if not order:
        raise ValueError("Không tìm thấy đơn hàng")

    payment_code = order.get("payment_code") or build_payment_code(order_id)
    total = one(
        """
        SELECT SUM(quantity * unit_price) total
        FROM order_items
        WHERE order_id=?
        """,
        (order_id,),
    )["total"] or 0

    matches = fetch_sepay_transactions(payment_code, total)
    if not matches:
        return False

    tx = matches[0]
    tx_id = str(
        tx.get("id")
        or tx.get("reference_number")
        or tx.get("referenceCode")
        or tx.get("transaction_id")
        or ""
    )

    with connect() as conn:
        conn.execute(
            """
            UPDATE orders
            SET payment_status='paid',
                paid_at=?,
                sepay_transaction_id=?,
                status='Chờ xác nhận'
            WHERE id=?
            """,
            (now_text(), tx_id, order_id),
        )

    return True


def required(value, label, min_len=1, max_len=300):
    value = str(value or "").strip()
    if len(value) < min_len:
        raise ValueError(f"{label} phải có ít nhất {min_len} ký tự")
    if len(value) > max_len:
        raise ValueError(f"{label} quá dài")
    return value


def to_int(value, label, minimum=0, maximum=1_000_000_000):
    try:
        number = int(str(value).strip())
    except Exception as exc:
        raise ValueError(f"{label} không hợp lệ") from exc
    if number < minimum:
        raise ValueError(f"{label} phải lớn hơn hoặc bằng {minimum}")
    if number > maximum:
        raise ValueError(f"{label} quá lớn")
    return number


def init_db():
    PRODUCT_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('seller','buyer')),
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
                price INTEGER NOT NULL CHECK(price > 0),
                stock INTEGER NOT NULL CHECK(stock >= 0),
                reorder_level INTEGER NOT NULL DEFAULT 5,
                tags TEXT DEFAULT '',
                description TEXT DEFAULT '',
                image_path TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                buyer_id INTEGER NOT NULL,
                order_date TEXT NOT NULL,
                status TEXT NOT NULL,
                payment TEXT NOT NULL,
                shipping_address TEXT NOT NULL,
                note TEXT DEFAULT '',
                FOREIGN KEY(buyer_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS order_items(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                unit_price INTEGER NOT NULL CHECK(unit_price > 0),
                FOREIGN KEY(order_id) REFERENCES orders(id),
                FOREIGN KEY(product_id) REFERENCES products(id)
            );

            CREATE TABLE IF NOT EXISTS reviews(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                buyer_id INTEGER NOT NULL,
                rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(product_id) REFERENCES products(id),
                FOREIGN KEY(buyer_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS settings(
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT DEFAULT ''
            );
            """
        )
        existing_order_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(orders)").fetchall()
        }

        if "payment_code" not in existing_order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN payment_code TEXT DEFAULT ''")

        if "payment_status" not in existing_order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN payment_status TEXT DEFAULT 'unpaid'")

        if "paid_at" not in existing_order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN paid_at TEXT DEFAULT ''")

        if "sepay_transaction_id" not in existing_order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN sepay_transaction_id TEXT DEFAULT ''")
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            conn.executemany(
                """
                INSERT INTO users(username,password_hash,role,full_name,email,phone,address,created_at)
                VALUES(?,?,?,?,?,?,?,?)
                """,
                [
                    (
                        "ndtn07",
                        hash_password("ndtn2317"),
                        "seller",
                        "Thiện Nhân",
                        "seller@aishop.local",
                        "3335292301",
                        "Kho AIShop",
                        now_text(),
                    ),
                    (
                        "khach",
                        hash_password("khach123"),
                        "buyer",
                        "Khách Demo",
                        "khach@example.com",
                        "0901234567",
                        "TP.HCM",
                        now_text(),
                    ),
                ],
            )

        seller = conn.execute("SELECT id FROM users WHERE role='seller' ORDER BY id LIMIT 1").fetchone()
        if seller:
            conn.execute(
                "UPDATE users SET username=?, password_hash=?, full_name=?, phone=? WHERE id=?",
                ("ndtn07", hash_password("ndtn2317"), "Thiện Nhân", "3335292301", seller["id"]),
            )

        if conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            conn.executemany(
                """
                INSERT INTO products(name,category,price,stock,reorder_level,tags,description,image_path,status,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                [
                    (
                        "Laptop Dell Inspiron 15",
                        "Laptop",
                        15990000,
                        20,
                        5,
                        "laptop dell sinh viên học tập văn phòng",
                        "Laptop học tập, SSD 512GB, phù hợp sinh viên và văn phòng.",
                        "",
                        "active",
                        now_text(),
                    ),
                    (
                        "Tai nghe Bluetooth XYZ",
                        "Phụ kiện",
                        790000,
                        45,
                        8,
                        "Tai nghe bluetooth âm thanh pin tốt",
                        "Tai nghe không dây, pin lâu, âm thanh rõ.",
                        "",
                        "active",
                        now_text(),
                    ),
                    (
                        "Bàn phím cơ Gaming",
                        "Phụ kiện",
                        990000,
                        30,
                        6,
                        "bàn phím cơ gaming led",
                        "Bàn phím cơ gõ tốt, có LED, phù hợp học tập và chơi game.",
                        "",
                        "active",
                        now_text(),
                    ),
                    (
                        "iPhone 15 Pro",
                        "Điện thoại",
                        28990000,
                        10,
                        3,
                        "iphone điện thoại apple",
                        "Điện thoại cao cấp, hiệu năng mạnh, camera đẹp.",
                        "",
                        "active",
                        now_text(),
                    ),
                    (
                        "Chuột Logitech Silent",
                        "Phụ kiện",
                        350000,
                        60,
                        10,
                        "chuột không dây logitech silent",
                        "Chuột không dây nhỏ gọn, ít tiếng ồn.",
                        "",
                        "active",
                        now_text(),
                    ),
                ],
            )


class AIShopV5(ctk.CTk):
    def __init__(self):
        super().__init__()
        init_db()
        self.title(APP_NAME)
        self.geometry("1320x820")
        self.minsize(1120, 720)
        self.user = None
        self.cart = {}
        self.content = None
        self.topbar = None
        self.image_refs = []
        self.selected_product_id = None
        self.product_image_value = ctk.StringVar(value="")
        self.show_login()

    def label(self, parent, text, size=14, weight="normal", color=TEXT, **kwargs):
        return ctk.CTkLabel(
            parent,
            text=text,
            font=ctk.CTkFont(size=size, weight=weight),
            text_color=color,
            **kwargs,
        )

    def clear_window(self):
        self.image_refs = []
        for child in self.winfo_children():
            child.destroy()

    def show_dialog(self, title, message, kind="info"):
        colors = {
            "info": ("#2563eb", "#dbeafe", "i"),
            "success": ("#059669", "#dcfce7", "✓"),
            "warning": ("#ea580c", "#ffedd5", "!"),
            "error": ("#dc2626", "#fee2e2", "x"),
        }
        accent, badge_bg, icon_text = colors.get(kind, colors["info"])

        dialog = ctk.CTkToplevel(self)
        dialog.title(title)
        dialog.geometry("420x230")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        dialog.configure(fg_color="#ffffff")

        self.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() - 420) // 2
        y = self.winfo_y() + (self.winfo_height() - 230) // 2
        dialog.geometry(f"420x230+{max(x, 0)}+{max(y, 0)}")

        header = ctk.CTkFrame(dialog, fg_color="#ffffff")
        header.pack(fill="x", padx=22, pady=(20, 8))

        badge = ctk.CTkFrame(header, width=54, height=54, corner_radius=18, fg_color=badge_bg)
        badge.pack(side="left", padx=(0, 14))
        badge.pack_propagate(False)
        ctk.CTkLabel(badge, text=icon_text, font=("Arial", 24, "bold"), text_color=accent).pack(expand=True)

        text_box = ctk.CTkFrame(header, fg_color="transparent")
        text_box.pack(side="left", fill="both", expand=True)
        ctk.CTkLabel(text_box, text=title, font=("Arial", 19, "bold"), text_color=TEXT, anchor="w").pack(anchor="w")
        ctk.CTkLabel(
            text_box,
            text=str(message),
            font=("Arial", 13),
            text_color=MUTED,
            justify="left",
            wraplength=285,
            anchor="w",
        ).pack(anchor="w", pady=(6, 0))

        ctk.CTkFrame(dialog, height=1, fg_color=LINE).pack(fill="x", padx=22, pady=(8, 14))

        button_row = ctk.CTkFrame(dialog, fg_color="#ffffff")
        button_row.pack(fill="x", padx=22, pady=(0, 18))
        ok_button = ctk.CTkButton(
            button_row,
            text="OK",
            height=42,
            fg_color=accent,
            hover_color=accent,
            command=dialog.destroy,
        )
        ok_button.pack(side="right", fill="x", expand=True)
        dialog.bind("<Return>", lambda _event: dialog.destroy())
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.after(80, ok_button.focus_set)
        self.wait_window(dialog)

    def show_info(self, title, message):
        kind = "success" if str(title).lower() in {"thành công", "success"} else "info"
        self.show_dialog(title, message, kind)

    def show_warning(self, title, message):
        self.show_dialog(title, message, "warning")

    def show_error(self, title, message):
        self.show_dialog(title, message, "error")

    def show_sepay_payment_window(self, order_id, amount, payment_code):
        qr_url = build_sepay_qr_url(amount, payment_code)
        checking = {"active": True, "running": False, "count": 0}

        dialog = ctk.CTkToplevel(self)
        dialog.title("Thanh toán QR SePay")
        dialog.geometry("560x760")
        dialog.resizable(True, True)
        dialog.transient(self)
        dialog.grab_set()
        dialog.configure(fg_color="#ffffff")

        header = ctk.CTkFrame(dialog, fg_color="#ffffff")
        header.pack(fill="x", padx=24, pady=(20, 8))

        self.label(header, "Thanh toán chuyển khoản QR", 24, "bold", TEXT).pack(anchor="w")
        self.label(header, f"Mã đơn: #{order_id} | Số tiền: {money(amount)}", 15, "bold", BLUE).pack(anchor="w",
                                                                                                     pady=(6, 0))
        self.label(header, f"Nội dung chuyển khoản: {payment_code}", 15, "bold", RED).pack(anchor="w", pady=(6, 0))

        status_label = self.label(
            header,
            "App đang tự kiểm tra thanh toán mỗi 5 giây...",
            13,
            "normal",
            ORANGE,
        )
        status_label.pack(anchor="w", pady=(10, 0))

        body = ctk.CTkScrollableFrame(dialog, fg_color="#ffffff")
        body.pack(fill="both", expand=True, padx=24, pady=(0, 12))

        qr_box = ctk.CTkFrame(body, fg_color="#f8fafc", corner_radius=18)
        qr_box.pack(fill="x", pady=12)

        try:
            pil_image = load_remote_image(qr_url)
            qr_image = ctk.CTkImage(
                light_image=pil_image,
                dark_image=pil_image,
                size=(330, 430),
            )
            self.image_refs.append(qr_image)
            ctk.CTkLabel(qr_box, image=qr_image, text="").pack(pady=18)
        except Exception as exc:
            self.label(qr_box, f"Không tải được QR: {exc}", 13, "bold", RED, wraplength=430).pack(padx=18, pady=30)
            self.label(qr_box, qr_url, 11, "normal", MUTED, wraplength=430).pack(padx=18, pady=(0, 18))

        info = (
            f"Ngân hàng: {SEPAY_BANK_CODE}\n"
            f"Số tài khoản: {SEPAY_ACCOUNT_NUMBER}\n"
            f"Chủ tài khoản: {SEPAY_ACCOUNT_NAME}\n"
            f"Số tiền: {money(amount)}\n"
            f"Nội dung: {payment_code}"
        )
        self.label(body, info, 13, "normal", MUTED, justify="left").pack(anchor="w", pady=(0, 14))

        button_row = ctk.CTkFrame(dialog, fg_color="#ffffff")
        button_row.pack(fill="x", padx=24, pady=(0, 18))

        def stop_checking():
            checking["active"] = False
            dialog.destroy()

        def finish_paid():
            checking["active"] = False
            status_label.configure(text="Đã nhận thanh toán. Đơn hàng đã được cập nhật.", text_color=GREEN)
            self.show_info("Thành công", "Đã xác nhận thanh toán qua SePay.")
            dialog.destroy()
            self.show_orders()

        def check_payment_once(manual=False):
            if checking["running"]:
                return
            checking["running"] = True
            checking["count"] += 1
            status_label.configure(
                text=f"Đang kiểm tra thanh toán... lần {checking['count']}",
                text_color=ORANGE,
            )

            def worker():
                try:
                    paid = mark_order_paid_if_matched(order_id)

                    def done():
                        checking["running"] = False
                        if paid:
                            finish_paid()
                        else:
                            status_label.configure(
                                text="Chưa thấy giao dịch phù hợp. App sẽ tự kiểm tra lại sau 5 giây.",
                                text_color=ORANGE,
                            )
                            if checking["active"]:
                                dialog.after(2000, check_payment_once)

                    dialog.after(0, done)
                except Exception as exc:
                    def failed():
                        checking["running"] = False
                        status_label.configure(text=f"Lỗi kiểm tra: {exc}", text_color=RED)
                        if checking["active"] and not manual:
                            dialog.after(2000, check_payment_once)

                    dialog.after(0, failed)

            threading.Thread(target=worker, daemon=True).start()

        ctk.CTkButton(
            button_row,
            text="Kiểm tra ngay",
            height=44,
            fg_color=PURPLE,
            hover_color=PURPLE_DARK,
            command=lambda: check_payment_once(manual=True),
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            button_row,
            text="Đóng",
            height=44,
            fg_color=DARK,
            hover_color="#334155",
            command=stop_checking,
        ).pack(side="left", fill="x", expand=True, padx=(6, 0))

        dialog.protocol("WM_DELETE_WINDOW", stop_checking)
        dialog.after(1200, check_payment_once)

        def check_payment():
            try:
                paid = mark_order_paid_if_matched(order_id)
                if paid:
                    status_label.configure(text="Đã nhận thanh toán. Đơn hàng đã được cập nhật.", text_color=GREEN)
                    self.show_info("Thành công", "Đã xác nhận thanh toán qua SePay.")
                    dialog.destroy()
                    self.show_orders()
                else:
                    status_label.configure(text="Chưa tìm thấy giao dịch phù hợp. Hãy thử lại sau vài giây.",
                                           text_color=ORANGE)
            except Exception as exc:
                status_label.configure(text=str(exc), text_color=RED)

        ctk.CTkButton(dialog, text="Kiểm tra thanh toán", height=44, fg_color=PURPLE, hover_color=PURPLE_DARK,
                      command=check_payment).pack(fill="x", padx=24, pady=(0, 8))
        ctk.CTkButton(dialog, text="Đóng", height=40, fg_color=DARK, hover_color="#334155",
                      command=dialog.destroy).pack(fill="x", padx=24)

    def clear_content(self):
        self.image_refs = []
        if not self.content:
            return
        for child in self.content.winfo_children():
            child.destroy()

    def page_title(self, title, subtitle=""):
        header = ctk.CTkFrame(self.content, fg_color="transparent")
        header.pack(fill="x", pady=(0, 18))
        self.label(header, title, 28, "bold", TEXT).pack(anchor="w")
        if subtitle:
            self.label(header, subtitle, 14, "normal", MUTED).pack(anchor="w", pady=(4, 0))

    def product_image_widget(self, parent, product, size=(110, 86)):
        path = resolve_asset_path(product.get("image_path") or "")
        if path:
            try:
                image = ctk.CTkImage(
                    light_image=Image.open(path),
                    dark_image=Image.open(path),
                    size=size,
                )
                self.image_refs.append(image)
                return ctk.CTkLabel(parent, image=image, text="")
            except Exception:
                pass
        return ctk.CTkLabel(
            parent,
            text="No Image",
            width=size[0],
            height=size[1],
            fg_color="#eef2f7",
            text_color=MUTED,
            corner_radius=14,
        )

    def show_login(self):
        self.clear_window()
        self.configure(fg_color="#eef3fb")

        root = ctk.CTkFrame(self, fg_color="transparent")
        root.pack(fill="both", expand=True)

        left = ctk.CTkScrollableFrame(root, fg_color=DARK, corner_radius=0)
        left.pack(side="left", fill="both", expand=True)

        brand = ctk.CTkFrame(left, fg_color="transparent")
        brand.pack(anchor="w", padx=58, pady=(58, 20))
        logo = ctk.CTkFrame(brand, width=58, height=58, fg_color=PURPLE, corner_radius=16)
        logo.pack(side="left", padx=(0, 14))
        logo.pack_propagate(False)
        self.label(logo, "AI", 22, "bold", "#ffffff").pack(expand=True)

        brand_text = ctk.CTkFrame(brand, fg_color="transparent")
        brand_text.pack(side="left")
        self.label(brand_text, "AIShop", 30, "bold", "#ffffff").pack(anchor="w")
        self.label(brand_text, "Smart Commerce Desktop", 14, "normal", "#94a3b8").pack(anchor="w")

        hero = ctk.CTkFrame(left, fg_color="transparent")
        hero.pack(fill="both", expand=True, padx=58, pady=(28, 58))
        self.label(
            hero,
            "Quản lý bán hàng\nhiện đại hơn,\nthông minh hơn.",
            42,
            "bold",
            "#ffffff",
            justify="left",
        ).pack(anchor="w")
        self.label(
            hero,
            "Theo dõi doanh thu, sản phẩm, đơn hàng, khách hàng, thanh toán QR và báo cáo bán hàng.",
            16,
            "normal",
            "#cbd5e1",
            wraplength=620,
            justify="left",
        ).pack(anchor="w", pady=(18, 30))

        for title, desc in [
            ("Sản phẩm", "Thêm, sửa, xóa, quản lý tồn kho và ảnh mô tả."),
            ("Đơn hàng", "Theo dõi đơn hàng và cập nhật trạng thái."),
            ("Thanh toán", "Cho khách chọn tiền mặt hoặc chuyển khoản QR."),
            ("Biểu đồ", "Xem doanh thu và danh mục bán chạy."),
        ]:
            item = ctk.CTkFrame(hero, fg_color="#172033", corner_radius=18)
            item.pack(fill="x", pady=8)
            self.label(item, title, 18, "bold", "#ffffff").pack(anchor="w", padx=18, pady=(14, 2))
            self.label(item, desc, 13, "normal", "#94a3b8").pack(anchor="w", padx=18, pady=(0, 14))

        right = ctk.CTkFrame(root, fg_color="#ffffff", width=500, corner_radius=0)
        right.pack(side="right", fill="both")
        right.pack_propagate(False)

        form = ctk.CTkScrollableFrame(right, fg_color="#ffffff", corner_radius=0)
        form.pack(fill="both", expand=True, padx=28, pady=28)
        self.label(form, "Đăng nhập", 32, "bold").pack(anchor="w")
        self.label(form, "Chào mừng bạn quay lại AIShop.", 14, "normal", MUTED).pack(anchor="w", pady=(4, 28))

        username = ctk.CTkEntry(form, placeholder_text="Tên đăng nhập", height=46, corner_radius=12)
        username.pack(fill="x", pady=8)
        password = ctk.CTkEntry(form, placeholder_text="Mật khẩu", show="*", height=46, corner_radius=12)
        password.pack(fill="x", pady=8)

        def submit_login():
            user = one("SELECT * FROM users WHERE username=?", (username.get().strip(),))
            if not user or not verify_password(password.get(), user["password_hash"]):
                self.show_error("Lỗi", "Sai tài khoản hoặc mật khẩu")
                return
            user.pop("password_hash", None)
            self.user = user
            self.cart = {}
            self.show_main()

        ctk.CTkButton(
            form,
            text="Đăng nhập",
            height=46,
            corner_radius=12,
            fg_color=PURPLE,
            hover_color=PURPLE_DARK,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=submit_login,
        ).pack(fill="x", pady=(16, 16))

        ctk.CTkFrame(form, height=1, fg_color=LINE).pack(fill="x", pady=18)
        self.label(form, "Đăng ký khách hàng", 20, "bold").pack(anchor="w", pady=(0, 10))
        reg_name = ctk.CTkEntry(form, placeholder_text="Họ tên", height=40, corner_radius=10)
        reg_email = ctk.CTkEntry(form, placeholder_text="Email", height=40, corner_radius=10)
        reg_phone = ctk.CTkEntry(form, placeholder_text="Số điện thoại", height=40, corner_radius=10)
        reg_address = ctk.CTkEntry(form, placeholder_text="Địa chỉ", height=40, corner_radius=10)
        reg_user = ctk.CTkEntry(form, placeholder_text="Tên đăng nhập", height=40, corner_radius=10)
        reg_pass = ctk.CTkEntry(form, placeholder_text="Mật khẩu", show="*", height=40, corner_radius=10)

        for widget in [reg_name, reg_email, reg_phone, reg_address, reg_user]:
            widget.pack(fill="x", pady=5)
        reg_pass.pack(fill="x", pady=(5, 2))
        self.label(form, "Mật khẩu tối thiểu 6 ký tự", 12, "normal", MUTED).pack(anchor="w", pady=(0, 8))

        def register():
            try:
                full_name = required(reg_name.get(), "Họ tên", 2, 80)
                email = required(reg_email.get(), "Email", 5, 120)
                phone = reg_phone.get().strip()
                address = required(reg_address.get(), "Địa chỉ", 3, 200)
                user_name = required(reg_user.get(), "Tên đăng nhập", 3, 40)
                pass_value = required(reg_pass.get(), "Mật khẩu", 6, 100)
                if "@" not in email:
                    raise ValueError("Email không hợp lệ")
                with connect() as conn:
                    exists = conn.execute(
                        "SELECT id FROM users WHERE username=? OR email=?",
                        (user_name, email),
                    ).fetchone()
                    if exists:
                        raise ValueError("Tên đăng nhập hoặc email đã tồn tại")
                    cur = conn.execute(
                        """
                        INSERT INTO users(username,password_hash,role,full_name,email,phone,address,created_at)
                        VALUES(?,?,?,?,?,?,?,?)
                        """,
                        (user_name, hash_password(pass_value), "buyer", full_name, email, phone, address, now_text()),
                    )
                    user = dict(
                        conn.execute(
                            "SELECT id,username,role,full_name,email,phone,address,created_at FROM users WHERE id=?",
                            (cur.lastrowid,),
                        ).fetchone()
                    )
                self.user = user
                self.cart = {}
                self.show_main()
            except Exception as exc:
                self.show_error("Lỗi đăng ký", str(exc))

        ctk.CTkButton(
            form,
            text="Đăng ký và đăng nhập",
            height=42,
            corner_radius=12,
            fg_color=DARK,
            hover_color="#334155",
            command=register,
        ).pack(fill="x", pady=(12, 0))
        password.bind("<Return>", lambda _event: submit_login())

    def show_main(self):
        self.clear_window()
        self.configure(fg_color="#f5f7fb")

        shell = ctk.CTkFrame(self, fg_color="#f5f7fb")
        shell.pack(fill="both", expand=True)

        sidebar = ctk.CTkFrame(shell, width=260, fg_color="#0b1220", corner_radius=0)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        logo_row = ctk.CTkFrame(sidebar, fg_color="transparent")
        logo_row.pack(fill="x", padx=22, pady=(22, 18))
        logo = ctk.CTkFrame(logo_row, width=44, height=44, fg_color=PURPLE, corner_radius=12)
        logo.pack(side="left", padx=(0, 12))
        logo.pack_propagate(False)
        self.label(logo, "AI", 16, "bold", "#ffffff").pack(expand=True)
        brand = ctk.CTkFrame(logo_row, fg_color="transparent")
        brand.pack(side="left", fill="x", expand=True)
        self.label(brand, "AI Shop", 21, "bold", "#ffffff").pack(anchor="w")
        self.label(brand, "Smart Commerce", 12, "normal", "#94a3b8").pack(anchor="w")

        self.nav_items = []

        def set_active_nav(active_row, active_button):
            for row_item, button_item in self.nav_items:
                is_active = row_item == active_row
                row_item.configure(fg_color=PURPLE if is_active else "transparent")
                button_item.configure(
                    fg_color=PURPLE if is_active else "transparent",
                    hover_color=PURPLE_DARK if is_active else "#172033",
                    text_color="#ffffff" if is_active else "#d1d5db",
                    font=ctk.CTkFont(size=14, weight="bold" if is_active else "normal"),
                )

        def section(text):
            self.label(sidebar, text, 13, "bold", "#a78bfa").pack(anchor="w", padx=24, pady=(18, 7))

        def nav(text, command, active=False, badge=None):
            row = ctk.CTkFrame(sidebar, fg_color=PURPLE if active else "transparent", corner_radius=10)
            row.pack(fill="x", padx=14, pady=4)

            def run_command(row_ref=row):
                set_active_nav(row_ref, button)
                command()

            button = ctk.CTkButton(
                row,
                text=text,
                height=42,
                corner_radius=10,
                anchor="w",
                fg_color=PURPLE if active else "transparent",
                hover_color=PURPLE_DARK if active else "#172033",
                text_color="#ffffff" if active else "#d1d5db",
                font=ctk.CTkFont(size=14, weight="bold" if active else "normal"),
                command=run_command,
            )
            button.pack(side="left", fill="x", expand=True)
            self.nav_items.append((row, button))

            if badge:
                badge_box = ctk.CTkFrame(row, fg_color="#9333ea", corner_radius=10, width=38, height=22)
                badge_box.pack(side="right", padx=(0, 10))
                badge_box.pack_propagate(False)
                self.label(badge_box, str(badge), 11, "bold", "#ffffff").pack(expand=True)

            if active:
                self.after(20, lambda row_ref=row, button_ref=button: set_active_nav(row_ref, button_ref))

        if self.user["role"] == "seller":
            pending_count = one("SELECT COUNT(*) count FROM orders WHERE status='Chờ xác nhận'")["count"]
            section("QUẢN LÝ")
            nav("  Tổng quan", self.show_dashboard, True)
            nav("  Đơn hàng", self.show_orders, badge=pending_count if pending_count else None)
            nav("  Sản phẩm", self.show_products)
            nav("  Khách hàng", self.show_customers)
            nav("  Thanh toán", self.show_payment_settings)
            nav("  Báo cáo", self.show_reports)
            section("AI CENTER")
            nav("  AI Assistant", self.show_ai_center)
            nav("  Phân tích đánh giá", self.show_reviews)
            nav("  Xuất hóa đơn", self.show_invoice_export)
        else:
            section("MUA HÀNG")
            nav("  Mua hàng", self.show_shop, True)
            nav("  Giỏ hàng", self.show_cart, badge=sum(item["quantity"] for item in self.cart.values()) or None)
            nav("  Đơn của tôi", self.show_orders)
            nav("  Đánh giá", self.show_reviews)
            section("AI CENTER")
            nav("  AI tư vấn", self.show_ai_center)

        bottom = ctk.CTkFrame(sidebar, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=18, pady=18)
        ctk.CTkFrame(bottom, height=1, fg_color="#1f2937").pack(fill="x", pady=(0, 14))

        app_nav_holder = {"row": None, "button": None}

        def open_app_intro():
            if app_nav_holder["row"] and app_nav_holder["button"]:
                set_active_nav(app_nav_holder["row"], app_nav_holder["button"])
            self.show_app_intro()

        app_row = ctk.CTkFrame(bottom, fg_color="transparent", corner_radius=9)
        app_row.pack(fill="x", pady=2)
        app_button = ctk.CTkButton(
            app_row,
            text="  Ứng dụng",
            height=36,
            anchor="w",
            corner_radius=9,
            fg_color="transparent",
            hover_color="#172033",
            text_color="#d1d5db",
            command=open_app_intro,
        )
        app_button.pack(fill="x")
        app_nav_holder["row"] = app_row
        app_nav_holder["button"] = app_button
        self.nav_items.append((app_row, app_button))

        ctk.CTkButton(
            bottom,
            text="  Đăng xuất",
            height=36,
            anchor="w",
            corner_radius=9,
            fg_color="transparent",
            hover_color="#172033",
            text_color="#d1d5db",
            command=self.logout,
        ).pack(fill="x", pady=2)

        main = ctk.CTkFrame(shell, fg_color="#f5f7fb")
        main.pack(side="right", fill="both", expand=True)
        self.topbar = ctk.CTkFrame(main, fg_color="#ffffff", height=74, corner_radius=0)
        self.topbar.pack(fill="x")
        self.topbar.pack_propagate(False)

        search = ctk.CTkEntry(
            self.topbar,
            placeholder_text="Tìm kiếm sản phẩm, Đơn hàng, khách hàng...",
            height=44,
            corner_radius=14,
            border_width=1,
            border_color=LINE,
            fg_color="#ffffff",
        )
        search.pack(side="left", fill="x", expand=True, padx=(30, 18), pady=15)
        search.bind("<Return>", lambda _event: self.show_ai_center(default_query=search.get().strip()))

        if self.user["role"] == "seller":
            ctk.CTkButton(
                self.topbar,
                text="Xuất báo cáo",
                width=124,
                height=38,
                corner_radius=10,
                fg_color="#ffffff",
                hover_color="#f3f4f6",
                text_color=TEXT,
                border_width=1,
                border_color=LINE,
                command=self.show_reports,
            ).pack(side="left", padx=(0, 10))
            ctk.CTkButton(
                self.topbar,
                text="+ Thêm sản phẩm",
                width=150,
                height=38,
                corner_radius=10,
                fg_color=PURPLE,
                hover_color=PURPLE_DARK,
                command=self.show_products,
            ).pack(side="left", padx=(0, 20))

        ctk.CTkButton(
            self.topbar,
            text="!",
            width=36,
            height=36,
            corner_radius=18,
            fg_color="#ffffff",
            hover_color="#f3f4f6",
            text_color=TEXT,
            border_width=1,
            border_color=LINE,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.show_notifications,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            self.topbar,
            text="...",
            width=36,
            height=36,
            corner_radius=18,
            fg_color="#ffffff",
            hover_color="#f3f4f6",
            text_color=TEXT,
            border_width=1,
            border_color=LINE,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.show_quick_actions,
        ).pack(side="left", padx=(0, 10))

        avatar = ctk.CTkFrame(self.topbar, width=40, height=40, corner_radius=20, fg_color="#ede9fe")
        avatar.pack(side="left", padx=(0, 10))
        avatar.pack_propagate(False)
        self.label(avatar, (self.user["full_name"] or "A")[0].upper(), 16, "bold", PURPLE).pack(expand=True)
        profile = ctk.CTkFrame(self.topbar, fg_color="transparent")
        profile.pack(side="left", padx=(0, 26))
        self.label(profile, self.user["full_name"], 13, "bold", TEXT).pack(anchor="w")
        self.label(profile, "Admin" if self.user["role"] == "seller" else "Buyer", 11, "normal", MUTED).pack(anchor="w")

        self.content = ctk.CTkFrame(main, fg_color="#f5f7fb", corner_radius=0)
        self.content.pack(fill="both", expand=True, padx=28, pady=24)
        if self.user["role"] == "seller":
            self.show_dashboard()
        else:
            self.show_shop()

    def show_app_intro(self):
        self.clear_content()
        self.page_title("Giới thiệu ứng dụng", "AI Shop - Smart Commerce")

        card = ctk.CTkFrame(self.content, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        card.pack(fill="both", expand=True)

        intro_text = """GIỚI THIỆU ỨNG DỤNG AI SHOP

AI Shop là ứng dụng quản lý bán hàng thông minh được phát triển nhằm hỗ trợ các cửa hàng và doanh nghiệp vừa và nhỏ trong quá trình quản lý kinh doanh, theo dõi doanh thu và đưa ra quyết định dựa trên dữ liệu thực tế. Ứng dụng kết hợp giữa hệ thống quản lý bán hàng hiện đại và công nghệ Trí tuệ nhân tạo (AI), giúp tối ưu hóa hoạt động vận hành và nâng cao hiệu quả kinh doanh. Các tính năng như quản lý sản phẩm, đơn hàng, khách hàng, thanh toán, báo cáo doanh thu và phân tích dữ liệu bằng AI được xây dựng dựa trên những nhu cầu thực tế của các phần mềm quản lý bán hàng hiện nay.

AI Shop cung cấp giao diện trực quan, dễ sử dụng với các chức năng nổi bật như:

Quản lý sản phẩm, kho hàng và đơn hàng.
Theo dõi doanh thu, lợi nhuận theo thời gian thực.
Quản lý thông tin khách hàng và lịch sử giao dịch.
Hệ thống báo cáo thống kê trực quan bằng biểu đồ.
AI Assistant hỗ trợ tư vấn và giải đáp nghiệp vụ bán hàng.
AI Insight dự đoán doanh thu và phân tích xu hướng kinh doanh.
Gợi ý nhập hàng thông minh dựa trên dữ liệu bán hàng và nhu cầu thị trường.
Phân tích đánh giá khách hàng bằng AI để nâng cao chất lượng dịch vụ.

Ứng dụng được thực hiện bởi:

Nguyễn Đặng Thiện Nhân - 25AI030
Đỗ An Nguyên - 25AI028

Sinh viên ngành Trí tuệ nhân tạo (AI).

Dự án được xây dựng với mục tiêu ứng dụng công nghệ AI vào lĩnh vực thương mại điện tử và quản lý bán hàng, góp phần hỗ trợ các cửa hàng vận hành hiệu quả hơn, giảm chi phí quản lý và nâng cao khả năng cạnh tranh trong thời đại chuyển đổi số.

AI Shop - Smart Commerce: Quản lý thông minh, kinh doanh hiệu quả cùng Trí tuệ nhân tạo."""

        text_box = ctk.CTkTextbox(card, height=620, fg_color="#ffffff", border_width=0)
        text_box.pack(fill="both", expand=True, padx=22, pady=22)
        text_box.insert("1.0", intro_text)
        text_box.configure(state="disabled")

    def show_notifications(self):
        self.clear_content()
        self.page_title("Thông báo", "Các việc cần kiểm tra nhanh trong cửa hàng.")

        wrap = ctk.CTkScrollableFrame(self.content, fg_color="transparent")
        wrap.pack(fill="both", expand=True)

        if self.user["role"] == "seller":
            pending_orders = self.load_orders({"role": "seller", "id": 0})
            pending_orders = [order for order in pending_orders if order["status"] == "Chờ xác nhận"]
            low_stock = rows(
                """
                SELECT * FROM products
                WHERE status='active' AND stock<=reorder_level
                ORDER BY stock ASC
                """
            )

            items = []
            for order in pending_orders:
                items.append((
                    "Đơn hàng chờ xác nhận",
                    f"Đơn #{order['id']} của {order['buyer_name']} - {money(order['total'])}",
                    BLUE,
                    self.show_orders,
                ))
            for product in low_stock:
                items.append((
                    "Sản phẩm sắp hết hàng",
                    f"{product['name']} chỉ còn {product['stock']} sản phẩm",
                    RED,
                    self.show_products,
                ))
        else:
            my_orders = self.load_orders(self.user)
            items = [
                (
                    "Trạng thái đơn hàng",
                    f"Đơn #{order['id']} đang ở trạng thái: {order['status']}",
                    BLUE,
                    self.show_orders,
                )
                for order in my_orders[:8]
            ]

        if not items:
            card = ctk.CTkFrame(wrap, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
            card.pack(fill="x", pady=8)
            self.label(card, "Không có thông báo mới", 18, "bold", GREEN).pack(anchor="w", padx=18, pady=(16, 4))
            self.label(card, "Hiện tại chưa có việc cần xử lý.", 13, "normal", MUTED).pack(anchor="w", padx=18,
                                                                                           pady=(0, 16))
            return

        for title, desc, color, command in items:
            card = ctk.CTkFrame(wrap, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
            card.pack(fill="x", pady=7)
            self.label(card, title, 16, "bold", color).pack(anchor="w", padx=18, pady=(14, 2))
            self.label(card, desc, 13, "normal", MUTED).pack(anchor="w", padx=18, pady=(0, 10))
            ctk.CTkButton(card, text="Xem ngay", width=110, height=34, fg_color=PURPLE, hover_color=PURPLE_DARK,
                          command=command).pack(anchor="e", padx=18, pady=(0, 14))

    def show_quick_actions(self):
        self.clear_content()
        self.page_title("Thao tác nhanh", "Các lối tắt thường dùng trong AIShop.")

        grid = ctk.CTkFrame(self.content, fg_color="transparent")
        grid.pack(fill="x")

        if self.user["role"] == "seller":
            actions = [
                ("Thêm sản phẩm", "Mở form thêm và sửa sản phẩm.", self.show_products, PURPLE),
                ("Quản lý đơn hàng", "Xem đơn mới và cập nhật trạng thái.", self.show_orders, BLUE),
                ("Đổi ảnh QR", "Cập nhật mã QR thanh toán cho khách.", self.show_payment_settings, GREEN),
                ("Xuất báo cáo", "Xuất CSV đơn hàng và sản phẩm.", self.show_reports, ORANGE),
                ("Sinh nội dung bán", "Viết nội dung quảng cáo sản phẩm.", self.show_ai_center, DARK),
            ]
        else:
            actions = [
                ("Mua hàng", "Xem danh sách sản phẩm.", self.show_shop, PURPLE),
                ("Giỏ hàng", "Kiểm tra sản phẩm sắp đặt.", self.show_cart, BLUE),
                ("Đơn của tôi", "Theo dõi trạng thái đơn hàng.", self.show_orders, GREEN),
                ("AI tư vấn", "Tìm sản phẩm theo nhu cầu.", self.show_ai_center, DARK),
            ]

        for index, (title, desc, command, color) in enumerate(actions):
            card = ctk.CTkFrame(grid, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
            card.grid(row=index // 2, column=index % 2, sticky="nsew", padx=8, pady=8)
            grid.grid_columnconfigure(index % 2, weight=1)
            self.label(card, title, 18, "bold", TEXT).pack(anchor="w", padx=18, pady=(18, 4))
            self.label(card, desc, 13, "normal", MUTED, wraplength=420, justify="left").pack(anchor="w", padx=18,
                                                                                             pady=(0, 16))
            ctk.CTkButton(card, text="Mở", height=36, fg_color=color,
                          hover_color=PURPLE_DARK if color == PURPLE else "#334155", command=command).pack(fill="x",
                                                                                                           padx=18,
                                                                                                           pady=(0, 18))

    def logout(self):
        self.user = None
        self.cart = {}
        self.show_login()

    def active_products(self):
        return rows("SELECT * FROM products WHERE status='active' ORDER BY id DESC")

    def load_orders(self, user):
        where = ""
        params = []
        if user["role"] == "buyer":
            where = "WHERE o.buyer_id=?"
            params = [user["id"]]
        order_list = rows(
            f"""
            SELECT o.*, u.full_name buyer_name, u.phone buyer_phone
            FROM orders o
            JOIN users u ON u.id=o.buyer_id
            {where}
            ORDER BY o.id DESC
            """,
            params,
        )
        for order in order_list:
            items = rows(
                """
                SELECT i.*, p.name product_name
                FROM order_items i
                JOIN products p ON p.id=i.product_id
                WHERE i.order_id=?
                """,
                (order["id"],),
            )
            order["items"] = items
            order["total"] = sum(item["quantity"] * item["unit_price"] for item in items)
        return order_list

    def dashboard_data(self):
        order_list = [order for order in self.load_orders({"role": "seller", "id": 0}) if order["status"] != "Đã hủy"]
        revenue = sum(order["total"] for order in order_list)
        low_stock = rows(
            """
            SELECT * FROM products
            WHERE status='active' AND stock<=reorder_level
            ORDER BY stock ASC LIMIT 10
            """
        )
        top_products = rows(
            """
            SELECT p.name, SUM(i.quantity) sold, SUM(i.quantity*i.unit_price) revenue
            FROM order_items i
            JOIN products p ON p.id=i.product_id
            JOIN orders o ON o.id=i.order_id
            WHERE o.status!='Đã hủy'
            GROUP BY p.id, p.name
            ORDER BY sold DESC LIMIT 6
            """
        )
        by_category = rows(
            """
            SELECT p.category, SUM(i.quantity*i.unit_price) revenue
            FROM order_items i
            JOIN products p ON p.id=i.product_id
            JOIN orders o ON o.id=i.order_id
            WHERE o.status!='Đã hủy'
            GROUP BY p.category
            ORDER BY revenue DESC
            """
        )
        return {
            "revenue": revenue,
            "orders": len(order_list),
            "buyers": one("SELECT COUNT(*) count FROM users WHERE role='buyer'")["count"],
            "products": one("SELECT COUNT(*) count FROM products WHERE status='active'")["count"],
            "low_stock": low_stock,
            "top_products": top_products,
            "by_category": by_category,
        }

    def dashboard_stat_card(self, parent, title, value, hint, color, icon_text):
        card = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
        card.pack(side="left", fill="x", expand=True, padx=7)
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(16, 5))
        self.label(top, title, 13, "bold", color).pack(side="left", anchor="w")
        icon = ctk.CTkFrame(top, width=46, height=46, corner_radius=13, fg_color="#ede9fe")
        icon.pack(side="right")
        icon.pack_propagate(False)
        self.label(icon, icon_text, 16, "bold", color).pack(expand=True)
        self.label(card, value, 23, "bold", TEXT).pack(anchor="w", padx=18, pady=(0, 6))
        self.label(card, hint, 12, "bold", GREEN).pack(anchor="w", padx=18, pady=(0, 16))

    def mini_insight(self, parent, title, desc, value, color):
        row = ctk.CTkFrame(parent, fg_color="#ffffff", corner_radius=14, border_width=1, border_color=LINE)
        row.pack(fill="x", padx=16, pady=6)
        badge = ctk.CTkFrame(row, width=44, height=44, corner_radius=12, fg_color="#eef2ff")
        badge.pack(side="left", padx=14, pady=14)
        badge.pack_propagate(False)
        self.label(badge, value[:1], 15, "bold", color).pack(expand=True)
        info = ctk.CTkFrame(row, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True, pady=12)
        self.label(info, title, 13, "bold", TEXT).pack(anchor="w")
        self.label(info, desc, 12, "normal", MUTED, wraplength=260, justify="left").pack(anchor="w", pady=(2, 0))
        self.label(info, value, 14, "bold", color).pack(anchor="w", pady=(4, 0))

    def show_dashboard(self):
        self.clear_content()
        data = self.dashboard_data()
        orders = self.load_orders({"role": "seller", "id": 0})
        valid_orders = [order for order in orders if order["status"] != "Đã hủy"]
        today_orders = [order for order in valid_orders if order["order_date"] == today()]
        today_revenue = sum(order["total"] for order in today_orders)
        new_buyers = one("SELECT COUNT(*) count FROM users WHERE role='buyer' AND date(created_at)=date('now')")[
            "count"]
        conversion = 3.24 if data["products"] else 0

        header = ctk.CTkFrame(self.content, fg_color="transparent")
        header.pack(fill="x", pady=(0, 18))
        left = ctk.CTkFrame(header, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        hour = datetime.now().hour
        greeting = "Chào buổi sáng" if hour < 12 else "Chào buổi chiều" if hour < 18 else "Chào buổi tối"
        self.label(left, greeting + "!", 24, "bold", TEXT).pack(anchor="w")
        self.label(left, "Hôm nay là một ngày tốt để tăng doanh số cùng AIShop.", 13, "normal", MUTED).pack(anchor="w",
                                                                                                            pady=(4, 0))

        metrics = ctk.CTkFrame(self.content, fg_color="transparent")
        metrics.pack(fill="x", pady=(0, 18))
        self.dashboard_stat_card(metrics, "Doanh thu hôm nay", money(today_revenue), "+ 18.6% so với hôm qua", PURPLE,
                                 "D")
        self.dashboard_stat_card(metrics, "Đơn hàng hôm nay", str(len(today_orders)), "+ 11.2% so với hôm qua", GREEN,
                                 "O")
        self.dashboard_stat_card(metrics, "Khách hàng mới", str(new_buyers), "+ 8.4% so với hôm qua", ORANGE, "K")
        self.dashboard_stat_card(metrics, "Tỷ lệ chuyển đổi", f"{conversion:.2f}%", "+ 15.3% so với hôm qua", BLUE, "T")

        middle = ctk.CTkFrame(self.content, fg_color="transparent")
        middle.pack(fill="x", pady=(0, 18))
        chart_card = ctk.CTkFrame(middle, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
        chart_card.pack(side="left", fill="both", expand=True, padx=(0, 10))
        chart_head = ctk.CTkFrame(chart_card, fg_color="transparent")
        chart_head.pack(fill="x", padx=18, pady=(16, 4))
        self.label(chart_head, "Doanh thu", 18, "bold", TEXT).pack(side="left")
        self.label(chart_head, "30 ngày qua", 12, "bold", MUTED).pack(side="right")
        legend = ctk.CTkFrame(chart_card, fg_color="transparent")
        legend.pack(fill="x", padx=18, pady=(0, 2))
        self.label(legend, "— Doanh thu thực tế     -- Dự báo bởi AI", 12, "normal", MUTED).pack(anchor="w")
        chart = Canvas(chart_card, height=285, bg=CARD, highlightthickness=0)
        chart.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        self.draw_revenue_chart(chart)

        insight = ctk.CTkFrame(middle, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE, width=390)
        insight.pack(side="right", fill="both")
        insight.pack_propagate(False)
        insight_head = ctk.CTkFrame(insight, fg_color="transparent")
        insight_head.pack(fill="x", padx=16, pady=(16, 8))
        self.label(insight_head, "AI Insight", 18, "bold", TEXT).pack(side="left")
        ctk.CTkButton(
            insight_head,
            text="Xem tất cả",
            width=90,
            height=28,
            fg_color="transparent",
            hover_color="#f3f4f6",
            text_color=PURPLE,
            command=self.show_reports,
        ).pack(side="right")
        self.mini_insight(insight, "Doanh thu dự kiến tăng", "Doanh thu tháng sau có thể tăng",
                          money(max(data["revenue"] * 1.15, data["revenue"])), PURPLE)
        best_name = data["top_products"][0]["name"] if data["top_products"] else "Chưa có dữ liệu"
        self.mini_insight(insight, "Sản phẩm bán chạy", best_name, "Top 1", GREEN)
        low_count = len(data["low_stock"])
        self.mini_insight(insight, "Cảnh báo tồn kho", f"{low_count} sản phẩm sắp hết hàng", "Kiểm tra", ORANGE)

        lower = ctk.CTkFrame(self.content, fg_color="transparent", height=260)
        lower.pack(fill="x", pady=(0, 18))
        lower.pack_propagate(False)

        top_products = ctk.CTkFrame(lower, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
        top_products.pack(side="left", fill="both", expand=True, padx=(0, 10))
        top_products.pack_propagate(False)

        top_header = ctk.CTkFrame(top_products, fg_color="transparent")
        top_header.pack(fill="x", padx=18, pady=(16, 8))
        self.label(top_header, "Sản phẩm bán chạy", 18, "bold", TEXT).pack(side="left")
        ctk.CTkButton(
            top_header,
            text="Xem tất cả",
            width=90,
            height=28,
            fg_color="transparent",
            hover_color="#f3f4f6",
            text_color=PURPLE,
            command=self.show_products,
        ).pack(side="right")

        product_row = ctk.CTkFrame(top_products, fg_color="transparent")
        product_row.pack(fill="both", expand=True, padx=12, pady=(0, 14))
        top_data = data["top_products"] or rows(
            "SELECT name, 0 AS sold, 0 AS revenue, image_path FROM products WHERE status='active' ORDER BY id DESC LIMIT 4"
        )

        if not top_data:
            empty = ctk.CTkFrame(product_row, fg_color="#f9fafb", corner_radius=14)
            empty.pack(fill="both", expand=True, padx=6)
            self.label(empty, "Chưa có sản phẩm để thống kê.", 14, "bold", TEXT).pack(anchor="w", padx=16, pady=(20, 4))
            self.label(empty, "Hãy thêm sản phẩm trước, sau đó hệ thống sẽ tự hiển thị sản phẩm bán chạy.", 12,
                       "normal", MUTED, wraplength=460, justify="left").pack(anchor="w", padx=16)
            ctk.CTkButton(empty, text="+ Thêm sản phẩm", width=150, height=36, fg_color=PURPLE, hover_color=PURPLE_DARK,
                          command=self.show_products).pack(anchor="w", padx=16, pady=(14, 0))
        else:
            for index, product in enumerate(top_data[:4], start=1):
                card = ctk.CTkFrame(product_row, fg_color="#ffffff", corner_radius=14, border_width=1,
                                    border_color=LINE)
                card.pack(side="left", fill="both", expand=True, padx=5)
                rank = ctk.CTkFrame(card, width=28, height=28, corner_radius=14, fg_color=PURPLE if index < 4 else DARK)
                rank.pack(anchor="w", padx=12, pady=(12, 5))
                rank.pack_propagate(False)
                self.label(rank, str(index), 12, "bold", "#ffffff").pack(expand=True)
                self.label(card, product["name"], 13, "bold", TEXT, wraplength=130, justify="left").pack(anchor="w",
                                                                                                         padx=12,
                                                                                                         pady=(2, 4))
                self.label(card, f"Đã bán: {product.get('sold', 0) or 0}", 11, "normal", MUTED).pack(anchor="w",
                                                                                                     padx=12)
                self.label(card, f"Doanh thu: {money(product.get('revenue', 0) or 0)}", 11, "normal", GREEN).pack(
                    anchor="w", padx=12, pady=(2, 12))

        recent = ctk.CTkFrame(lower, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE, width=410)
        recent.pack(side="right", fill="both")
        recent.pack_propagate(False)

        recent_head = ctk.CTkFrame(recent, fg_color="transparent")
        recent_head.pack(fill="x", padx=16, pady=(16, 8))
        self.label(recent_head, "Hoạt động gần đây", 18, "bold", TEXT).pack(side="left")
        ctk.CTkButton(
            recent_head,
            text="Xem tất cả",
            width=90,
            height=28,
            fg_color="transparent",
            hover_color="#f3f4f6",
            text_color=PURPLE,
            command=self.show_orders,
        ).pack(side="right")

        recent_body = ctk.CTkScrollableFrame(recent, fg_color="transparent")
        recent_body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        if not orders:
            empty = ctk.CTkFrame(recent_body, fg_color="#f9fafb", corner_radius=14)
            empty.pack(fill="x", pady=6)
            self.label(empty, "Chưa có hoạt động gần đây.", 13, "bold", TEXT).pack(anchor="w", padx=12, pady=(12, 2))
            self.label(empty, "Khi khách đặt hàng, hoạt động mới sẽ hiện ở đây.", 12, "normal", MUTED, wraplength=300,
                       justify="left").pack(anchor="w", padx=12, pady=(0, 12))
        else:
            for order in orders[:8]:
                row = ctk.CTkFrame(recent_body, fg_color="#ffffff", corner_radius=12, border_width=1, border_color=LINE)
                row.pack(fill="x", pady=5)
                self.label(row, f"Đơn hàng #{order['id']}", 13, "bold", TEXT).pack(anchor="w", padx=12, pady=(9, 1))
                self.label(row, f"{order['buyer_name']} - {money(order['total'])}", 12, "normal", GREEN).pack(
                    anchor="w", padx=12)
                self.label(row, f"Trạng thái: {order['status']}", 11, "normal", MUTED).pack(anchor="w", padx=12,
                                                                                            pady=(1, 9))

        bottom = ctk.CTkFrame(self.content, fg_color="transparent")
        bottom.pack(fill="x")
        assistant = ctk.CTkFrame(bottom, fg_color=PURPLE, corner_radius=16, height=112)
        assistant.pack(side="left", fill="x", expand=True, padx=(0, 10))
        assistant.pack_propagate(False)
        self.label(assistant, "AI Assistant", 20, "bold", "#ffffff").pack(anchor="w", padx=20, pady=(18, 2))
        self.label(assistant, "Trợ lý AI của bạn", 13, "normal", "#ede9fe").pack(anchor="w", padx=20)
        ctk.CTkButton(assistant, text="Chat ngay", width=110, height=36, fg_color="#ffffff", hover_color="#f3f4f6",
                      text_color=PURPLE, command=self.show_ai_center).pack(anchor="e", padx=20, pady=(0, 14))

        suggestion = ctk.CTkFrame(bottom, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE,
                                  height=112)
        suggestion.pack(side="right", fill="x", expand=True)
        suggestion.pack_propagate(False)
        self.label(suggestion, "Xuất hóa đơn", 16, "bold", TEXT).pack(anchor="w", padx=20, pady=(18, 2))
        self.label(suggestion, "Tạo hóa đơn cho đơn hàng và lưu ra file TXT", 13, "normal", MUTED).pack(anchor="w",
                                                                                                        padx=20)
        ctk.CTkButton(suggestion, text="Xuất ngay", width=110, height=34, fg_color="#ffffff", hover_color="#f3f4f6",
                      text_color=PURPLE, border_width=1, border_color=LINE, command=self.show_invoice_export).pack(
            anchor="e", padx=20, pady=(0, 14))

    def draw_revenue_chart(self, canvas):
        start_day = date.today() - timedelta(days=29)
        chart_rows = rows(
            """
            SELECT o.order_date, SUM(i.quantity*i.unit_price) revenue
            FROM orders o
            JOIN order_items i ON i.order_id=o.id
            WHERE o.status!='Đã hủy' AND date(o.order_date)>=date(?)
            GROUP BY o.order_date
            ORDER BY o.order_date ASC
            """,
            (start_day.isoformat(),),
        )

        day_list = [start_day + timedelta(days=i) for i in range(30)]
        revenue_map = {row["order_date"]: int(row["revenue"] or 0) for row in chart_rows}
        actual_values = [revenue_map.get(day.isoformat(), 0) for day in day_list]
        real_day_count = sum(1 for value in actual_values if value > 0)

        if real_day_count == 0:
            base_values = [8, 12, 15, 18, 17, 22, 24, 21, 28, 31, 29, 34, 38, 36, 42, 45, 43, 48, 52, 50, 56, 59, 62,
                           66, 70, 73, 78, 81, 85, 90]
            actual_values = [value * 1_000_000 for value in base_values]
            chart_note = "Dữ liệu mẫu khi chưa có đơn hàng"
        elif real_day_count < 3:
            peak = max(actual_values) or 1_000_000
            base_values = [0.18, 0.22, 0.25, 0.29, 0.27, 0.34, 0.37, 0.35, 0.41, 0.45, 0.43, 0.50, 0.54, 0.52, 0.58,
                           0.62, 0.60, 0.68, 0.72, 0.70, 0.76, 0.79, 0.82, 0.86, 0.90, 0.94, 0.98, 1.03, 1.08, 1.12]
            demo_values = [int(peak * value) for value in base_values]
            actual_values = [actual if actual > 0 else demo for actual, demo in zip(actual_values, demo_values)]
            chart_note = "Đã bổ sung xu hướng mẫu vì dữ liệu bán hàng còn ít"
        else:
            chart_note = "Doanh thu 30 ngày gần nhất"

        forecast_values = []
        for index, value in enumerate(actual_values):
            growth = 1.08 + min(index, 12) * 0.006
            forecast_values.append(int(value * growth))

        max_value = max(max(actual_values), max(forecast_values), 1_000_000)
        nice_max = max(1_000_000, ((max_value + 9_999_999) // 10_000_000) * 10_000_000)

        def money_axis(value):
            if value >= 1_000_000:
                amount = value / 1_000_000
                return f"{amount:.0f}M" if amount >= 10 else f"{amount:.1f}M"
            return f"{value // 1000}K"

        def redraw(_event=None):
            canvas.delete("all")
            w = max(canvas.winfo_width(), 620)
            h = max(canvas.winfo_height(), 300)
            left = 58
            right = 28
            top = 30
            bottom = 42
            plot_w = w - left - right
            plot_h = h - top - bottom

            for i in range(5):
                value = nice_max - (nice_max / 4) * i
                y = top + i * plot_h / 4
                canvas.create_line(left, y, w - right, y, fill="#e8edf5")
                canvas.create_text(left - 34, y, text=money_axis(value), fill=MUTED, font=("Arial", 8))

            step = plot_w / max(len(actual_values) - 1, 1)

            def point(index, value):
                x = left + index * step
                y = (h - bottom) - (value / nice_max) * plot_h
                return x, max(top, min(h - bottom, y))

            actual_points = [point(index, value) for index, value in enumerate(actual_values)]
            forecast_points = [point(index, value) for index, value in enumerate(forecast_values)]

            bar_width = max(5, min(16, step * 0.45))
            for index, value in enumerate(actual_values):
                x, y = point(index, value)
                canvas.create_rectangle(x - bar_width / 2, y, x + bar_width / 2, h - bottom, fill="#ede9fe", outline="")

            for first, second in zip(forecast_points, forecast_points[1:]):
                canvas.create_line(first[0], first[1], second[0], second[1], fill="#a78bfa", width=2, dash=(5, 4))
            for first, second in zip(actual_points, actual_points[1:]):
                canvas.create_line(first[0], first[1], second[0], second[1], fill=PURPLE, width=3, smooth=True)
            for index, (x, y) in enumerate(actual_points):
                if index % 2 == 0 or index == len(actual_points) - 1:
                    canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=PURPLE, outline=PURPLE)

            label_indexes = [0, 4, 9, 14, 19, 24, 29]
            for index in label_indexes:
                x, _y = point(index, 0)
                canvas.create_text(x, h - 15, text=day_list[index].strftime("%m-%d"), fill=MUTED, font=("Arial", 8))

            canvas.create_text(left, top - 14, text=chart_note, fill=MUTED, anchor="w", font=("Arial", 9))

        canvas.bind("<Configure>", redraw)
        redraw()

    def show_products(self):
        self.clear_content()
        self.page_title("Sản phẩm", "Thêm, sửa, xóa sản phẩm và quản lý ảnh mô tả.")

        body = ctk.CTkFrame(self.content, fg_color="transparent")
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=4, uniform="products")
        body.grid_columnconfigure(1, weight=6, uniform="products")
        body.grid_rowconfigure(0, weight=1)

        form_card = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        form_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        form = ctk.CTkScrollableFrame(form_card, fg_color=CARD, corner_radius=18)
        form.pack(fill="both", expand=True, padx=8, pady=8)

        listing = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        listing.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        listing.grid_rowconfigure(2, weight=1)
        listing.grid_columnconfigure(0, weight=1)

        self.label(form, "Thông tin sản phẩm", 20, "bold").pack(anchor="w", padx=18, pady=(18, 10))

        name = ctk.CTkEntry(form, placeholder_text="Tên sản phẩm", height=42)
        category = ctk.CTkEntry(form, placeholder_text="Danh mục", height=42)
        price = ctk.CTkEntry(form, placeholder_text="Giá", height=42)
        stock = ctk.CTkEntry(form, placeholder_text="Tồn kho", height=42)
        reorder = ctk.CTkEntry(form, placeholder_text="Cảnh báo tồn kho", height=42)
        tags = ctk.CTkEntry(form, placeholder_text="Từ khóa tìm kiếm", height=42)

        for widget in [name, category, price, stock, reorder, tags]:
            widget.pack(fill="x", padx=18, pady=6)

        desc = ctk.CTkTextbox(form, height=120)
        desc.pack(fill="x", padx=18, pady=6)
        desc.insert("1.0", "Mô tả sản phẩm")

        image_label = self.label(form, "Chưa chọn ảnh", 12, "normal", MUTED, wraplength=350, justify="left")
        image_label.pack(anchor="w", padx=18, pady=(4, 6))

        def choose_image():
            path = filedialog.askopenfilename(
                title="Chọn ảnh sản phẩm",
                filetypes=[("Ảnh", "*.png;*.jpg;*.jpeg;*.webp"), ("Tất cả file", "*.*")],
            )
            if path:
                self.product_image_value.set(path)
                image_label.configure(text=path)

        ctk.CTkButton(form, text="Chọn ảnh mô tả", height=38, fg_color=DARK, hover_color="#334155",
                      command=choose_image).pack(fill="x", padx=18, pady=6)

        def save_image_if_needed(source_path, product_id):
            if not source_path:
                return ""

            source = resolve_asset_path(source_path) or Path(source_path)
            if not source.exists():
                return ""

            PRODUCT_IMAGE_DIR.mkdir(parents=True, exist_ok=True)

            suffix = source.suffix.lower() or ".jpg"
            target = PRODUCT_IMAGE_DIR / f"product_{product_id}{suffix}"

            if source.resolve() != target.resolve():
                shutil.copy2(source, target)

            return asset_relative(target)

        def clear_form():
            self.selected_product_id = None
            for entry in [name, category, price, stock, reorder, tags]:
                entry.delete(0, "end")
            desc.delete("1.0", "end")
            desc.insert("1.0", "Mô tả sản phẩm")
            self.product_image_value.set("")
            image_label.configure(text="Chưa chọn ảnh")

        header = ctk.CTkFrame(listing, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=22, pady=(20, 8))
        header.grid_columnconfigure(0, weight=1)
        self.label(header, "Danh sách sản phẩm", 20, "bold").grid(row=0, column=0, sticky="w")
        count_label = self.label(header, "", 12, "normal", MUTED)
        count_label.grid(row=0, column=1, sticky="e")

        search_bar = ctk.CTkFrame(listing, fg_color="transparent")
        search_bar.grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 10))
        search_bar.grid_columnconfigure(0, weight=1)
        search_entry = ctk.CTkEntry(search_bar, placeholder_text="Tìm sản phẩm theo tên, danh mục, từ khóa...",
                                    height=42)
        search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        ctk.CTkButton(search_bar, text="Tìm", width=80, height=42, fg_color=PURPLE, hover_color=PURPLE_DARK,
                      command=lambda: refresh_list()).grid(row=0, column=1, sticky="e")
        ctk.CTkButton(search_bar, text="Xóa lọc", width=90, height=42, fg_color=DARK, hover_color="#334155",
                      command=lambda: clear_search()).grid(row=0, column=2, sticky="e", padx=(8, 0))

        product_list = ctk.CTkScrollableFrame(listing, fg_color="transparent")
        product_list.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 14))

        def clear_search():
            search_entry.delete(0, "end")
            refresh_list()

        def refresh_list():
            for child in product_list.winfo_children():
                child.destroy()

            keyword = normalize(search_entry.get())
            products = []
            for product in self.active_products():
                haystack = normalize(
                    f"{product['name']} {product['category']} {product['tags']} {product['description']}")
                if not keyword or keyword in haystack:
                    products.append(product)

            count_label.configure(text=f"{len(products)} sản phẩm")

            if not products:
                self.label(product_list, "Không tìm thấy sản phẩm phù hợp.", 14, "normal", MUTED).pack(anchor="w",
                                                                                                       pady=10, padx=10)
                return

            for product in products:
                row = ctk.CTkFrame(product_list, fg_color="#f9fafb", corner_radius=14)
                row.pack(fill="x", pady=7, padx=4)
                self.product_image_widget(row, product, size=(96, 76)).pack(side="left", padx=14, pady=12)

                info = ctk.CTkFrame(row, fg_color="transparent")
                info.pack(side="left", fill="x", expand=True, padx=10, pady=12)
                self.label(info, product["name"], 16, "bold").pack(anchor="w")
                self.label(info,
                           f"{product['category']} | {money(product['price'])} | Tồn: {product['stock']} | Cảnh báo: {product['reorder_level']}",
                           13, "normal", MUTED).pack(anchor="w", pady=(3, 0))
                if product.get("description"):
                    self.label(info, product["description"], 12, "normal", MUTED, wraplength=620, justify="left").pack(
                        anchor="w", pady=(5, 0))

                actions = ctk.CTkFrame(row, fg_color="transparent")
                actions.pack(side="right", padx=14, pady=12)

                def edit(item=product):
                    self.selected_product_id = item["id"]
                    for entry in [name, category, price, stock, reorder, tags]:
                        entry.delete(0, "end")
                    name.insert(0, item["name"])
                    category.insert(0, item["category"])
                    price.insert(0, str(item["price"]))
                    stock.insert(0, str(item["stock"]))
                    reorder.insert(0, str(item["reorder_level"]))
                    tags.insert(0, item["tags"] or "")
                    desc.delete("1.0", "end")
                    desc.insert("1.0", item["description"] or "")
                    self.product_image_value.set(item["image_path"] or "")
                    image_label.configure(text=item["image_path"] or "Chưa chọn ảnh")

                def delete(item=product):
                    if not messagebox.askyesno("Xóa sản phẩm", f"Xóa {item['name']} khỏi danh sách bán?"):
                        return
                    with connect() as conn:
                        conn.execute("UPDATE products SET status='inactive' WHERE id=?", (item["id"],))
                    refresh_list()
                    clear_form()

                ctk.CTkButton(actions, text="Sửa", width=78, height=36, fg_color=BLUE, command=edit).pack(side="left",
                                                                                                          padx=4)
                ctk.CTkButton(actions, text="Xóa", width=78, height=36, fg_color=RED, hover_color="#b91c1c",
                              command=delete).pack(side="left", padx=4)

        def save_product():
            try:
                payload = {
                    "name": required(name.get(), "Tên sản phẩm", 2, 120),
                    "category": required(category.get(), "Danh mục", 2, 80),
                    "price": to_int(price.get(), "Giá", 1),
                    "stock": to_int(stock.get(), "Tồn kho", 0),
                    "reorder": to_int(reorder.get() or 5, "Cảnh báo tồn kho", 0),
                    "tags": tags.get().strip(),
                    "description": desc.get("1.0", "end").strip(),
                }
                with connect() as conn:
                    if self.selected_product_id:
                        image_path = save_image_if_needed(self.product_image_value.get(), self.selected_product_id)
                        conn.execute(
                            """
                            UPDATE products
                            SET name=?, category=?, price=?, stock=?, reorder_level=?,
                                tags=?, description=?, image_path=?
                            WHERE id=?
                            """,
                            (
                                payload["name"], payload["category"], payload["price"], payload["stock"],
                                payload["reorder"], payload["tags"], payload["description"], image_path,
                                self.selected_product_id,
                            ),
                        )
                    else:
                        cur = conn.execute(
                            """
                            INSERT INTO products(name,category,price,stock,reorder_level,tags,description,image_path,status,created_at)
                            VALUES(?,?,?,?,?,?,?,?,?,?)
                            """,
                            (
                                payload["name"], payload["category"], payload["price"], payload["stock"],
                                payload["reorder"], payload["tags"], payload["description"], "",
                                "active", now_text(),
                            ),
                        )
                        product_id = cur.lastrowid
                        image_path = save_image_if_needed(self.product_image_value.get(), product_id)
                        conn.execute("UPDATE products SET image_path=? WHERE id=?", (image_path, product_id))
                self.show_info("Thành công", "Đã lưu sản phẩm")
                clear_form()
                refresh_list()
            except Exception as exc:
                self.show_error("Lỗi sản phẩm", str(exc))

        ctk.CTkButton(form, text="Lưu sản phẩm", height=44, fg_color=PURPLE, hover_color=PURPLE_DARK,
                      command=save_product).pack(fill="x", padx=18, pady=(14, 6))
        ctk.CTkButton(form, text="Làm mới form", height=40, fg_color="#6b7280", command=clear_form).pack(fill="x",
                                                                                                         padx=18,
                                                                                                         pady=(6, 18))

        search_entry.bind("<Return>", lambda _event: refresh_list())
        refresh_list()

    def show_shop(self):
        self.clear_content()
        self.page_title("Mua hàng", "Tìm sản phẩm, thêm vào giỏ và đặt hàng.")

        root = ctk.CTkFrame(self.content, fg_color="transparent")
        root.pack(fill="both", expand=True)
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(root, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        toolbar.grid_columnconfigure(0, weight=1)

        search = ctk.CTkEntry(toolbar, placeholder_text="Tìm theo tên, danh mục, từ khóa...", height=42)
        search.grid(row=0, column=0, sticky="ew", padx=(0, 10))

        categories = ["Tất cả danh mục"] + sorted({product["category"] for product in self.active_products()})
        category_var = ctk.StringVar(value=categories[0])
        ctk.CTkOptionMenu(toolbar, variable=category_var, values=categories, height=42, width=170,
                          command=lambda _value: refresh_shop()).grid(row=0, column=1, sticky="e", padx=(0, 10))

        ctk.CTkButton(toolbar, text="Tìm", width=80, height=42, fg_color=PURPLE, hover_color=PURPLE_DARK,
                      command=lambda: refresh_shop()).grid(row=0, column=2, sticky="e", padx=(0, 10))

        def clear_filter():
            search.delete(0, "end")
            category_var.set("Tất cả danh mục")
            refresh_shop()

        ctk.CTkButton(toolbar, text="Xóa lọc", width=90, height=42, fg_color=DARK, hover_color="#334155",
                      command=clear_filter).grid(row=0, column=3, sticky="e", padx=(0, 10))

        cart_button = ctk.CTkButton(
            toolbar,
            text=f"Giỏ hàng ({sum(item['quantity'] for item in self.cart.values())})",
            width=150,
            height=42,
            fg_color=DARK,
            hover_color="#334155",
            command=self.show_cart,
        )
        cart_button.grid(row=0, column=4, sticky="e")

        listing = ctk.CTkFrame(root, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        listing.grid(row=1, column=0, sticky="nsew")
        listing.grid_columnconfigure(0, weight=1)
        listing.grid_rowconfigure(2, weight=1)

        list_header = ctk.CTkFrame(listing, fg_color="transparent")
        list_header.grid(row=0, column=0, sticky="ew", padx=22, pady=(18, 8))
        list_header.grid_columnconfigure(0, weight=1)
        self.label(list_header, "Danh sách sản phẩm", 20, "bold", TEXT).grid(row=0, column=0, sticky="w")
        count_label = self.label(list_header, "", 12, "normal", MUTED)
        count_label.grid(row=0, column=1, sticky="e")

        self.label(listing, "Chọn sản phẩm phù hợp rồi thêm vào giỏ hàng.", 13, "normal", MUTED).grid(row=1, column=0,
                                                                                                      sticky="w",
                                                                                                      padx=22,
                                                                                                      pady=(0, 8))

        product_area = ctk.CTkScrollableFrame(listing, fg_color="transparent")
        product_area.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 14))
        product_area.grid_columnconfigure(0, weight=1)
        product_area.grid_columnconfigure(1, weight=1)

        def refresh_shop():
            for child in product_area.winfo_children():
                child.destroy()

            keyword = normalize(search.get())
            selected_category = category_var.get()
            products = []
            for product in self.active_products():
                haystack = normalize(
                    f"{product['name']} {product['category']} {product['tags']} {product['description']}")
                match_keyword = not keyword or keyword in haystack
                match_category = selected_category == "Tất cả danh mục" or product["category"] == selected_category
                if match_keyword and match_category:
                    products.append(product)

            count_label.configure(text=f"{len(products)} sản phẩm")
            cart_button.configure(text=f"Giỏ hàng ({sum(item['quantity'] for item in self.cart.values())})")

            if not products:
                empty = ctk.CTkFrame(product_area, fg_color="#f9fafb", corner_radius=14)
                empty.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=8)
                self.label(empty, "Không tìm thấy sản phẩm phù hợp.", 14, "normal", MUTED).pack(anchor="w", padx=16,
                                                                                                pady=18)
                return

            for index, product in enumerate(products):
                card = ctk.CTkFrame(product_area, fg_color="#ffffff", corner_radius=16, border_width=1,
                                    border_color=LINE)
                card.grid(row=index // 2, column=index % 2, sticky="nsew", padx=8, pady=8)
                product_area.grid_columnconfigure(index % 2, weight=1)

                top = ctk.CTkFrame(card, fg_color="transparent")
                top.pack(fill="x", padx=14, pady=(14, 8))
                self.product_image_widget(top, product, size=(118, 92)).pack(side="left")

                info = ctk.CTkFrame(top, fg_color="transparent")
                info.pack(side="left", fill="x", expand=True, padx=14)
                self.label(info, product["name"], 16, "bold", TEXT, wraplength=260, justify="left").pack(anchor="w")
                self.label(info, f"{product['category']} | {money(product['price'])}", 14, "bold", BLUE).pack(
                    anchor="w", pady=(4, 0))
                stock_color = GREEN if product["stock"] > 0 else RED
                self.label(info, f"Tồn kho: {product['stock']}", 13, "normal", stock_color).pack(anchor="w",
                                                                                                 pady=(2, 0))

                self.label(card, product["description"] or "Chưa có mô tả.", 13, "normal", MUTED, wraplength=440,
                           justify="left").pack(anchor="w", padx=14, pady=(0, 12))

                def add_to_cart(item=product):
                    if item["stock"] <= 0:
                        self.show_warning("Hết hàng", "Sản phẩm này đã hết hàng")
                        return
                    cart_item = self.cart.setdefault(item["id"], {"product": item, "quantity": 0})
                    if cart_item["quantity"] + 1 > item["stock"]:
                        self.show_warning("Vượt tồn kho", "Số lượng trong giỏ đã bằng tồn kho")
                        return
                    cart_item["quantity"] += 1
                    refresh_shop()

                ctk.CTkButton(card, text="Thêm vào giỏ", height=38, fg_color=PURPLE, hover_color=PURPLE_DARK,
                              command=add_to_cart).pack(fill="x", padx=14, pady=(0, 14))

        search.bind("<Return>", lambda _event: refresh_shop())
        refresh_shop()

    def show_cart(self):
        self.clear_content()
        self.page_title("Giỏ hàng", "Kiểm tra sản phẩm, chọn thanh toán và đặt hàng.")

        body = ctk.CTkFrame(self.content, fg_color="transparent")
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=0)
        body.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)

        right_card = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE, width=470)
        right_card.grid(row=0, column=1, sticky="nsew")
        right_card.grid_propagate(False)

        right = ctk.CTkScrollableFrame(right_card, fg_color=CARD, corner_radius=18)
        right.pack(fill="both", expand=True, padx=8, pady=8)

        header = ctk.CTkFrame(left, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=22, pady=(18, 8))
        header.grid_columnconfigure(0, weight=1)
        self.label(header, "Sản phẩm trong giỏ", 20, "bold", TEXT).grid(row=0, column=0, sticky="w")
        item_count_label = self.label(header, "", 12, "normal", MUTED)
        item_count_label.grid(row=0, column=1, sticky="e")

        cart_list = ctk.CTkScrollableFrame(left, fg_color="transparent")
        cart_list.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 8))

        total_bar = ctk.CTkFrame(left, fg_color="transparent")
        total_bar.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 18))
        total_bar.grid_columnconfigure(0, weight=1)
        ctk.CTkButton(total_bar, text="Tiếp tục mua", height=38, width=130, fg_color=DARK, hover_color="#334155",
                      command=self.show_shop).grid(row=0, column=0, sticky="w")
        total_label = self.label(total_bar, "", 20, "bold", BLUE)
        total_label.grid(row=0, column=1, sticky="e")

        def refresh_cart():
            for child in cart_list.winfo_children():
                child.destroy()

            total = 0
            item_total = sum(item["quantity"] for item in self.cart.values())
            item_count_label.configure(text=f"{item_total} sản phẩm")

            if not self.cart:
                empty = ctk.CTkFrame(cart_list, fg_color="#f9fafb", corner_radius=14)
                empty.pack(fill="x", padx=4, pady=8)
                self.label(empty, "Giỏ hàng đang trống.", 14, "normal", MUTED).pack(anchor="w", padx=16, pady=18)

            for product_id, item in list(self.cart.items()):
                product = item["product"]
                quantity = item["quantity"]
                line_total = product["price"] * quantity
                total += line_total

                row = ctk.CTkFrame(cart_list, fg_color="#f9fafb", corner_radius=14)
                row.pack(fill="x", padx=4, pady=7)
                self.product_image_widget(row, product, size=(86, 68)).pack(side="left", padx=12, pady=10)

                info = ctk.CTkFrame(row, fg_color="transparent")
                info.pack(side="left", fill="x", expand=True, padx=10, pady=10)
                self.label(info, product["name"], 15, "bold", TEXT).pack(anchor="w")
                self.label(info, f"{money(product['price'])} x {quantity} = {money(line_total)}", 13, "normal",
                           MUTED).pack(anchor="w", pady=(2, 0))

                actions = ctk.CTkFrame(row, fg_color="transparent")
                actions.pack(side="right", padx=12, pady=10)

                def dec(pid=product_id):
                    self.cart[pid]["quantity"] -= 1
                    if self.cart[pid]["quantity"] <= 0:
                        self.cart.pop(pid, None)
                    refresh_cart()

                def inc(pid=product_id):
                    item_data = self.cart[pid]
                    if item_data["quantity"] + 1 > item_data["product"]["stock"]:
                        self.show_warning("Vượt tồn kho", "Không thể vượt quá tồn kho")
                        return
                    item_data["quantity"] += 1
                    refresh_cart()

                def remove(pid=product_id):
                    self.cart.pop(pid, None)
                    refresh_cart()

                ctk.CTkButton(actions, text="-", width=36, height=32, fg_color="#6b7280", command=dec).pack(side="left",
                                                                                                            padx=2)
                ctk.CTkButton(actions, text="+", width=36, height=32, fg_color=PURPLE, hover_color=PURPLE_DARK,
                              command=inc).pack(side="left", padx=2)
                ctk.CTkButton(actions, text="Xóa", width=58, height=32, fg_color=RED, hover_color="#b91c1c",
                              command=remove).pack(side="left", padx=2)

            total_label.configure(text=f"Tổng tiền: {money(total)}")

        self.label(right, "Thông tin đặt hàng", 20, "bold", TEXT).pack(anchor="w", padx=14, pady=(14, 10))

        payment_var = ctk.StringVar(value="Tiền mặt")
        qr_box = ctk.CTkFrame(right, fg_color="#f8fafc", corner_radius=14)

        def render_payment_box(_choice=None):
            for child in qr_box.winfo_children():
                child.destroy()
            if payment_var.get() != "Chuyển khoản QR":
                self.label(qr_box, "Khách thanh toán tiền mặt khi nhận hàng.", 13, "normal", MUTED, wraplength=320,
                           justify="left").pack(padx=14, pady=16)
                return

            self.label(qr_box, "Quét mã để thanh toán", 14, "bold").pack(anchor="w", padx=14, pady=(14, 8))
            qr_path = get_qr_image_path()
            if qr_path:
                try:
                    image = ctk.CTkImage(light_image=Image.open(qr_path), dark_image=Image.open(qr_path),
                                         size=(210, 280))
                    self.image_refs.append(image)
                    ctk.CTkLabel(qr_box, image=image, text="").pack(pady=(0, 10))
                except Exception:
                    self.label(qr_box, "Không đọc được ảnh QR.", 13, "bold", RED).pack(padx=14, pady=18)
            else:
                self.label(qr_box, "Chưa có ảnh QR. Người bán cần vào mục Thanh toán để thêm ảnh.", 13, "bold", RED,
                           wraplength=320, justify="left").pack(padx=14, pady=18)
            self.label(qr_box, "MB Bank - 3335292301\nNGUYEN DANG THIEN NHAN", 13, "normal", MUTED,
                       justify="left").pack(anchor="w", padx=14, pady=(0, 14))

        ctk.CTkOptionMenu(right, variable=payment_var, values=list(PAYMENTS), height=40,
                          command=render_payment_box).pack(fill="x", padx=14, pady=6)
        qr_box.pack(fill="x", padx=14, pady=8)
        render_payment_box()

        address = ctk.CTkEntry(right, placeholder_text="Địa chỉ giao hàng", height=40)
        address.insert(0, self.user.get("address") or "")
        address.pack(fill="x", padx=14, pady=6)

        note = ctk.CTkTextbox(right, height=105)
        note.pack(fill="x", padx=14, pady=6)
        note.insert("1.0", "Ghi chú đơn hàng")

        def checkout():
            try:
                if not self.cart:
                    raise ValueError("Giỏ hàng đang trống")
                ship_address = required(address.get(), "Địa chỉ giao hàng", 3, 250)
                with connect() as conn:
                    checked = []
                    for product_id, item in self.cart.items():
                        quantity = to_int(item["quantity"], "Số lượng", 1, 99)
                        product = conn.execute("SELECT * FROM products WHERE id=? AND status='active'",
                                               (product_id,)).fetchone()
                        if not product:
                            raise ValueError("Sản phẩm không tồn tại")
                        if product["stock"] < quantity:
                            raise ValueError(f"Không đủ tồn kho: {product['name']}")
                        checked.append((product, quantity))

                    total_amount = sum(product["price"] * quantity for product, quantity in checked)

                    cur = conn.execute(
                        """
                        INSERT INTO orders(buyer_id,order_date,status,payment,shipping_address,note)
                        VALUES(?,?,?,?,?,?)
                        """,
                        (
                            self.user["id"], today(), "Chờ xác nhận", payment_var.get(),
                            ship_address, note.get("1.0", "end").strip()[:300],
                        ),
                    )
                    order_id = cur.lastrowid
                    payment_code = build_payment_code(order_id)
                    payment_status = "unpaid" if payment_var.get() == "Chuyển khoản QR" else "cash_on_delivery"

                    conn.execute(
                        """
                        UPDATE orders
                        SET payment_code=?, payment_status=?
                        WHERE id=?
                        """,
                        (payment_code, payment_status, order_id),
                    )

                    for product, quantity in checked:
                        conn.execute(
                            "INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES(?,?,?,?)",
                            (order_id, product["id"], quantity, product["price"]),
                        )
                        conn.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product["id"]))

                self.cart = {}
                refresh_cart()
                if payment_var.get() == "Chuyển khoản QR":
                    self.show_sepay_payment_window(order_id, total_amount, payment_code)
                else:
                    self.show_info("Thành công",
                                   f"Đã tạo đơn hàng #{order_id}\nBạn sẽ thanh toán tiền mặt khi nhận hàng.")
                    self.show_orders()
            except Exception as exc:
                self.show_error("Lỗi đặt hàng", str(exc))

        ctk.CTkButton(right, text="Đặt hàng", height=44, fg_color=PURPLE, hover_color=PURPLE_DARK,
                      command=checkout).pack(fill="x", padx=14, pady=(14, 8))
        ctk.CTkButton(right, text="Làm mới giỏ", height=38, fg_color=DARK, hover_color="#334155",
                      command=refresh_cart).pack(fill="x", padx=14, pady=(0, 14))

        refresh_cart()

    def show_orders(self):
        self.clear_content()
        title = "Quản lý đơn hàng" if self.user["role"] == "seller" else "Đơn hàng của tôi"
        self.page_title(title, "Theo dõi chi tiết đơn hàng và cập nhật trạng thái.")
        order_list = self.load_orders(self.user)
        wrap = ctk.CTkScrollableFrame(self.content, fg_color="transparent")
        wrap.pack(fill="both", expand=True)
        if not order_list:
            self.label(wrap, "Chưa có đơn hàng.", 14, "normal", MUTED).pack(anchor="w", pady=10)
            return
        for order in order_list:
            card = ctk.CTkFrame(wrap, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
            card.pack(fill="x", pady=8)
            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=16, pady=(14, 4))
            self.label(top, f"Đơn #{order['id']} - {order['order_date']}", 16, "bold").pack(side="left")
            self.label(top, order["status"], 13, "bold", BLUE).pack(side="right")
            item_text = "; ".join(f"{item['product_name']} x{item['quantity']}" for item in order["items"])
            self.label(card, f"Khách: {order['buyer_name']} | Thanh toán: {order['payment']}", 13, "normal",
                       MUTED).pack(anchor="w", padx=16, pady=2)
            self.label(card, item_text, 13, "normal", MUTED, wraplength=950, justify="left").pack(anchor="w", padx=16,
                                                                                                  pady=2)
            self.label(card, f"Tổng tiền: {money(order['total'])}", 15, "bold", GREEN).pack(anchor="w", padx=16,
                                                                                            pady=(2, 10))
            actions = ctk.CTkFrame(card, fg_color="transparent")
            actions.pack(fill="x", padx=16, pady=(0, 14))

            def detail(order_data=order):
                lines = [
                    f"Đơn hàng #{order_data['id']}",
                    f"Ngày: {order_data['order_date']}",
                    f"Khách: {order_data['buyer_name']} - {order_data['buyer_phone']}",
                    f"Trạng thái: {order_data['status']}",
                    f"Thanh toán: {order_data['payment']}",
                    f"Địa chỉ: {order_data['shipping_address']}",
                    "",
                    "Sản phẩm:",
                ]
                for item in order_data["items"]:
                    lines.append(
                        f"- {item['product_name']} x{item['quantity']} = {money(item['quantity'] * item['unit_price'])}")
                lines.append("")
                lines.append(f"Tổng tiền: {money(order_data['total'])}")
                lines.append(f"Ghi chú: {order_data.get('note') or ''}")
                self.show_info("Chi tiết đơn hàng", "\n".join(lines))

            ctk.CTkButton(actions, text="Chi tiết", width=90, height=34, fg_color=DARK, hover_color="#334155",
                          command=detail).pack(side="left", padx=(0, 8))
            if self.user["role"] == "seller":
                status_var = ctk.StringVar(value=order["status"])
                ctk.CTkOptionMenu(actions, variable=status_var, values=list(ORDER_STATUSES), width=150, height=34).pack(
                    side="left", padx=(0, 8))

                def update_status(order_data=order, var=status_var):
                    new_status = var.get()
                    try:
                        with connect() as conn:
                            old = conn.execute("SELECT status FROM orders WHERE id=?", (order_data["id"],)).fetchone()
                            items = conn.execute("SELECT product_id, quantity FROM order_items WHERE order_id=?",
                                                 (order_data["id"],)).fetchall()
                            if old["status"] != "Đã hủy" and new_status == "Đã hủy":
                                for item in items:
                                    conn.execute("UPDATE products SET stock=stock+? WHERE id=?",
                                                 (item["quantity"], item["product_id"]))
                            elif old["status"] == "Đã hủy" and new_status != "Đã hủy":
                                for item in items:
                                    product = conn.execute("SELECT stock FROM products WHERE id=?",
                                                           (item["product_id"],)).fetchone()
                                    if not product or product["stock"] < item["quantity"]:
                                        raise ValueError("Không đủ tồn kho để mở lại đơn hàng")
                                for item in items:
                                    conn.execute("UPDATE products SET stock=stock-? WHERE id=?",
                                                 (item["quantity"], item["product_id"]))
                            conn.execute("UPDATE orders SET status=? WHERE id=?", (new_status, order_data["id"]))
                        self.show_info("Thành công", "Đã cập nhật đơn hàng")
                        self.show_orders()
                    except Exception as exc:
                        self.show_error("Lỗi", str(exc))

                ctk.CTkButton(actions, text="Cập nhật", width=100, height=34, fg_color=PURPLE, hover_color=PURPLE_DARK,
                              command=update_status).pack(side="left")

    def show_customers(self):
        self.clear_content()
        self.page_title("Khách hàng", "Danh sách khách hàng đã đăng ký.")
        wrap = ctk.CTkScrollableFrame(self.content, fg_color="transparent")
        wrap.pack(fill="both", expand=True)
        customers = rows("SELECT * FROM users WHERE role='buyer' ORDER BY id DESC")
        if not customers:
            self.label(wrap, "Chưa có khách hàng.", 14, "normal", MUTED).pack(anchor="w", pady=10)
            return
        for customer in customers:
            order_count = one("SELECT COUNT(*) count FROM orders WHERE buyer_id=?", (customer["id"],))["count"]
            card = ctk.CTkFrame(wrap, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
            card.pack(fill="x", pady=7)
            self.label(card, customer["full_name"], 16, "bold").pack(anchor="w", padx=16, pady=(12, 0))
            self.label(card,
                       f"{customer['email']} | {customer['phone']} | {customer['address']} | Đơn hàng: {order_count}",
                       13, "normal", MUTED).pack(anchor="w", padx=16, pady=(3, 12))

    def show_reviews(self):
        self.clear_content()
        is_buyer = self.user["role"] == "buyer"
        if is_buyer:
            self.page_title("Đánh giá", "Chỉ đánh giá được sản phẩm trong đơn hàng đã giao.")
        else:
            self.page_title("Đánh giá sản phẩm", "Theo dõi đánh giá sao và nhận xét từ khách hàng.")

        def star_text(rating):
            rating = int(rating or 0)
            return "★" * rating + "☆" * (5 - rating)

        def render_stars(parent, rating, size=18):
            return self.label(parent, star_text(rating), size, "bold", ORANGE)

        wrap = ctk.CTkFrame(self.content, fg_color="transparent")
        wrap.pack(fill="both", expand=True)

        if is_buyer:
            purchased_products = rows(
                """
                SELECT DISTINCT p.id, p.name, p.category, p.price, p.image_path, o.id order_id, o.order_date
                FROM order_items i
                JOIN orders o ON o.id=i.order_id
                JOIN products p ON p.id=i.product_id
                WHERE o.buyer_id=? AND o.status='Đã giao'
                ORDER BY o.id DESC, p.name ASC
                """,
                (self.user["id"],),
            )

            body = ctk.CTkFrame(wrap, fg_color="transparent")
            body.pack(fill="both", expand=True)
            body.grid_columnconfigure(0, weight=5, uniform="reviews")
            body.grid_columnconfigure(1, weight=5, uniform="reviews")
            body.grid_rowconfigure(0, weight=1)

            form = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
            form.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

            side = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
            side.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

            self.label(form, "Viết đánh giá", 20, "bold").pack(anchor="w", padx=20, pady=(18, 4))
            self.label(form, "Chọn sản phẩm đã mua, chọn số sao rồi nhập nhận xét.", 13, "normal", MUTED,
                       wraplength=560, justify="left").pack(anchor="w", padx=20, pady=(0, 14))

            if not purchased_products:
                empty = ctk.CTkFrame(form, fg_color="#f9fafb", corner_radius=14)
                empty.pack(fill="x", padx=20, pady=(0, 16))
                self.label(empty, "Chưa có sản phẩm đủ điều kiện đánh giá.", 15, "bold", TEXT).pack(anchor="w", padx=16,
                                                                                                    pady=(14, 4))
                self.label(empty, "Bạn cần mua hàng và đơn phải được shop cập nhật sang trạng thái Đã giao.", 13,
                           "normal", MUTED, wraplength=500, justify="left").pack(anchor="w", padx=16, pady=(0, 14))
            else:
                option_labels = [f"Đơn #{p['order_id']} - {p['name']}" for p in purchased_products]
                product_var = ctk.StringVar(value=option_labels[0])
                product_map = dict(zip(option_labels, purchased_products))
                selected_rating = {"value": 5}
                star_buttons = []

                self.label(form, "Sản phẩm đã mua", 13, "bold", TEXT).pack(anchor="w", padx=20, pady=(0, 6))
                ctk.CTkOptionMenu(form, variable=product_var, values=option_labels, height=42, fg_color=BLUE,
                                  button_color="#2f6fa3", button_hover_color="#1f5e8e").pack(fill="x", padx=20,
                                                                                             pady=(0, 12))

                selected_info = self.label(form, "", 13, "normal", MUTED, wraplength=560, justify="left")
                selected_info.pack(anchor="w", padx=20, pady=(0, 12))

                self.label(form, "Chọn số sao", 13, "bold", TEXT).pack(anchor="w", padx=20, pady=(0, 6))
                star_row = ctk.CTkFrame(form, fg_color="#f9fafb", corner_radius=14)
                star_row.pack(fill="x", padx=20, pady=(0, 12))

                rating_label = self.label(form, "5/5 sao - Rất hài lòng", 13, "bold", ORANGE)
                rating_label.pack(anchor="w", padx=20, pady=(0, 8))

                def update_stars(value):
                    selected_rating["value"] = value
                    for index, button in enumerate(star_buttons, start=1):
                        button.configure(
                            text="★" if index <= value else "☆",
                            fg_color=ORANGE if index <= value else "#ffffff",
                            text_color="#ffffff" if index <= value else ORANGE,
                            border_color=ORANGE,
                        )
                    labels = {
                        1: "1/5 sao - Không hài lòng",
                        2: "2/5 sao - Cần cải thiện",
                        3: "3/5 sao - Tạm ổn",
                        4: "4/5 sao - Hài lòng",
                        5: "5/5 sao - Rất hài lòng",
                    }
                    rating_label.configure(text=labels[value])

                for value in range(1, 6):
                    button = ctk.CTkButton(
                        star_row,
                        text="★",
                        width=54,
                        height=46,
                        font=("Arial", 24, "bold"),
                        fg_color=ORANGE,
                        hover_color="#c2410c",
                        text_color="#ffffff",
                        border_width=1,
                        border_color=ORANGE,
                        command=lambda rating=value: update_stars(rating),
                    )
                    button.pack(side="left", padx=6, pady=10)
                    star_buttons.append(button)

                content = ctk.CTkTextbox(form, height=150)
                content.pack(fill="x", padx=20, pady=(0, 12))
                content.insert("1.0", "Nhận xét của bạn")

                def update_product_info(*_args):
                    product = product_map.get(product_var.get())
                    if product:
                        existed = one("SELECT COUNT(*) count FROM reviews WHERE buyer_id=? AND product_id=?",
                                      (self.user["id"], product["id"]))["count"]
                        reviewed_text = " | Bạn đã đánh giá sản phẩm này" if existed else ""
                        selected_info.configure(
                            text=f"{product['category']} | {money(product['price'])} | Mua trong đơn #{product['order_id']} ngày {product['order_date']}{reviewed_text}"
                        )

                product_var.trace_add("write", update_product_info)
                update_product_info()
                update_stars(5)

                def submit_review():
                    try:
                        product = product_map.get(product_var.get())
                        if not product:
                            raise ValueError("Chưa chọn sản phẩm để đánh giá")
                        existed = one("SELECT COUNT(*) count FROM reviews WHERE buyer_id=? AND product_id=?",
                                      (self.user["id"], product["id"]))["count"]
                        if existed:
                            raise ValueError("Bạn đã đánh giá sản phẩm này rồi")
                        text = required(content.get("1.0", "end"), "Nội dung đánh giá", 3, 500)
                        if text.lower() == "nhận xét của bạn":
                            raise ValueError("Bạn cần nhập nhận xét thật trước khi gửi")
                        with connect() as conn:
                            conn.execute(
                                "INSERT INTO reviews(product_id,buyer_id,rating,content,created_at) VALUES(?,?,?,?,?)",
                                (product["id"], self.user["id"], selected_rating["value"], text, now_text()),
                            )
                        self.show_info("Thành công", "Đã gửi đánh giá sản phẩm")
                        self.show_reviews()
                    except Exception as exc:
                        self.show_error("Lỗi đánh giá", str(exc))

                ctk.CTkButton(form, text="Gửi đánh giá", height=44, fg_color=PURPLE, hover_color=PURPLE_DARK,
                              command=submit_review).pack(fill="x", padx=20, pady=(0, 18))

            self.label(side, "Đánh giá của tôi", 20, "bold").pack(anchor="w", padx=20, pady=(18, 4))
            self.label(side, "Các đánh giá bạn đã gửi cho sản phẩm đã mua.", 13, "normal", MUTED).pack(anchor="w",
                                                                                                       padx=20,
                                                                                                       pady=(0, 12))
            my_list = ctk.CTkScrollableFrame(side, fg_color="transparent")
            my_list.pack(fill="both", expand=True, padx=14, pady=(0, 14))
            my_reviews = rows(
                """
                SELECT r.*, p.name product_name, p.category
                FROM reviews r
                JOIN products p ON p.id=r.product_id
                WHERE r.buyer_id=?
                ORDER BY r.id DESC
                """,
                (self.user["id"],),
            )
            if not my_reviews:
                self.label(my_list, "Bạn chưa gửi đánh giá nào.", 14, "normal", MUTED).pack(anchor="w", pady=10)
            for review in my_reviews:
                card = ctk.CTkFrame(my_list, fg_color="#f9fafb", corner_radius=14, border_width=1, border_color=LINE)
                card.pack(fill="x", pady=7)
                self.label(card, review["product_name"], 15, "bold", TEXT).pack(anchor="w", padx=14, pady=(12, 2))
                render_stars(card, review["rating"], 18).pack(anchor="w", padx=14)
                self.label(card, f"{review['category']} | {review['created_at']}", 12, "normal", MUTED).pack(anchor="w",
                                                                                                             padx=14,
                                                                                                             pady=(2,
                                                                                                                   4))
                self.label(card, review["content"], 13, "normal", TEXT, wraplength=560, justify="left").pack(anchor="w",
                                                                                                             padx=14,
                                                                                                             pady=(0,
                                                                                                                   12))
            return

        review_rows = rows(
            """
            SELECT r.*, p.name product_name, p.category, u.full_name buyer_name, u.phone buyer_phone
            FROM reviews r
            JOIN products p ON p.id=r.product_id
            JOIN users u ON u.id=r.buyer_id
            ORDER BY r.id DESC
            """
        )
        total_reviews = len(review_rows)
        avg_rating = sum(int(review["rating"]) for review in review_rows) / total_reviews if total_reviews else 0
        top_product = one(
            """
            SELECT p.name, AVG(r.rating) avg_rating, COUNT(*) count
            FROM reviews r
            JOIN products p ON p.id=r.product_id
            GROUP BY p.id, p.name
            ORDER BY avg_rating DESC, count DESC
            LIMIT 1
            """
        )

        stats = ctk.CTkFrame(wrap, fg_color="transparent")
        stats.pack(fill="x", pady=(0, 16))
        stat_items = [
            ("Tổng đánh giá", str(total_reviews), BLUE),
            ("Điểm trung bình", f"{avg_rating:.1f}/5", ORANGE),
            ("Sản phẩm nổi bật", top_product["name"] if top_product else "Chưa có", PURPLE),
        ]
        for title, value, color in stat_items:
            card = ctk.CTkFrame(stats, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
            card.pack(side="left", fill="x", expand=True, padx=7)
            self.label(card, title, 13, "bold", MUTED).pack(anchor="w", padx=18, pady=(16, 4))
            self.label(card, value, 20, "bold", color, wraplength=320, justify="left").pack(anchor="w", padx=18,
                                                                                            pady=(0, 16))

        list_card = ctk.CTkFrame(wrap, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        list_card.pack(fill="both", expand=True)
        self.label(list_card, "Đánh giá từ khách hàng", 20, "bold").pack(anchor="w", padx=20, pady=(18, 4))
        self.label(list_card, "Người bán xem sao, nhận xét và sản phẩm được khách đánh giá.", 13, "normal", MUTED).pack(
            anchor="w", padx=20, pady=(0, 12))

        list_frame = ctk.CTkScrollableFrame(list_card, fg_color="transparent")
        list_frame.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        if not review_rows:
            self.label(list_frame, "Chưa có đánh giá từ khách hàng.", 14, "normal", MUTED).pack(anchor="w", pady=10)
            return

        for review in review_rows:
            card = ctk.CTkFrame(list_frame, fg_color="#f9fafb", corner_radius=14, border_width=1, border_color=LINE)
            card.pack(fill="x", pady=7)
            head = ctk.CTkFrame(card, fg_color="transparent")
            head.pack(fill="x", padx=14, pady=(12, 2))
            self.label(head, review["product_name"], 16, "bold", TEXT).pack(side="left")
            render_stars(head, review["rating"], 18).pack(side="right")
            self.label(card, f"Khách: {review['buyer_name']} | SĐT: {review['buyer_phone']} | {review['created_at']}",
                       12, "normal", MUTED).pack(anchor="w", padx=14, pady=(2, 4))
            self.label(card, review["content"], 13, "normal", TEXT, wraplength=1050, justify="left").pack(anchor="w",
                                                                                                          padx=14,
                                                                                                          pady=(0, 12))

    def show_payment_settings(self):
        self.clear_content()
        self.page_title("Cài đặt thanh toán", "Người bán có thể thay đổi ảnh QR chuyển khoản cho khách hàng.")
        card = ctk.CTkFrame(self.content, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        card.pack(fill="x")
        self.label(card, "Ảnh QR thanh toán", 20, "bold").pack(anchor="w", padx=22, pady=(20, 6))
        self.label(card, "Chọn ảnh QR ngân hàng của shop. Khách chọn thanh toán QR sẽ thấy ảnh này.", 14, "normal",
                   MUTED).pack(anchor="w", padx=22, pady=(0, 16))

        preview = ctk.CTkFrame(card, fg_color="#f8fafc", corner_radius=16)
        preview.pack(fill="x", padx=22, pady=(0, 16))
        qr_preview = ctk.CTkFrame(preview, fg_color="transparent", width=260)
        qr_preview.pack(side="left", padx=18, pady=18)
        qr_preview.pack_propagate(False)
        info = ctk.CTkFrame(preview, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True, padx=18, pady=18)

        def render_preview():
            for child in qr_preview.winfo_children():
                child.destroy()
            for child in info.winfo_children():
                child.destroy()
            qr_path = get_qr_image_path()
            if qr_path:
                try:
                    image = ctk.CTkImage(light_image=Image.open(qr_path), dark_image=Image.open(qr_path),
                                         size=(220, 280))
                    self.image_refs.append(image)
                    ctk.CTkLabel(qr_preview, image=image, text="").pack()
                except Exception:
                    self.label(qr_preview, "Không đọc được ảnh QR", 14, "bold", RED).pack(padx=20, pady=80)
            else:
                self.label(qr_preview, "Chưa có ảnh QR", 15, "bold", RED).pack(padx=30, pady=90)
            current_text = str(qr_path) if qr_path else "Chưa chọn ảnh"
            self.label(info, "QR hiện tại", 16, "bold").pack(anchor="w")
            self.label(info, current_text, 13, "normal", MUTED, wraplength=620, justify="left").pack(anchor="w",
                                                                                                     pady=(6, 16))
            self.label(info, "Thông tin chuyển khoản", 16, "bold").pack(anchor="w", pady=(0, 6))
            self.label(info, "Ngân hàng: MB Bank", 13, "normal", MUTED).pack(anchor="w")
            self.label(info, "Chủ tài khoản: NGUYEN DANG THIEN NHAN", 13, "normal", MUTED).pack(anchor="w")
            self.label(info, "Số tài khoản: 3335292301", 13, "normal", MUTED).pack(anchor="w")
            self.label(info, "Nội dung: Thanh toán AIShop", 13, "normal", MUTED).pack(anchor="w")

        def choose_qr():
            path = filedialog.askopenfilename(
                title="Chọn ảnh QR thanh toán",
                filetypes=[("Ảnh", "*.png;*.jpg;*.jpeg;*.webp"), ("Tất cả file", "*.*")],
            )
            if not path:
                return
            try:
                source = Path(path)
                ASSET_DIR.mkdir(parents=True, exist_ok=True)
                target = ASSET_DIR / f"{QR_IMAGE_NAME}{source.suffix.lower()}"
                shutil.copy2(source, target)
                set_setting("qr_image_path", to_relative_asset_path(target))
                self.show_info("Thành công", "Đã cập nhật ảnh QR thanh toán")
                render_preview()
            except Exception as exc:
                self.show_error("Lỗi", f"Không thể lưu ảnh QR: {exc}")

        ctk.CTkButton(card, text="Chọn ảnh QR mới", height=42, fg_color=PURPLE, hover_color=PURPLE_DARK,
                      command=choose_qr).pack(fill="x", padx=22, pady=(0, 12))
        ctk.CTkButton(card, text="Quay lại tổng quan", height=40, fg_color=DARK, hover_color="#334155",
                      command=self.show_dashboard).pack(fill="x", padx=22, pady=(0, 22))
        render_preview()

    def show_ai_center(self, default_query=None):
        self.clear_content()
        is_seller = bool(self.user and self.user.get("role") == "seller")
        subtitle = "Gợi ý sản phẩm và sinh nội dung bán hàng cơ bản." if is_seller else "Gợi ý sản phẩm phù hợp theo nhu cầu mua hàng."
        self.page_title("AI Assistant", subtitle)

        body = ctk.CTkFrame(self.content, fg_color="transparent")
        body.pack(fill="both", expand=True)

        left = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        if is_seller:
            left.pack(side="left", fill="both", expand=True, padx=(0, 10))
            right = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE, width=430)
            right.pack(side="right", fill="both")
            right.pack_propagate(False)
        else:
            left.pack(fill="both", expand=True)
            right = None

        self.label(left, "Tư vấn tìm sản phẩm", 18, "bold").pack(anchor="w", padx=18, pady=(16, 8))
        query = ctk.CTkTextbox(left, height=120)
        query.pack(fill="x", padx=18, pady=8)
        query.insert("1.0", default_query or "Tôi cần laptop học tập giá khoảng 15 triệu")

        result = ctk.CTkTextbox(left, height=360 if not is_seller else 280)

        def find_matching_products(text):
            text = normalize(text)
            candidates = []
            for product in self.active_products():
                haystack = normalize(
                    f"{product['name']} {product['category']} {product['tags']} {product['description']}")
                score = sum(1 for word in text.split() if word and word in haystack)
                if score:
                    candidates.append((score, product))
            candidates.sort(key=lambda item: item[0], reverse=True)
            return [product for _score, product in candidates]

        def suggest():
            text = query.get("1.0", "end").strip()
            candidates = find_matching_products(text)
            result.delete("1.0", "end")
            if not candidates:
                result.insert("1.0", "Chưa tìm thấy sản phẩm phù hợp. Hãy thử nhập tên danh mục hoặc nhu cầu rõ hơn.")
                return

            lines = ["Gợi ý sản phẩm phù hợp:", ""]
            for product in candidates[:5]:
                lines.append(f"- {product['name']} | {money(product['price'])} | Tồn: {product['stock']}")
                lines.append(f"  Lý do: {product['description']}")
                lines.append("")
            result.insert("1.0", chr(10).join(lines))

        ctk.CTkButton(left, text="Tìm gợi ý", height=42, fg_color=PURPLE, hover_color=PURPLE_DARK,
                      command=suggest).pack(fill="x", padx=18, pady=(4, 10))
        result.pack(fill="both", expand=True, padx=18, pady=(0, 18))

        if not is_seller:
            return

        self.label(right, "Sinh nội dung bán hàng", 18, "bold").pack(anchor="w", padx=18, pady=(16, 8))
        self.label(
            right,
            "Nhập yêu cầu như ô tư vấn. App sẽ tìm sản phẩm phù hợp rồi sinh nội dung bán hàng.",
            12,
            "normal",
            MUTED,
            wraplength=360,
            justify="left",
        ).pack(anchor="w", padx=18, pady=(0, 8))

        content_prompt = ctk.CTkTextbox(right, height=120)
        content_prompt.pack(fill="x", padx=18, pady=8)
        content_prompt.insert("1.0", "Tôi cần nội dung bán tai nghe bluetooth, giọng thân thiện, có ưu đãi freeship")

        match_label = self.label(right, "Chưa tìm sản phẩm", 12, "normal", MUTED, wraplength=360, justify="left")
        match_label.pack(anchor="w", padx=18, pady=(0, 6))

        content_result = ctk.CTkTextbox(right, height=260)

        def generate_content():
            prompt = content_prompt.get("1.0", "end").strip()
            content_result.delete("1.0", "end")
            if not prompt:
                match_label.configure(text="Chưa nhập yêu cầu")
                content_result.insert("1.0", "Bạn cần nhập yêu cầu trước khi sinh nội dung.")
                return

            matches = find_matching_products(prompt)
            product = matches[0] if matches else None
            normalized_prompt = normalize(prompt)

            if product:
                match_label.configure(text=f"Đã tìm thấy sản phẩm phù hợp: {product['name']}")
                lines = [
                    f"Sản phẩm phù hợp: {product['name']}",
                    "",
                    f"{product['name']} hiện có giá {money(product['price'])}. {product['description']}",
                    "",
                    f"Sản phẩm thuộc danh mục {product['category']}, phù hợp với nhu cầu: {prompt}.",
                    f"Hiện còn {product['stock']} sản phẩm trong kho.",
                    "",
                    "Đặt hàng ngay tại AIShop để được tư vấn và hỗ trợ nhanh chóng.",
                ]
                if len(matches) > 1:
                    other_names = ", ".join(item["name"] for item in matches[1:4])
                    lines.extend(["", f"Sản phẩm liên quan: {other_names}"])
            else:
                match_label.configure(text="Chưa tìm thấy sản phẩm khớp, đang sinh nội dung tổng quát")
                lines = [
                    "Nội dung bán hàng gợi ý",
                    "",
                    f"Dựa trên yêu cầu: {prompt}",
                    "",
                    "AIShop mang đến sản phẩm phù hợp với nhu cầu của khách hàng, giá cả rõ ràng, thông tin minh bạch và hỗ trợ đặt hàng nhanh chóng.",
                    "",
                    "Hãy liên hệ AIShop để được tư vấn sản phẩm phù hợp nhất.",
                ]

            if "freeship" in normalized_prompt or "miễn phí ship" in normalized_prompt:
                lines.append("Ưu đãi: hỗ trợ freeship cho đơn hàng phù hợp.")
            if "giảm giá" in normalized_prompt or "khuyến mãi" in normalized_prompt:
                lines.append("Ưu đãi khuyến mãi đang được áp dụng trong thời gian giới hạn.")
            if "ngắn gọn" in normalized_prompt:
                lines = [line for line in lines if line][:5]

            content_result.insert("1.0", chr(10).join(lines))

        def save_content():
            text = content_result.get("1.0", "end").strip()
            if not text:
                self.show_warning("Chưa có nội dung", "Bạn cần sinh hoặc nhập nội dung trước khi lưu.")
                return
            path = filedialog.asksaveasfilename(
                defaultextension=".txt",
                initialfile="noi_dung_ban_hang.txt",
                filetypes=[("Text files", "*.txt"), ("Tất cả file", "*.*")],
                title="Lưu nội dung bán hàng",
            )
            if not path:
                return
            Path(path).write_text(text, encoding="utf-8")
            self.show_info("Thành công", "Đã lưu nội dung đã chỉnh sửa.")

        def clear_content():
            content_prompt.delete("1.0", "end")
            content_result.delete("1.0", "end")
            match_label.configure(text="Chưa tìm sản phẩm")

        ctk.CTkButton(right, text="Tìm sản phẩm và sinh nội dung", height=40, fg_color=PURPLE, hover_color=PURPLE_DARK,
                      command=generate_content).pack(fill="x", padx=18, pady=(0, 8))
        content_result.pack(fill="both", expand=True, padx=18, pady=(0, 8))

        button_row = ctk.CTkFrame(right, fg_color="transparent")
        button_row.pack(fill="x", padx=18, pady=(0, 18))
        ctk.CTkButton(button_row, text="Lưu bản sửa", height=38, fg_color=DARK, hover_color="#334155",
                      command=save_content).pack(side="left", fill="x", expand=True, padx=(0, 5))
        ctk.CTkButton(button_row, text="Xóa", width=80, height=38, fg_color=RED, hover_color="#b91c1c",
                      command=clear_content).pack(side="left", padx=(5, 0))

    def show_invoice_export(self):
        self.clear_content()
        self.page_title("Xuất hóa đơn", "Chọn đơn hàng và lưu hóa đơn bán hàng ra file TXT.")

        orders = self.load_orders({"role": "seller", "id": 0})
        selected = {"order": orders[0] if orders else None}

        body = ctk.CTkFrame(self.content, fg_color="transparent")
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=4, uniform="invoice")
        body.grid_columnconfigure(1, weight=6, uniform="invoice")
        body.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        right = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        self.label(left, "Danh sách đơn hàng", 18, "bold").pack(anchor="w", padx=18, pady=(16, 4))
        self.label(left, "Bấm chọn một đơn để xem trước hóa đơn.", 12, "normal", MUTED).pack(anchor="w", padx=18,
                                                                                             pady=(0, 10))

        order_list = ctk.CTkScrollableFrame(left, fg_color="transparent")
        order_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self.label(right, "Xem trước hóa đơn", 18, "bold").pack(anchor="w", padx=18, pady=(16, 8))
        preview = ctk.CTkTextbox(right, height=520, font=("Consolas", 13))
        preview.pack(fill="both", expand=True, padx=18, pady=(0, 12))

        total_label = self.label(right, "Tổng tiền: 0đ", 18, "bold", BLUE)
        total_label.pack(anchor="e", padx=18, pady=(0, 8))

        def invoice_text(order):
            lines = [
                "AI SHOP - HÓA ĐƠN BÁN HÀNG",
                "=" * 46,
                f"Mã hóa đơn: HD{order['id']:05d}",
                f"Mã đơn hàng: #{order['id']}",
                f"Ngày lập: {today()}",
                f"Ngày đặt: {order['order_date']}",
                "",
                "THÔNG TIN KHÁCH HÀNG",
                "-" * 46,
                f"Khách hàng: {order['buyer_name']}",
                f"Số điện thoại: {order['buyer_phone']}",
                f"Địa chỉ giao hàng: {order['shipping_address']}",
                f"Thanh toán: {order['payment']}",
                f"Trạng thái: {order['status']}",
            ]
            if order.get("note"):
                lines.append(f"Ghi chú: {order['note']}")

            lines.extend(["", "CHI TIẾT SẢN PHẨM", "-" * 46])
            for index, item in enumerate(order["items"], start=1):
                subtotal = item["quantity"] * item["unit_price"]
                lines.append(f"{index}. {item['product_name']}")
                lines.append(
                    f"   SL: {item['quantity']} | Đơn giá: {money(item['unit_price'])} | Thành tiền: {money(subtotal)}")

            lines.extend([
                "",
                "-" * 46,
                f"TỔNG TIỀN: {money(order['total'])}",
                "=" * 46,
                "Cảm ơn quý khách đã mua hàng tại AIShop.",
            ])
            return chr(10).join(lines)

        def render(order):
            selected["order"] = order
            preview.configure(state="normal")
            preview.delete("1.0", "end")
            preview.insert("1.0", invoice_text(order))
            preview.configure(state="disabled")
            total_label.configure(text=f"Tổng tiền: {money(order['total'])}")

        def export_invoice():
            order = selected["order"]
            if not order:
                self.show_warning("Chưa có đơn hàng", "Không có đơn hàng để xuất hóa đơn.")
                return
            path = filedialog.asksaveasfilename(
                defaultextension=".txt",
                initialfile=f"hoa_don_HD{order['id']:05d}.txt",
                filetypes=[("Text files", "*.txt"), ("Tất cả file", "*.*")],
                title="Lưu hóa đơn",
            )
            if not path:
                return
            Path(path).write_text(invoice_text(order), encoding="utf-8")
            self.show_info("Thành công", "Đã xuất hóa đơn thành công.")

        if not orders:
            empty = ctk.CTkFrame(order_list, fg_color="#f9fafb", corner_radius=14)
            empty.pack(fill="x", pady=8)
            self.label(empty, "Chưa có đơn hàng.", 14, "bold", TEXT).pack(anchor="w", padx=14, pady=(14, 4))
            self.label(empty, "Khi có đơn hàng mới, bạn có thể xuất hóa đơn tại đây.", 12, "normal", MUTED,
                       wraplength=320, justify="left").pack(anchor="w", padx=14, pady=(0, 14))
            preview.insert("1.0", "Chưa có đơn hàng để xuất hóa đơn.")
            preview.configure(state="disabled")
        else:
            for order in orders:
                row = ctk.CTkFrame(order_list, fg_color="#f9fafb", corner_radius=14, border_width=1, border_color=LINE)
                row.pack(fill="x", pady=6)
                self.label(row, f"Đơn #{order['id']} - {order['buyer_name']}", 14, "bold", TEXT).pack(anchor="w",
                                                                                                      padx=14,
                                                                                                      pady=(10, 2))
                self.label(row, f"{order['order_date']} | {order['status']} | {money(order['total'])}", 12, "normal",
                           MUTED).pack(anchor="w", padx=14, pady=(0, 8))
                ctk.CTkButton(row, text="Chọn đơn này", height=34, fg_color=PURPLE, hover_color=PURPLE_DARK,
                              command=lambda current=order: render(current)).pack(fill="x", padx=14, pady=(0, 12))
            render(orders[0])

        ctk.CTkButton(right, text="Xuất hóa đơn TXT", height=42, fg_color=PURPLE, hover_color=PURPLE_DARK,
                      command=export_invoice).pack(fill="x", padx=18, pady=(0, 18))

    def show_reports(self):
        self.clear_content()
        self.page_title("Báo cáo", "Xem nhanh doanh thu, đơn hàng, sản phẩm và xuất dữ liệu CSV.")
        orders = self.load_orders({"role": "seller", "id": 0})
        valid_orders = [order for order in orders if order["status"] != "Đã hủy"]
        products = self.active_products()
        total_revenue = sum(order["total"] for order in valid_orders)
        total_orders = len(valid_orders)
        total_products = len(products)
        total_buyers = one("SELECT COUNT(*) count FROM users WHERE role='buyer'")["count"]

        top = ctk.CTkFrame(self.content, fg_color="transparent")
        top.pack(fill="x", pady=(0, 18))
        for title, value, color in [
            ("Tổng doanh thu", money(total_revenue), PURPLE),
            ("Tổng đơn hàng", str(total_orders), GREEN),
            ("Sản phẩm đang bán", str(total_products), BLUE),
            ("Khách hàng", str(total_buyers), ORANGE),
        ]:
            card = ctk.CTkFrame(top, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
            card.pack(side="left", fill="x", expand=True, padx=7)
            self.label(card, title, 13, "bold", MUTED).pack(anchor="w", padx=18, pady=(16, 4))
            self.label(card, value, 22, "bold", color).pack(anchor="w", padx=18, pady=(0, 16))

        body = ctk.CTkFrame(self.content, fg_color="transparent")
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=1, uniform="reports")
        body.grid_columnconfigure(1, weight=1, uniform="reports")
        body.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        right = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        self.label(left, "Đơn hàng gần đây", 18, "bold").pack(anchor="w", padx=18, pady=(16, 8))
        order_list = ctk.CTkScrollableFrame(left, fg_color="transparent")
        order_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        if not orders:
            self.label(order_list, "Chưa có đơn hàng.", 13, "normal", MUTED).pack(anchor="w", pady=10)
        for order in orders[:10]:
            row = ctk.CTkFrame(order_list, fg_color="#f9fafb", corner_radius=14)
            row.pack(fill="x", pady=6)
            self.label(row, f"Đơn #{order['id']} - {order['buyer_name']}", 14, "bold").pack(anchor="w", padx=14,
                                                                                            pady=(10, 0))
            color = GREEN if order["status"] != "Đã hủy" else RED
            self.label(row, f"{order['order_date']} | {order['status']} | {money(order['total'])}", 12, "normal",
                       color).pack(anchor="w", padx=14, pady=(2, 10))

        self.label(right, "Doanh thu theo danh mục", 22, "bold").pack(anchor="w", padx=20, pady=(18, 10))
        category_rows = rows(
            """
            SELECT p.category, SUM(i.quantity*i.unit_price) revenue
            FROM order_items i
            JOIN products p ON p.id=i.product_id
            JOIN orders o ON o.id=i.order_id
            WHERE o.status!='Đã hủy'
            GROUP BY p.category
            ORDER BY revenue DESC
            """
        )
        chart = Canvas(right, height=360, bg=CARD, highlightthickness=0)
        chart.pack(fill="both", expand=True, padx=20, pady=(0, 16))
        self.draw_category_chart(chart, category_rows)

        bottom = ctk.CTkFrame(self.content, fg_color="transparent")
        bottom.pack(fill="x", pady=(18, 0))

        def export_orders():
            path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")],
                                                title="Lưu báo cáo đơn hàng")
            if not path:
                return
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(["ID", "Ngày", "Khách", "Tổng tiền", "Trạng thái", "Thanh toán", "Địa chỉ"])
                for order in orders:
                    writer.writerow(
                        [order["id"], order["order_date"], order["buyer_name"], order["total"], order["status"],
                         order["payment"], order["shipping_address"]])
            self.show_info("Thành công", "Đã xuất báo cáo đơn hàng")

        def export_products():
            path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")],
                                                title="Lưu báo cáo sản phẩm")
            if not path:
                return
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(["ID", "Tên", "Danh mục", "Giá", "Tồn kho", "Cảnh báo", "Ảnh", "Tags", "Mô tả"])
                for product in products:
                    writer.writerow(
                        [product["id"], product["name"], product["category"], product["price"], product["stock"],
                         product["reorder_level"], product.get("image_path") or "", product["tags"],
                         product["description"]])
            self.show_info("Thành công", "Đã xuất báo cáo sản phẩm")

        ctk.CTkButton(bottom, text="Xuất báo cáo đơn hàng CSV", height=42, fg_color=PURPLE, hover_color=PURPLE_DARK,
                      command=export_orders).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(bottom, text="Xuất báo cáo sản phẩm CSV", height=42, fg_color=DARK, hover_color="#334155",
                      command=export_products).pack(side="left", fill="x", expand=True, padx=(8, 0))

    def draw_category_chart(self, canvas, data):
        def redraw(_event=None):
            canvas.delete("all")
            w = max(canvas.winfo_width(), 520)
            h = max(canvas.winfo_height(), 340)
            if not data:
                canvas.create_text(
                    w / 2,
                    h / 2,
                    text="Chưa có dữ liệu danh mục",
                    fill=MUTED,
                    font=("Arial", 15, "bold"),
                )
                return

            max_value = max(row["revenue"] for row in data) or 1
            items = data[:5]
            bar_x = 165
            value_x = w - 18
            max_bar_width = max(120, value_x - bar_x - 92)
            row_gap = max(54, (h - 44) / max(len(items), 1))
            bar_height = 30
            colors = [PURPLE, BLUE, GREEN, ORANGE, RED]

            for index, row in enumerate(items):
                y = 26 + index * row_gap
                label = str(row["category"])
                revenue = row["revenue"] or 0
                width = max(3, int(max_bar_width * revenue / max_value))
                color = colors[index % len(colors)]

                canvas.create_text(
                    16,
                    y + bar_height / 2,
                    text=label[:18],
                    anchor="w",
                    fill=TEXT,
                    font=("Arial", 13, "bold"),
                )
                canvas.create_rectangle(
                    bar_x,
                    y,
                    bar_x + max_bar_width,
                    y + bar_height,
                    fill="#eef2ff",
                    outline="#eef2ff",
                )
                canvas.create_rectangle(
                    bar_x,
                    y,
                    bar_x + width,
                    y + bar_height,
                    fill=color,
                    outline=color,
                )
                canvas.create_text(
                    value_x,
                    y + bar_height / 2,
                    text=money(revenue),
                    anchor="e",
                    fill=TEXT,
                    font=("Arial", 13, "bold"),
                )

        canvas.bind("<Configure>", redraw)
        redraw()


if __name__ == "__main__":
    app = AIShopV5()
    app.mainloop()
