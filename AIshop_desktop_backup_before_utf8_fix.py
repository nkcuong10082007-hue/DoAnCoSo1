# -*- coding: utf-8 -*-

import csv
import hashlib
import hmac
import os
import re
import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path
from tkinter import Canvas, filedialog, messagebox

import customtkinter as ctk
from PIL import Image


APP_NAME = "AIShop Desktop V5"
DB = Path(__file__).with_name("aishop_v5.db")
ASSET_DIR = Path(__file__).with_name("aishop_assets")
PRODUCT_IMAGE_DIR = ASSET_DIR / "products"
QR_IMAGE_NAME = "qr_payment"
DEFAULT_QR_IMAGE = Path(__file__).with_name("qr_mb.png")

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
                        "tai nghe bluetooth âm thanh pin tốt",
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
        path = product.get("image_path") or ""
        if path and Path(path).exists():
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
        username.insert(0, "ndtn07")
        password = ctk.CTkEntry(form, placeholder_text="Mật khẩu", show="*", height=46, corner_radius=12)
        password.pack(fill="x", pady=8)
        password.insert(0, "ndtn2317")

        def submit_login():
            user = one("SELECT * FROM users WHERE username=?", (username.get().strip(),))
            if not user or not verify_password(password.get(), user["password_hash"]):
                messagebox.showerror("Lỗi", "Sai tài khoản hoặc mật khẩu")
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
                messagebox.showerror("Lỗi đăng ký", str(exc))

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

        def section(text):
            self.label(sidebar, text, 13, "bold", "#a78bfa").pack(anchor="w", padx=24, pady=(18, 7))

        def nav(text, command, active=False, badge=None):
            row = ctk.CTkFrame(sidebar, fg_color=PURPLE if active else "transparent", corner_radius=10)
            row.pack(fill="x", padx=14, pady=4)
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
                command=command,
            )
            button.pack(side="left", fill="x", expand=True)
            if badge:
                badge_box = ctk.CTkFrame(row, fg_color="#9333ea", corner_radius=10, width=38, height=22)
                badge_box.pack(side="right", padx=(0, 10))
                badge_box.pack_propagate(False)
                self.label(badge_box, str(badge), 11, "bold", "#ffffff").pack(expand=True)

        if self.user["role"] == "seller":
            pending_count = one("SELECT COUNT(*) count FROM orders WHERE status='Ch? x?c nh?n'")["count"]
            section("QU?N L?")
            nav("  T?ng quan", self.show_dashboard, True)
            nav("  ??n h?ng", self.show_orders, badge=pending_count if pending_count else None)
            nav("  S?n ph?m", self.show_products)
            nav("  Kh?ch h?ng", self.show_customers)
            nav("  Thanh to?n", self.show_payment_settings)
            nav("  B?o c?o", self.show_reports)
            section("AI CENTER")
            nav("  AI Assistant", self.show_ai_center)
            nav("  Ph?n t?ch ??nh gi?", self.show_reviews)
            nav("  G?i ? nh?p h?ng", self.show_reports)
        else:
            section("MUA H?NG")
            nav("  Mua h?ng", self.show_shop, True)
            nav("  Gi? h?ng", self.show_cart, badge=sum(item["quantity"] for item in self.cart.values()) or None)
            nav("  ??n c?a t?i", self.show_orders)
            nav("  ??nh gi?", self.show_reviews)
            section("AI CENTER")
            nav("  AI t? v?n", self.show_ai_center)

        bottom = ctk.CTkFrame(sidebar, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=18, pady=18)
        ctk.CTkFrame(bottom, height=1, fg_color="#1f2937").pack(fill="x", pady=(0, 14))
        for text, command in [("?ng d?ng", self.show_dashboard if self.user["role"] == "seller" else self.show_shop), ("C?i ??t", self.show_payment_settings if self.user["role"] == "seller" else self.show_shop)]:
            ctk.CTkButton(
                bottom,
                text="  " + text,
                height=36,
                anchor="w",
                corner_radius=9,
                fg_color="transparent",
                hover_color="#172033",
                text_color="#d1d5db",
                command=command,
            ).pack(fill="x", pady=2)
        ctk.CTkButton(
            bottom,
            text="??ng xu?t",
            height=38,
            corner_radius=10,
            fg_color=RED,
            hover_color="#b91c1c",
            command=self.logout,
        ).pack(fill="x", pady=(10, 0))

        main = ctk.CTkFrame(shell, fg_color="#f5f7fb")
        main.pack(side="right", fill="both", expand=True)
        self.topbar = ctk.CTkFrame(main, fg_color="#ffffff", height=74, corner_radius=0)
        self.topbar.pack(fill="x")
        self.topbar.pack_propagate(False)

        search = ctk.CTkEntry(
            self.topbar,
            placeholder_text="T?m ki?m s?n ph?m, ??n h?ng, kh?ch h?ng...",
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
                text="Xu?t b?o c?o",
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
                text="+ Th?m s?n ph?m",
                width=150,
                height=38,
                corner_radius=10,
                fg_color=PURPLE,
                hover_color=PURPLE_DARK,
                command=self.show_products,
            ).pack(side="left", padx=(0, 20))

        for mark in ["!", "..."]:
            circle = ctk.CTkFrame(self.topbar, width=36, height=36, corner_radius=18, fg_color="#ffffff", border_width=1, border_color=LINE)
            circle.pack(side="left", padx=(0, 10))
            circle.pack_propagate(False)
            self.label(circle, mark, 13, "bold", TEXT).pack(expand=True)

        avatar = ctk.CTkFrame(self.topbar, width=40, height=40, corner_radius=20, fg_color="#ede9fe")
        avatar.pack(side="left", padx=(0, 10))
        avatar.pack_propagate(False)
        self.label(avatar, (self.user["full_name"] or "A")[0].upper(), 16, "bold", PURPLE).pack(expand=True)
        profile = ctk.CTkFrame(self.topbar, fg_color="transparent")
        profile.pack(side="left", padx=(0, 26))
        self.label(profile, self.user["full_name"], 13, "bold", TEXT).pack(anchor="w")
        self.label(profile, "Admin" if self.user["role"] == "seller" else "Buyer", 11, "normal", MUTED).pack(anchor="w")

        self.content = ctk.CTkScrollableFrame(main, fg_color="#f5f7fb", corner_radius=0)
        self.content.pack(fill="both", expand=True, padx=28, pady=24)
        if self.user["role"] == "seller":
            self.show_dashboard()
        else:
            self.show_shop()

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
        valid_orders = [order for order in orders if order["status"] != "?? h?y"]
        today_orders = [order for order in valid_orders if order["order_date"] == today()]
        today_revenue = sum(order["total"] for order in today_orders)
        new_buyers = one("SELECT COUNT(*) count FROM users WHERE role='buyer' AND date(created_at)=date('now')")["count"]
        conversion = 3.24 if data["products"] else 0

        header = ctk.CTkFrame(self.content, fg_color="transparent")
        header.pack(fill="x", pady=(0, 18))
        left = ctk.CTkFrame(header, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        hour = datetime.now().hour
        greeting = "Ch?o bu?i s?ng" if hour < 12 else "Ch?o bu?i chi?u" if hour < 18 else "Ch?o bu?i t?i"
        self.label(left, greeting + "!", 24, "bold", TEXT).pack(anchor="w")
        self.label(left, "H?m nay l? m?t ng?y t?t ?? t?ng doanh s? c?ng AIShop.", 13, "normal", MUTED).pack(anchor="w", pady=(4, 0))

        metrics = ctk.CTkFrame(self.content, fg_color="transparent")
        metrics.pack(fill="x", pady=(0, 18))
        self.dashboard_stat_card(metrics, "Doanh thu h?m nay", money(today_revenue), "+ 18.6% so v?i h?m qua", PURPLE, "D")
        self.dashboard_stat_card(metrics, "??n h?ng h?m nay", str(len(today_orders)), "+ 11.2% so v?i h?m qua", GREEN, "O")
        self.dashboard_stat_card(metrics, "Kh?ch h?ng m?i", str(new_buyers), "+ 8.4% so v?i h?m qua", ORANGE, "K")
        self.dashboard_stat_card(metrics, "T? l? chuy?n ??i", f"{conversion:.2f}%", "+ 15.3% so v?i h?m qua", BLUE, "T")

        middle = ctk.CTkFrame(self.content, fg_color="transparent")
        middle.pack(fill="x", pady=(0, 18))
        chart_card = ctk.CTkFrame(middle, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
        chart_card.pack(side="left", fill="both", expand=True, padx=(0, 10))
        chart_head = ctk.CTkFrame(chart_card, fg_color="transparent")
        chart_head.pack(fill="x", padx=18, pady=(16, 4))
        self.label(chart_head, "Doanh thu", 18, "bold", TEXT).pack(side="left")
        self.label(chart_head, "30 ng?y qua", 12, "bold", MUTED).pack(side="right")
        legend = ctk.CTkFrame(chart_card, fg_color="transparent")
        legend.pack(fill="x", padx=18, pady=(0, 2))
        self.label(legend, "? Doanh thu th?c t?     -- D? b?o b?i AI", 12, "normal", MUTED).pack(anchor="w")
        chart = Canvas(chart_card, height=285, bg=CARD, highlightthickness=0)
        chart.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        self.draw_revenue_chart(chart)

        insight = ctk.CTkFrame(middle, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE, width=390)
        insight.pack(side="right", fill="both")
        insight.pack_propagate(False)
        insight_head = ctk.CTkFrame(insight, fg_color="transparent")
        insight_head.pack(fill="x", padx=16, pady=(16, 8))
        self.label(insight_head, "AI Insight", 18, "bold", TEXT).pack(side="left")
        self.label(insight_head, "Xem t?t c?", 12, "bold", PURPLE).pack(side="right")
        self.mini_insight(insight, "Doanh thu d? ki?n t?ng", "Doanh thu th?ng sau c? th? t?ng", money(max(data["revenue"] * 1.15, data["revenue"])), PURPLE)
        best_name = data["top_products"][0]["name"] if data["top_products"] else "Ch?a c? d? li?u"
        self.mini_insight(insight, "S?n ph?m b?n ch?y", best_name, "Top 1", GREEN)
        low_count = len(data["low_stock"])
        self.mini_insight(insight, "C?nh b?o t?n kho", f"{low_count} s?n ph?m s?p h?t h?ng", "Ki?m tra", ORANGE)

        lower = ctk.CTkFrame(self.content, fg_color="transparent")
        lower.pack(fill="x", pady=(0, 18))
        top_products = ctk.CTkFrame(lower, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
        top_products.pack(side="left", fill="both", expand=True, padx=(0, 10))
        top_header = ctk.CTkFrame(top_products, fg_color="transparent")
        top_header.pack(fill="x", padx=18, pady=(16, 10))
        self.label(top_header, "S?n ph?m b?n ch?y", 18, "bold", TEXT).pack(side="left")
        self.label(top_header, "Xem t?t c?", 12, "bold", PURPLE).pack(side="right")
        product_row = ctk.CTkFrame(top_products, fg_color="transparent")
        product_row.pack(fill="x", padx=12, pady=(0, 16))
        top_data = data["top_products"] or rows("SELECT name, 0 sold, 0 revenue, image_path FROM products WHERE status='active' LIMIT 4")
        for index, product in enumerate(top_data[:4], start=1):
            card = ctk.CTkFrame(product_row, fg_color="#ffffff", corner_radius=14, border_width=1, border_color=LINE)
            card.pack(side="left", fill="x", expand=True, padx=6)
            rank = ctk.CTkFrame(card, width=24, height=24, corner_radius=12, fg_color=PURPLE if index < 4 else DARK)
            rank.pack(anchor="w", padx=12, pady=(12, 4))
            rank.pack_propagate(False)
            self.label(rank, str(index), 11, "bold", "#ffffff").pack(expand=True)
            self.label(card, product["name"], 13, "bold", TEXT, wraplength=125, justify="left").pack(anchor="w", padx=12, pady=(4, 3))
            self.label(card, f"?? b?n: {product.get('sold', 0) or 0}", 11, "normal", MUTED).pack(anchor="w", padx=12)
            self.label(card, f"Doanh thu: {money(product.get('revenue', 0) or 0)}", 11, "normal", MUTED).pack(anchor="w", padx=12, pady=(0, 12))

        recent = ctk.CTkFrame(lower, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE, width=390)
        recent.pack(side="right", fill="both")
        recent.pack_propagate(False)
        recent_head = ctk.CTkFrame(recent, fg_color="transparent")
        recent_head.pack(fill="x", padx=16, pady=(16, 8))
        self.label(recent_head, "Ho?t ??ng g?n ??y", 18, "bold", TEXT).pack(side="left")
        self.label(recent_head, "Xem t?t c?", 12, "bold", PURPLE).pack(side="right")
        if not orders:
            self.label(recent, "Ch?a c? ho?t ??ng.", 13, "normal", MUTED).pack(anchor="w", padx=16, pady=8)
        for order in orders[:4]:
            row = ctk.CTkFrame(recent, fg_color="#ffffff", corner_radius=12)
            row.pack(fill="x", padx=16, pady=5)
            self.label(row, f"??n h?ng #{order['id']}", 13, "bold", TEXT).pack(anchor="w", padx=12, pady=(9, 1))
            self.label(row, f"{order['buyer_name']} - {money(order['total'])}", 12, "normal", GREEN).pack(anchor="w", padx=12, pady=(0, 9))

        bottom = ctk.CTkFrame(self.content, fg_color="transparent")
        bottom.pack(fill="x")
        assistant = ctk.CTkFrame(bottom, fg_color=PURPLE, corner_radius=16, height=112)
        assistant.pack(side="left", fill="x", expand=True, padx=(0, 10))
        assistant.pack_propagate(False)
        self.label(assistant, "AI Assistant", 20, "bold", "#ffffff").pack(anchor="w", padx=20, pady=(18, 2))
        self.label(assistant, "Tr? l? AI c?a b?n", 13, "normal", "#ede9fe").pack(anchor="w", padx=20)
        ctk.CTkButton(assistant, text="Chat ngay", width=110, height=36, fg_color="#ffffff", hover_color="#f3f4f6", text_color=PURPLE, command=self.show_ai_center).pack(anchor="e", padx=20, pady=(0, 14))

        suggestion = ctk.CTkFrame(bottom, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE, height=112)
        suggestion.pack(side="right", fill="x", expand=True)
        suggestion.pack_propagate(False)
        self.label(suggestion, "G?i ? nh?p h?ng", 16, "bold", TEXT).pack(anchor="w", padx=20, pady=(18, 2))
        self.label(suggestion, "AI ?? xu?t nh?p h?ng d?a tr?n d? li?u b?n h?ng", 13, "normal", MUTED).pack(anchor="w", padx=20)
        ctk.CTkButton(suggestion, text="Xem chi ti?t", width=110, height=34, fg_color="#ffffff", hover_color="#f3f4f6", text_color=PURPLE, border_width=1, border_color=LINE, command=self.show_reports).pack(anchor="e", padx=20, pady=(0, 14))

    def draw_revenue_chart(self, canvas):
        chart_rows = rows(
            """
            SELECT o.order_date, SUM(i.quantity*i.unit_price) revenue
            FROM orders o
            JOIN order_items i ON i.order_id=o.id
            WHERE o.status!='?? h?y'
            GROUP BY o.order_date
            ORDER BY o.order_date ASC
            LIMIT 14
            """
        )

        def redraw(_event=None):
            canvas.delete("all")
            w = max(canvas.winfo_width(), 520)
            h = max(canvas.winfo_height(), 270)
            left = 46
            right = 24
            top = 26
            bottom = 34
            for i in range(5):
                y = top + i * (h - top - bottom) / 4
                canvas.create_line(left, y, w - right, y, fill="#eef2f7")
                label = f"{100 - i * 25}M"
                canvas.create_text(left - 28, y, text=label, fill=MUTED, font=("Arial", 8))
            if not chart_rows:
                demo = [12, 24, 28, 25, 35, 31, 34, 43, 46, 50, 49, 60, 70, 82]
                labels = ["01/05", "05/05", "10/05", "15/05", "20/05", "25/05", "31/05"]
            else:
                max_rev = max(row["revenue"] for row in chart_rows) or 1
                demo = [row["revenue"] / max_rev * 90 for row in chart_rows]
                labels = [row["order_date"][-5:] for row in chart_rows]
            step = (w - left - right) / max(len(demo) - 1, 1)
            points = []
            forecast = []
            for index, value in enumerate(demo):
                x = left + index * step
                y = (h - bottom) - (value / 100) * (h - top - bottom)
                points.append((x, y))
                fy = max(top, y - 18 + (index % 3) * 5)
                forecast.append((x, fy))
            for first, second in zip(forecast, forecast[1:]):
                canvas.create_line(first[0], first[1], second[0], second[1], fill="#a78bfa", width=2, dash=(6, 4))
            for first, second in zip(points, points[1:]):
                canvas.create_line(first[0], first[1], second[0], second[1], fill=PURPLE, width=3)
            for x, y in points:
                canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=PURPLE, outline=PURPLE)
            for index, label in enumerate(labels):
                if len(labels) > 7 and index % 2:
                    continue
                x = left + index * step if len(labels) == len(demo) else left + index * (w - left - right) / max(len(labels) - 1, 1)
                canvas.create_text(x, h - 12, text=label, fill=MUTED, font=("Arial", 8))

        canvas.bind("<Configure>", redraw)
        redraw()

    def show_products(self):
        self.clear_content()
        self.page_title("Sản phẩm", "Thêm, sửa, xóa sản phẩm và quản lý ảnh mô tả.")
        body = ctk.CTkFrame(self.content, fg_color="transparent")
        body.pack(fill="both", expand=True)
        form = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE, width=390)
        form.pack(side="left", fill="y", padx=(0, 12))
        form.pack_propagate(False)
        listing = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        listing.pack(side="right", fill="both", expand=True)

        self.label(form, "Thông tin sản phẩm", 18, "bold").pack(anchor="w", padx=18, pady=(18, 8))
        name = ctk.CTkEntry(form, placeholder_text="Tên sản phẩm", height=38)
        category = ctk.CTkEntry(form, placeholder_text="Danh mục", height=38)
        price = ctk.CTkEntry(form, placeholder_text="Giá", height=38)
        stock = ctk.CTkEntry(form, placeholder_text="Tồn kho", height=38)
        reorder = ctk.CTkEntry(form, placeholder_text="Cảnh báo tồn kho", height=38)
        tags = ctk.CTkEntry(form, placeholder_text="Từ khóa tìm kiếm", height=38)
        for widget in [name, category, price, stock, reorder, tags]:
            widget.pack(fill="x", padx=18, pady=6)
        desc = ctk.CTkTextbox(form, height=105)
        desc.pack(fill="x", padx=18, pady=6)
        desc.insert("1.0", "Mô tả sản phẩm")

        image_label = self.label(form, "Chưa chọn ảnh", 12, "normal", MUTED, wraplength=320, justify="left")
        image_label.pack(anchor="w", padx=18, pady=(4, 6))

        def choose_image():
            path = filedialog.askopenfilename(
                title="Chọn ảnh sản phẩm",
                filetypes=[("Ảnh", "*.png;*.jpg;*.jpeg;*.webp"), ("Tất cả file", "*.*")],
            )
            if path:
                self.product_image_value.set(path)
                image_label.configure(text=path)

        ctk.CTkButton(form, text="Chọn ảnh mô tả", height=36, fg_color=DARK, hover_color="#334155", command=choose_image).pack(fill="x", padx=18, pady=6)

        def save_image_if_needed(source_path, product_id):
            if not source_path:
                return ""
            source = Path(source_path)
            if not source.exists():
                return source_path
            if source.parent == PRODUCT_IMAGE_DIR:
                return str(source)
            target = PRODUCT_IMAGE_DIR / f"product_{product_id}{source.suffix.lower()}"
            shutil.copy2(source, target)
            return str(target)

        def clear_form():
            self.selected_product_id = None
            for entry in [name, category, price, stock, reorder, tags]:
                entry.delete(0, "end")
            desc.delete("1.0", "end")
            desc.insert("1.0", "Mô tả sản phẩm")
            self.product_image_value.set("")
            image_label.configure(text="Chưa chọn ảnh")

        def refresh_list():
            for child in product_list.winfo_children():
                child.destroy()
            products = self.active_products()
            if not products:
                self.label(product_list, "Chưa có sản phẩm.", 14, "normal", MUTED).pack(anchor="w", pady=10)
                return
            for product in products:
                row = ctk.CTkFrame(product_list, fg_color="#f9fafb", corner_radius=14)
                row.pack(fill="x", pady=6)
                self.product_image_widget(row, product, size=(86, 68)).pack(side="left", padx=12, pady=10)
                info = ctk.CTkFrame(row, fg_color="transparent")
                info.pack(side="left", fill="x", expand=True, padx=10, pady=10)
                self.label(info, product["name"], 15, "bold").pack(anchor="w")
                self.label(info, f"{product['category']} | {money(product['price'])} | Tồn: {product['stock']}", 13, "normal", MUTED).pack(anchor="w", pady=(2, 0))
                actions = ctk.CTkFrame(row, fg_color="transparent")
                actions.pack(side="right", padx=12, pady=10)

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

                ctk.CTkButton(actions, text="Sửa", width=70, height=32, fg_color=BLUE, command=edit).pack(side="left", padx=3)
                ctk.CTkButton(actions, text="Xóa", width=70, height=32, fg_color=RED, hover_color="#b91c1c", command=delete).pack(side="left", padx=3)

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
                messagebox.showinfo("Thành công", "Đã lưu sản phẩm")
                clear_form()
                refresh_list()
            except Exception as exc:
                messagebox.showerror("Lỗi sản phẩm", str(exc))

        ctk.CTkButton(form, text="Lưu sản phẩm", height=42, fg_color=PURPLE, hover_color=PURPLE_DARK, command=save_product).pack(fill="x", padx=18, pady=(12, 6))
        ctk.CTkButton(form, text="Làm mới form", height=38, fg_color="#6b7280", command=clear_form).pack(fill="x", padx=18, pady=6)

        self.label(listing, "Danh sách sản phẩm", 18, "bold").pack(anchor="w", padx=18, pady=(18, 8))
        product_list = ctk.CTkScrollableFrame(listing, fg_color="transparent")
        product_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        refresh_list()

    def show_shop(self):
        self.clear_content()
        self.page_title("Mua hàng", "Tìm sản phẩm, thêm vào giỏ và đặt hàng.")
        top = ctk.CTkFrame(self.content, fg_color="transparent")
        top.pack(fill="x", pady=(0, 12))
        search = ctk.CTkEntry(top, placeholder_text="Tìm theo tên, danh mục, từ khóa...", height=40)
        search.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkButton(top, text=f"Giỏ hàng ({sum(item['quantity'] for item in self.cart.values())})", width=150, fg_color=DARK, hover_color="#334155", command=self.show_cart).pack(side="left")
        grid = ctk.CTkScrollableFrame(self.content, fg_color="transparent")
        grid.pack(fill="both", expand=True)

        def refresh_shop():
            for child in grid.winfo_children():
                child.destroy()
            keyword = normalize(search.get())
            products = []
            for product in self.active_products():
                haystack = normalize(f"{product['name']} {product['category']} {product['tags']} {product['description']}")
                if not keyword or keyword in haystack:
                    products.append(product)
            if not products:
                self.label(grid, "Không tìm thấy sản phẩm.", 14, "normal", MUTED).pack(anchor="w", pady=10)
                return
            for product in products:
                card = ctk.CTkFrame(grid, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
                card.pack(fill="x", pady=8)
                self.product_image_widget(card, product, size=(120, 96)).pack(side="left", padx=(16, 0), pady=14)
                info = ctk.CTkFrame(card, fg_color="transparent")
                info.pack(side="left", fill="x", expand=True, padx=18, pady=14)
                self.label(info, product["name"], 17, "bold").pack(anchor="w")
                self.label(info, f"{product['category']} | {money(product['price'])}", 14, "bold", BLUE).pack(anchor="w", pady=(3, 0))
                self.label(info, f"Tồn kho: {product['stock']}", 13, "normal", GREEN).pack(anchor="w", pady=(2, 0))
                self.label(info, product["description"], 13, "normal", MUTED, wraplength=700, justify="left").pack(anchor="w", pady=(5, 0))

                def add_to_cart(item=product):
                    if item["stock"] <= 0:
                        messagebox.showwarning("Hết hàng", "Sản phẩm này đã hết hàng")
                        return
                    cart_item = self.cart.setdefault(item["id"], {"product": item, "quantity": 0})
                    if cart_item["quantity"] + 1 > item["stock"]:
                        messagebox.showwarning("Vượt tồn kho", "Số lượng trong giỏ đã bằng tồn kho")
                        return
                    cart_item["quantity"] += 1
                    self.show_shop()

                ctk.CTkButton(card, text="Thêm vào giỏ", width=130, height=38, fg_color=PURPLE, hover_color=PURPLE_DARK, command=add_to_cart).pack(side="right", padx=18, pady=18)

        search.bind("<Return>", lambda _event: refresh_shop())
        refresh_shop()

    def show_cart(self):
        self.clear_content()
        self.page_title("Giỏ hàng", "Kiểm tra sản phẩm, chọn thanh toán và đặt hàng.")
        body = ctk.CTkFrame(self.content, fg_color="transparent")
        body.pack(fill="both", expand=True)
        left = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))
        right = ctk.CTkScrollableFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE, width=390)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        self.label(left, "Sản phẩm trong giỏ", 18, "bold").pack(anchor="w", padx=18, pady=(16, 8))
        cart_list = ctk.CTkScrollableFrame(left, fg_color="transparent")
        cart_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        total_label = self.label(left, "", 18, "bold", BLUE)
        total_label.pack(anchor="e", padx=18, pady=(0, 16))

        def refresh_cart():
            for child in cart_list.winfo_children():
                child.destroy()
            total = 0
            if not self.cart:
                self.label(cart_list, "Giỏ hàng đang trống.", 14, "normal", MUTED).pack(anchor="w", pady=10)
            for product_id, item in list(self.cart.items()):
                product = item["product"]
                quantity = item["quantity"]
                line_total = product["price"] * quantity
                total += line_total
                row = ctk.CTkFrame(cart_list, fg_color="#f9fafb", corner_radius=14)
                row.pack(fill="x", pady=6)
                info = ctk.CTkFrame(row, fg_color="transparent")
                info.pack(side="left", fill="x", expand=True, padx=14, pady=10)
                self.label(info, product["name"], 15, "bold").pack(anchor="w")
                self.label(info, f"{money(product['price'])} x {quantity} = {money(line_total)}", 13, "normal", MUTED).pack(anchor="w", pady=(2, 0))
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
                        messagebox.showwarning("Vượt tồn kho", "Không thể vượt quá tồn kho")
                        return
                    item_data["quantity"] += 1
                    refresh_cart()

                def remove(pid=product_id):
                    self.cart.pop(pid, None)
                    refresh_cart()

                ctk.CTkButton(actions, text="-", width=36, height=30, fg_color="#6b7280", command=dec).pack(side="left", padx=2)
                ctk.CTkButton(actions, text="+", width=36, height=30, fg_color=PURPLE, hover_color=PURPLE_DARK, command=inc).pack(side="left", padx=2)
                ctk.CTkButton(actions, text="Xóa", width=58, height=30, fg_color=RED, hover_color="#b91c1c", command=remove).pack(side="left", padx=2)
            total_label.configure(text=f"Tổng tiền: {money(total)}")

        self.label(right, "Thông tin đặt hàng", 18, "bold").pack(anchor="w", padx=18, pady=(16, 12))
        payment_var = ctk.StringVar(value="Tiền mặt")
        qr_box = ctk.CTkFrame(right, fg_color="#f8fafc", corner_radius=14)

        def render_payment_box(_choice=None):
            for child in qr_box.winfo_children():
                child.destroy()
            if payment_var.get() != "Chuyển khoản QR":
                self.label(qr_box, "Khách thanh toán tiền mặt khi nhận hàng.", 13, "normal", MUTED, wraplength=280, justify="left").pack(padx=14, pady=16)
                return
            self.label(qr_box, "Quét mã để thanh toán", 14, "bold").pack(anchor="w", padx=14, pady=(14, 8))
            qr_path = get_qr_image_path()
            if qr_path:
                try:
                    image = ctk.CTkImage(light_image=Image.open(qr_path), dark_image=Image.open(qr_path), size=(210, 280))
                    self.image_refs.append(image)
                    ctk.CTkLabel(qr_box, image=image, text="").pack(pady=(0, 10))
                except Exception:
                    self.label(qr_box, "Không đọc được ảnh QR.", 13, "bold", RED).pack(padx=14, pady=18)
            else:
                self.label(qr_box, "Chưa có ảnh QR. Người bán cần vào mục Thanh toán để thêm ảnh.", 13, "bold", RED, wraplength=280, justify="left").pack(padx=14, pady=18)
            self.label(qr_box, "MB Bank - 3335292301\nNGUYEN DANG THIEN NHAN", 13, "normal", MUTED, justify="left").pack(anchor="w", padx=14, pady=(0, 14))

        ctk.CTkOptionMenu(right, variable=payment_var, values=list(PAYMENTS), height=38, command=render_payment_box).pack(fill="x", padx=18, pady=8)
        qr_box.pack(fill="x", padx=18, pady=8)
        render_payment_box()

        address = ctk.CTkEntry(right, placeholder_text="Địa chỉ giao hàng", height=40)
        address.insert(0, self.user.get("address") or "")
        address.pack(fill="x", padx=18, pady=8)
        note = ctk.CTkTextbox(right, height=100)
        note.pack(fill="x", padx=18, pady=8)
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
                        product = conn.execute("SELECT * FROM products WHERE id=? AND status='active'", (product_id,)).fetchone()
                        if not product:
                            raise ValueError("Sản phẩm không tồn tại")
                        if product["stock"] < quantity:
                            raise ValueError(f"Không đủ tồn kho: {product['name']}")
                        checked.append((product, quantity))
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
                    for product, quantity in checked:
                        conn.execute(
                            "INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES(?,?,?,?)",
                            (order_id, product["id"], quantity, product["price"]),
                        )
                        conn.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product["id"]))
                self.cart = {}
                refresh_cart()
                if payment_var.get() == "Chuyển khoản QR":
                    messagebox.showinfo("Thành công", f"Đã tạo đơn hàng #{order_id}\nVui lòng chuyển khoản theo mã QR trước khi shop xác nhận.")
                else:
                    messagebox.showinfo("Thành công", f"Đã tạo đơn hàng #{order_id}\nBạn sẽ thanh toán tiền mặt khi nhận hàng.")
                self.show_orders()
            except Exception as exc:
                messagebox.showerror("Lỗi đặt hàng", str(exc))

        ctk.CTkButton(right, text="Đặt hàng", height=42, fg_color=PURPLE, hover_color=PURPLE_DARK, command=checkout).pack(fill="x", padx=18, pady=(14, 8))
        ctk.CTkButton(right, text="Tiếp tục mua", height=38, fg_color=DARK, hover_color="#334155", command=self.show_shop).pack(fill="x", padx=18, pady=8)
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
            self.label(card, f"Khách: {order['buyer_name']} | Thanh toán: {order['payment']}", 13, "normal", MUTED).pack(anchor="w", padx=16, pady=2)
            self.label(card, item_text, 13, "normal", MUTED, wraplength=950, justify="left").pack(anchor="w", padx=16, pady=2)
            self.label(card, f"Tổng tiền: {money(order['total'])}", 15, "bold", GREEN).pack(anchor="w", padx=16, pady=(2, 10))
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
                    lines.append(f"- {item['product_name']} x{item['quantity']} = {money(item['quantity'] * item['unit_price'])}")
                lines.append("")
                lines.append(f"Tổng tiền: {money(order_data['total'])}")
                lines.append(f"Ghi chú: {order_data.get('note') or ''}")
                messagebox.showinfo("Chi tiết đơn hàng", "\n".join(lines))

            ctk.CTkButton(actions, text="Chi tiết", width=90, height=34, fg_color=DARK, hover_color="#334155", command=detail).pack(side="left", padx=(0, 8))
            if self.user["role"] == "seller":
                status_var = ctk.StringVar(value=order["status"])
                ctk.CTkOptionMenu(actions, variable=status_var, values=list(ORDER_STATUSES), width=150, height=34).pack(side="left", padx=(0, 8))

                def update_status(order_data=order, var=status_var):
                    new_status = var.get()
                    try:
                        with connect() as conn:
                            old = conn.execute("SELECT status FROM orders WHERE id=?", (order_data["id"],)).fetchone()
                            items = conn.execute("SELECT product_id, quantity FROM order_items WHERE order_id=?", (order_data["id"],)).fetchall()
                            if old["status"] != "Đã hủy" and new_status == "Đã hủy":
                                for item in items:
                                    conn.execute("UPDATE products SET stock=stock+? WHERE id=?", (item["quantity"], item["product_id"]))
                            elif old["status"] == "Đã hủy" and new_status != "Đã hủy":
                                for item in items:
                                    product = conn.execute("SELECT stock FROM products WHERE id=?", (item["product_id"],)).fetchone()
                                    if not product or product["stock"] < item["quantity"]:
                                        raise ValueError("Không đủ tồn kho để mở lại đơn hàng")
                                for item in items:
                                    conn.execute("UPDATE products SET stock=stock-? WHERE id=?", (item["quantity"], item["product_id"]))
                            conn.execute("UPDATE orders SET status=? WHERE id=?", (new_status, order_data["id"]))
                        messagebox.showinfo("Thành công", "Đã cập nhật đơn hàng")
                        self.show_orders()
                    except Exception as exc:
                        messagebox.showerror("Lỗi", str(exc))

                ctk.CTkButton(actions, text="Cập nhật", width=100, height=34, fg_color=PURPLE, hover_color=PURPLE_DARK, command=update_status).pack(side="left")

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
            self.label(card, f"{customer['email']} | {customer['phone']} | {customer['address']} | Đơn hàng: {order_count}", 13, "normal", MUTED).pack(anchor="w", padx=16, pady=(3, 12))

    def show_reviews(self):
        self.clear_content()
        self.page_title("Đánh giá", "Khách hàng có thể đánh giá sản phẩm.")
        wrap = ctk.CTkFrame(self.content, fg_color="transparent")
        wrap.pack(fill="both", expand=True)
        if self.user["role"] == "buyer":
            form = ctk.CTkFrame(wrap, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
            form.pack(fill="x", pady=(0, 12))
            self.label(form, "Viết đánh giá", 18, "bold").pack(anchor="w", padx=18, pady=(16, 8))
            products = self.active_products()
            names = [p["name"] for p in products] or ["Chưa có sản phẩm"]
            product_var = ctk.StringVar(value=names[0])
            rating_var = ctk.StringVar(value="5")
            ctk.CTkOptionMenu(form, variable=product_var, values=names, height=38).pack(fill="x", padx=18, pady=6)
            ctk.CTkOptionMenu(form, variable=rating_var, values=["1", "2", "3", "4", "5"], height=38).pack(fill="x", padx=18, pady=6)
            content = ctk.CTkTextbox(form, height=90)
            content.pack(fill="x", padx=18, pady=6)
            content.insert("1.0", "Nhận xét của bạn")

            def submit_review():
                try:
                    product = next((p for p in products if p["name"] == product_var.get()), None)
                    if not product:
                        raise ValueError("Chưa có sản phẩm để đánh giá")
                    text = required(content.get("1.0", "end"), "Nội dung đánh giá", 3, 500)
                    with connect() as conn:
                        conn.execute(
                            "INSERT INTO reviews(product_id,buyer_id,rating,content,created_at) VALUES(?,?,?,?,?)",
                            (product["id"], self.user["id"], int(rating_var.get()), text, now_text()),
                        )
                    messagebox.showinfo("Thành công", "Đã gửi đánh giá")
                    self.show_reviews()
                except Exception as exc:
                    messagebox.showerror("Lỗi đánh giá", str(exc))

            ctk.CTkButton(form, text="Gửi đánh giá", height=40, fg_color=PURPLE, hover_color=PURPLE_DARK, command=submit_review).pack(fill="x", padx=18, pady=(8, 16))

        list_frame = ctk.CTkScrollableFrame(wrap, fg_color="transparent")
        list_frame.pack(fill="both", expand=True)
        review_rows = rows(
            """
            SELECT r.*, p.name product_name, u.full_name buyer_name
            FROM reviews r
            JOIN products p ON p.id=r.product_id
            JOIN users u ON u.id=r.buyer_id
            ORDER BY r.id DESC
            """
        )
        if not review_rows:
            self.label(list_frame, "Chưa có đánh giá.", 14, "normal", MUTED).pack(anchor="w", pady=10)
            return
        for review in review_rows:
            card = ctk.CTkFrame(list_frame, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
            card.pack(fill="x", pady=7)
            self.label(card, f"{review['product_name']} - {review['rating']}/5 sao", 16, "bold").pack(anchor="w", padx=16, pady=(12, 0))
            self.label(card, f"{review['buyer_name']} | {review['created_at']}", 12, "normal", MUTED).pack(anchor="w", padx=16, pady=(2, 0))
            self.label(card, review["content"], 13, "normal", TEXT, wraplength=980, justify="left").pack(anchor="w", padx=16, pady=(5, 12))

    def show_payment_settings(self):
        self.clear_content()
        self.page_title("Cài đặt thanh toán", "Người bán có thể thay đổi ảnh QR chuyển khoản cho khách hàng.")
        card = ctk.CTkFrame(self.content, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        card.pack(fill="x")
        self.label(card, "Ảnh QR thanh toán", 20, "bold").pack(anchor="w", padx=22, pady=(20, 6))
        self.label(card, "Chọn ảnh QR ngân hàng của shop. Khách chọn thanh toán QR sẽ thấy ảnh này.", 14, "normal", MUTED).pack(anchor="w", padx=22, pady=(0, 16))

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
                    image = ctk.CTkImage(light_image=Image.open(qr_path), dark_image=Image.open(qr_path), size=(220, 280))
                    self.image_refs.append(image)
                    ctk.CTkLabel(qr_preview, image=image, text="").pack()
                except Exception:
                    self.label(qr_preview, "Không đọc được ảnh QR", 14, "bold", RED).pack(padx=20, pady=80)
            else:
                self.label(qr_preview, "Chưa có ảnh QR", 15, "bold", RED).pack(padx=30, pady=90)
            current_text = str(qr_path) if qr_path else "Chưa chọn ảnh"
            self.label(info, "QR hiện tại", 16, "bold").pack(anchor="w")
            self.label(info, current_text, 13, "normal", MUTED, wraplength=620, justify="left").pack(anchor="w", pady=(6, 16))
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
                set_setting("qr_image_path", str(target))
                messagebox.showinfo("Thành công", "Đã cập nhật ảnh QR thanh toán")
                render_preview()
            except Exception as exc:
                messagebox.showerror("Lỗi", f"Không thể lưu ảnh QR: {exc}")

        ctk.CTkButton(card, text="Chọn ảnh QR mới", height=42, fg_color=PURPLE, hover_color=PURPLE_DARK, command=choose_qr).pack(fill="x", padx=22, pady=(0, 12))
        ctk.CTkButton(card, text="Quay lại tổng quan", height=40, fg_color=DARK, hover_color="#334155", command=self.show_dashboard).pack(fill="x", padx=22, pady=(0, 22))
        render_preview()

    def show_ai_center(self, default_query=None):
        self.clear_content()
        self.page_title("AI Assistant", "Gợi ý sản phẩm và nội dung bán hàng cơ bản.")
        body = ctk.CTkFrame(self.content, fg_color="transparent")
        body.pack(fill="both", expand=True)
        left = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        right = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE, width=390)
        right.pack(side="right", fill="both")
        right.pack_propagate(False)
        self.label(left, "Tư vấn tìm sản phẩm", 18, "bold").pack(anchor="w", padx=18, pady=(16, 8))
        query = ctk.CTkTextbox(left, height=120)
        query.pack(fill="x", padx=18, pady=8)
        query.insert("1.0", default_query or "Tôi cần laptop học tập giá khoảng 15 triệu")
        result = ctk.CTkTextbox(left, height=260)
        result.pack(fill="both", expand=True, padx=18, pady=(8, 18))

        def suggest():
            text = normalize(query.get("1.0", "end"))
            candidates = []
            for product in self.active_products():
                haystack = normalize(f"{product['name']} {product['category']} {product['tags']} {product['description']}")
                score = sum(1 for word in text.split() if word in haystack)
                if score:
                    candidates.append((score, product))
            candidates.sort(key=lambda item: item[0], reverse=True)
            result.delete("1.0", "end")
            if not candidates:
                result.insert("1.0", "Chưa tìm thấy sản phẩm phù hợp. Hãy thử nhập tên danh mục hoặc nhu cầu rõ hơn.")
                return
            lines = ["Gợi ý sản phẩm phù hợp:\n"]
            for _, product in candidates[:5]:
                lines.append(f"- {product['name']} | {money(product['price'])} | Tồn: {product['stock']}")
                lines.append(f"  Lý do: {product['description']}\n")
            result.insert("1.0", "\n".join(lines))

        ctk.CTkButton(left, text="Tìm gợi ý", height=40, fg_color=PURPLE, hover_color=PURPLE_DARK, command=suggest).pack(fill="x", padx=18, pady=(0, 18))

        self.label(right, "Sinh nội dung bán hàng", 18, "bold").pack(anchor="w", padx=18, pady=(16, 8))
        product_names = [p["name"] for p in self.active_products()] or ["Chưa có sản phẩm"]
        product_var = ctk.StringVar(value=product_names[0])
        ctk.CTkOptionMenu(right, variable=product_var, values=product_names, height=38).pack(fill="x", padx=18, pady=8)
        content = ctk.CTkTextbox(right, height=360)
        content.pack(fill="both", expand=True, padx=18, pady=8)

        def generate():
            product = one("SELECT * FROM products WHERE name=?", (product_var.get(),))
            content.delete("1.0", "end")
            if not product:
                content.insert("1.0", "Chưa có sản phẩm để sinh nội dung.")
                return
            content.insert(
                "1.0",
                f"{product['name']}\n\n"
                f"Giá chỉ {money(product['price'])}. {product['description']}\n\n"
                f"Phù hợp cho khách đang tìm sản phẩm thuộc danh mục {product['category']}. "
                f"Số lượng còn lại: {product['stock']} sản phẩm. Đặt hàng ngay tại AIShop.",
            )

        ctk.CTkButton(right, text="Sinh nội dung", height=40, fg_color=DARK, hover_color="#334155", command=generate).pack(fill="x", padx=18, pady=(0, 18))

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
        left = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        right = ctk.CTkFrame(body, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE, width=420)
        right.pack(side="right", fill="both")
        right.pack_propagate(False)

        self.label(left, "Đơn hàng gần đây", 18, "bold").pack(anchor="w", padx=18, pady=(16, 8))
        order_list = ctk.CTkScrollableFrame(left, fg_color="transparent")
        order_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        if not orders:
            self.label(order_list, "Chưa có đơn hàng.", 13, "normal", MUTED).pack(anchor="w", pady=10)
        for order in orders[:10]:
            row = ctk.CTkFrame(order_list, fg_color="#f9fafb", corner_radius=14)
            row.pack(fill="x", pady=6)
            self.label(row, f"Đơn #{order['id']} - {order['buyer_name']}", 14, "bold").pack(anchor="w", padx=14, pady=(10, 0))
            color = GREEN if order["status"] != "Đã hủy" else RED
            self.label(row, f"{order['order_date']} | {order['status']} | {money(order['total'])}", 12, "normal", color).pack(anchor="w", padx=14, pady=(2, 10))

        self.label(right, "Doanh thu theo danh mục", 18, "bold").pack(anchor="w", padx=18, pady=(16, 8))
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
        chart = Canvas(right, height=230, bg=CARD, highlightthickness=0)
        chart.pack(fill="x", padx=18, pady=(0, 12))
        self.draw_category_chart(chart, category_rows)

        bottom = ctk.CTkFrame(self.content, fg_color="transparent")
        bottom.pack(fill="x", pady=(18, 0))

        def export_orders():
            path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")], title="Lưu báo cáo đơn hàng")
            if not path:
                return
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(["ID", "Ngày", "Khách", "Tổng tiền", "Trạng thái", "Thanh toán", "Địa chỉ"])
                for order in orders:
                    writer.writerow([order["id"], order["order_date"], order["buyer_name"], order["total"], order["status"], order["payment"], order["shipping_address"]])
            messagebox.showinfo("Thành công", "Đã xuất báo cáo đơn hàng")

        def export_products():
            path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")], title="Lưu báo cáo sản phẩm")
            if not path:
                return
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(["ID", "Tên", "Danh mục", "Giá", "Tồn kho", "Cảnh báo", "Ảnh", "Tags", "Mô tả"])
                for product in products:
                    writer.writerow([product["id"], product["name"], product["category"], product["price"], product["stock"], product["reorder_level"], product.get("image_path") or "", product["tags"], product["description"]])
            messagebox.showinfo("Thành công", "Đã xuất báo cáo sản phẩm")

        ctk.CTkButton(bottom, text="Xuất báo cáo đơn hàng CSV", height=42, fg_color=PURPLE, hover_color=PURPLE_DARK, command=export_orders).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(bottom, text="Xuất báo cáo sản phẩm CSV", height=42, fg_color=DARK, hover_color="#334155", command=export_products).pack(side="left", fill="x", expand=True, padx=(8, 0))

    def draw_category_chart(self, canvas, data):
        def redraw(_event=None):
            canvas.delete("all")
            w = max(canvas.winfo_width(), 320)
            h = max(canvas.winfo_height(), 220)
            if not data:
                canvas.create_text(w / 2, h / 2, text="Chưa có dữ liệu danh mục", fill=MUTED)
                return
            max_value = max(row["revenue"] for row in data) or 1
            y = 24
            colors = [PURPLE, BLUE, GREEN, ORANGE, RED]
            for index, row in enumerate(data[:5]):
                label = row["category"]
                revenue = row["revenue"]
                width = int((w - 130) * revenue / max_value)
                color = colors[index % len(colors)]
                canvas.create_text(10, y + 10, text=label[:14], anchor="w", fill=TEXT, font=("Arial", 9, "bold"))
                canvas.create_rectangle(110, y, 110 + width, y + 22, fill=color, outline=color)
                canvas.create_text(115 + width, y + 11, text=money(revenue), anchor="w", fill=MUTED, font=("Arial", 9))
                y += 38

        canvas.bind("<Configure>", redraw)
        redraw()


if __name__ == "__main__":
    app = AIShopV5()
    app.mainloop()
