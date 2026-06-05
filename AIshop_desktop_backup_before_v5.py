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