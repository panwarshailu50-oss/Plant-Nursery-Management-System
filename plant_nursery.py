#!/usr/bin/env python3
"""
GreenLeaf Plant Nursery Management System  (single file)
=========================================================
Run:  python plant_nursery.py          (needs only Python 3.8+ — Tkinter & SQLite are built in)

Demo logins (created automatically on first run):
    Admin    ->  admin     / admin123    (everything + user management)
    Manager  ->  manager1  / manager123  (everything except user management)
    Cashier  ->  cashier1  / cashier123  (dashboard, customers, billing only)

Layers inside this file (top to bottom):
    1. Settings & theme        4. Reusable UI helpers
    2. Database layer (SQLite) 5. Pages (one class per screen)
    3. Business logic          6. App window + login
"""
import csv
import hashlib
import os
import secrets
import sqlite3
import sys
import tkinter as tk
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from functools import wraps
from tkinter import filedialog, messagebox, simpledialog, ttk

# ════════════════════════════════════════════════════════════════════════════
# 1. SETTINGS & THEME
# ════════════════════════════════════════════════════════════════════════════
APP_NAME = "GreenLeaf Nursery"
APP_TITLE = "GreenLeaf Nursery Management System"
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nursery.db")
CURRENCY = "₹"
DEFAULT_GST = 5
SEED_DEMO_DATA = True          # set False if you want an empty database on first run

FAM = "Segoe UI" if sys.platform.startswith("win") else "Helvetica"
FONT = (FAM, 10)
FONT_B = (FAM, 10, "bold")

C = dict(primary="#1f6f43", dark="#164f30", accent="#2e8b57", bg="#f3f8f4",
         card="#ffffff", text="#22312a", muted="#6b7c72", danger="#b23b3b",
         warn="#c77d0a", line="#dbe7de", side="#17402a", side_hover="#21573a",
         blue="#2f6f9f", gold="#8a6d1f")

ROLES = ("Admin", "Manager", "Cashier")
SUNLIGHT = ("Full Sun", "Partial Shade", "Low Light")
WATERING = ("Daily", "Every 2 days", "Twice a week", "Weekly", "Fortnightly")
CARE_TYPES = ("Watering", "Fertilizing", "Pruning", "Repotting", "Pest Control")
PAYMENTS = ("Cash", "UPI", "Card", "Bank Transfer")


# ════════════════════════════════════════════════════════════════════════════
# 2. DATABASE LAYER
# ════════════════════════════════════════════════════════════════════════════
def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c


def query(sql, params=(), one=False):
    """SELECT helper -> list of dicts (or a single dict / None when one=True)."""
    with closing(conn()) as c:
        rows = [dict(r) for r in c.execute(sql, params).fetchall()]
    return (rows[0] if rows else None) if one else rows


def execute(sql, params=()):
    """INSERT / UPDATE / DELETE helper -> returns last inserted id."""
    with closing(conn()) as c:
        cur = c.execute(sql, params)
        c.commit()
        return cur.lastrowid


@contextmanager
def tx():
    """Transaction: everything inside saves together, or nothing saves."""
    c = conn()
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def today():
    return datetime.now().strftime("%Y-%m-%d")


def add_days(date_text, days):
    return (datetime.strptime(date_text, "%Y-%m-%d") + timedelta(days=days)).strftime("%Y-%m-%d")


def hash_pw(password, salt=None):
    salt = salt or secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return f"{salt}${digest}"


def check_pw(password, stored):
    salt = stored.split("$")[0]
    return secrets.compare_digest(hash_pw(password, salt), stored)


SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('Admin','Manager','Cashier')));
CREATE TABLE IF NOT EXISTS categories(
    category_id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS plants(
    plant_id INTEGER PRIMARY KEY AUTOINCREMENT,
    plant_name TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(category_id),
    cost_price REAL NOT NULL DEFAULT 0,
    selling_price REAL NOT NULL,
    stock_quantity INTEGER NOT NULL DEFAULT 0,
    minimum_stock INTEGER NOT NULL DEFAULT 5,
    sunlight TEXT, water_frequency TEXT, description TEXT);
CREATE TABLE IF NOT EXISTS suppliers(
    supplier_id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_name TEXT NOT NULL, phone TEXT, address TEXT);
CREATE TABLE IF NOT EXISTS purchases(
    purchase_id INTEGER PRIMARY KEY AUTOINCREMENT,
    plant_id INTEGER NOT NULL REFERENCES plants(plant_id),
    supplier_id INTEGER NOT NULL REFERENCES suppliers(supplier_id),
    quantity INTEGER NOT NULL, unit_cost REAL NOT NULL, purchase_date TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS customers(
    customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, phone TEXT UNIQUE NOT NULL, email TEXT, address TEXT,
    loyalty_points INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS orders(
    order_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    order_date TEXT NOT NULL, subtotal REAL NOT NULL, discount REAL NOT NULL DEFAULT 0,
    tax_amount REAL NOT NULL DEFAULT 0, net_amount REAL NOT NULL,
    payment_method TEXT NOT NULL, created_by INTEGER REFERENCES users(user_id));
CREATE TABLE IF NOT EXISTS order_items(
    item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    plant_id INTEGER NOT NULL REFERENCES plants(plant_id),
    quantity INTEGER NOT NULL, unit_price REAL NOT NULL, subtotal REAL NOT NULL);
CREATE TABLE IF NOT EXISTS care_schedules(
    care_id INTEGER PRIMARY KEY AUTOINCREMENT,
    plant_id INTEGER NOT NULL REFERENCES plants(plant_id),
    care_type TEXT NOT NULL, frequency_days INTEGER NOT NULL,
    last_done_date TEXT, next_due_date TEXT NOT NULL, notes TEXT);
CREATE TABLE IF NOT EXISTS care_logs(
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    care_id INTEGER NOT NULL REFERENCES care_schedules(care_id) ON DELETE CASCADE,
    completed_date TEXT NOT NULL, done_by TEXT);
"""


def init_db():
    with closing(conn()) as c:
        c.executescript(SCHEMA)
        fresh = c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        if fresh:
            for u in (("admin", "admin123", "System Administrator", "Admin"),
                      ("manager1", "manager123", "Store Manager", "Manager"),
                      ("cashier1", "cashier123", "Billing Cashier", "Cashier")):
                c.execute("INSERT INTO users(username,password_hash,full_name,role) VALUES(?,?,?,?)",
                          (u[0], hash_pw(u[1]), u[2], u[3]))
        if c.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
            for n in ("Indoor Plants", "Outdoor Plants", "Flowering Plants", "Succulents", "Medicinal Plants"):
                c.execute("INSERT INTO categories(category_name) VALUES(?)", (n,))
        if fresh and SEED_DEMO_DATA:
            seed_demo(c)
        c.commit()


def seed_demo(c):
    plants = [("Money Plant", 1, 40, 120, 35, 8, "Low Light", "Weekly"),
              ("Snake Plant", 1, 90, 250, 20, 5, "Low Light", "Fortnightly"),
              ("Areca Palm", 1, 150, 380, 12, 5, "Partial Shade", "Twice a week"),
              ("Bougainvillea", 2, 80, 220, 10, 4, "Full Sun", "Twice a week"),
              ("Red Rose", 3, 60, 180, 25, 6, "Full Sun", "Every 2 days"),
              ("Hibiscus", 3, 55, 160, 4, 6, "Full Sun", "Daily"),
              ("Jade Plant", 4, 70, 200, 18, 5, "Full Sun", "Fortnightly"),
              ("Aloe Vera", 5, 35, 110, 30, 8, "Full Sun", "Weekly"),
              ("Tulsi (Holy Basil)", 5, 20, 60, 3, 10, "Full Sun", "Daily")]
    for p in plants:
        c.execute("""INSERT INTO plants(plant_name,category_id,cost_price,selling_price,stock_quantity,
                     minimum_stock,sunlight,water_frequency,description) VALUES(?,?,?,?,?,?,?,?,'')""", p)
    c.executemany("INSERT INTO suppliers(supplier_name,phone,address) VALUES(?,?,?)",
                  [("Green Valley Farms", "9876500001", "Main Market Road"),
                   ("Himalayan Saplings", "9876500002", "Nursery Lane")])
    c.executemany("INSERT INTO customers(name,phone,email,address) VALUES(?,?,?,?)",
                  [("Aarav Sharma", "9000000001", "aarav@example.com", "12 Park Street"),
                   ("Priya Singh", "9000000002", "priya@example.com", "45 Lake View"),
                   ("Rohan Verma", "9000000003", "rohan@example.com", "7 Garden Colony")])
    price = {i + 1: p[3] for i, p in enumerate(plants)}
    demo_orders = [(6, 1, [(1, 2), (2, 1)], "UPI"), (5, 2, [(5, 3)], "Cash"),
                   (4, 3, [(8, 4), (7, 2)], "Card"), (3, 1, [(3, 2)], "Cash"),
                   (2, 2, [(4, 1), (6, 2)], "UPI"), (1, 3, [(1, 5), (8, 2)], "Cash"),
                   (0, 1, [(2, 2), (5, 2)], "UPI")]
    for days_ago, cust, items, method in demo_orders:
        sub = sum(price[p] * q for p, q in items)
        tax = round(sub * DEFAULT_GST / 100, 2)
        oid = c.execute("""INSERT INTO orders(customer_id,order_date,subtotal,discount,tax_amount,net_amount,
                           payment_method,created_by) VALUES(?,?,?,?,?,?,?,1)""",
                        (cust, add_days(today(), -days_ago), sub, 0, tax, sub + tax, method)).lastrowid
        for p, q in items:
            c.execute("INSERT INTO order_items(order_id,plant_id,quantity,unit_price,subtotal) VALUES(?,?,?,?,?)",
                      (oid, p, q, price[p], price[p] * q))
    c.executemany("INSERT INTO purchases(plant_id,supplier_id,quantity,unit_cost,purchase_date) VALUES(?,?,?,?,?)",
                  [(1, 1, 40, 40, add_days(today(), -10)), (8, 2, 30, 35, add_days(today(), -8))])
    for plant, kind, freq, done_ago in ((1, "Watering", 7, 7), (2, "Fertilizing", 30, 12),
                                        (6, "Pruning", 14, 20), (5, "Watering", 2, 1)):
        last = add_days(today(), -done_ago)
        c.execute("""INSERT INTO care_schedules(plant_id,care_type,frequency_days,last_done_date,next_due_date,notes)
                     VALUES(?,?,?,?,?,'')""", (plant, kind, freq, last, add_days(last, freq)))


# ════════════════════════════════════════════════════════════════════════════
# 3. BUSINESS LOGIC
# ════════════════════════════════════════════════════════════════════════════
def to_float(value, label, minimum=0.0):
    try:
        n = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a number.")
    if n < minimum:
        raise ValueError(f"{label} cannot be less than {minimum:g}.")
    return n


def to_int(value, label, minimum=0):
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a whole number.")
    if n < minimum:
        raise ValueError(f"{label} cannot be less than {minimum}.")
    return n


def to_date(value, label):
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return value
    except ValueError:
        raise ValueError(f"{label} must be a date like {today()}.")


def money(v):
    return f"{CURRENCY}{v:,.2f}"


def options(rows, id_key, name_key):
    return [f"{r[id_key]} - {r[name_key]}" for r in rows]


def picked_id(text, label):
    if not text:
        raise ValueError(f"Please select a {label}.")
    return int(text.split(" - ")[0])


def friendly(err):
    msg = str(err)
    if "UNIQUE" in msg:
        if "phone" in msg:
            return "That phone number already exists."
        if "username" in msg:
            return "That username already exists."
        return "That record already exists."
    if "FOREIGN KEY" in msg:
        return "This record is used elsewhere (orders, stock, etc.) so it can't be deleted."
    return msg


def safe(fn):
    """Decorator: turns exceptions into friendly message boxes instead of crashes."""
    @wraps(fn)
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except ValueError as e:
            messagebox.showwarning("Please check", str(e))
        except sqlite3.Error as e:
            messagebox.showerror("Database error", friendly(e))
        except Exception as e:
            messagebox.showerror("Error", str(e))
    return wrapper


def create_order(customer_id, cart, discount, gst, method, user_id):
    """Saves the order, its items, reduces stock and adds loyalty points — all or nothing."""
    if not cart:
        raise ValueError("Add at least one plant to the cart.")
    with tx() as c:
        subtotal = 0.0
        priced = []
        for it in cart:
            p = c.execute("SELECT plant_name, selling_price, stock_quantity FROM plants WHERE plant_id=?",
                          (it["plant_id"],)).fetchone()
            if p is None:
                raise ValueError("A plant in the cart no longer exists.")
            if it["qty"] > p["stock_quantity"]:
                raise ValueError(f"Only {p['stock_quantity']} of {p['plant_name']} in stock.")
            priced.append((it["plant_id"], it["qty"], p["selling_price"]))
            subtotal += p["selling_price"] * it["qty"]
        if discount > subtotal:
            raise ValueError("Discount cannot exceed the subtotal.")
        tax = round((subtotal - discount) * gst / 100, 2)
        net = round(subtotal - discount + tax, 2)
        oid = c.execute("""INSERT INTO orders(customer_id,order_date,subtotal,discount,tax_amount,net_amount,
                           payment_method,created_by) VALUES(?,?,?,?,?,?,?,?)""",
                        (customer_id, today(), subtotal, discount, tax, net, method, user_id)).lastrowid
        for plant_id, qty, unit in priced:
            c.execute("INSERT INTO order_items(order_id,plant_id,quantity,unit_price,subtotal) VALUES(?,?,?,?,?)",
                      (oid, plant_id, qty, unit, unit * qty))
            c.execute("UPDATE plants SET stock_quantity = stock_quantity - ? WHERE plant_id=?", (qty, plant_id))
        c.execute("UPDATE customers SET loyalty_points = loyalty_points + ? WHERE customer_id=?",
                  (int(net // 100), customer_id))
    return oid, net


def receipt_text(order_id):
    o = query("""SELECT o.*, c.name AS cname, c.phone, u.full_name AS cashier FROM orders o
                 JOIN customers c ON c.customer_id=o.customer_id
                 LEFT JOIN users u ON u.user_id=o.created_by WHERE o.order_id=?""", (order_id,), one=True)
    items = query("""SELECT p.plant_name, oi.quantity, oi.unit_price, oi.subtotal FROM order_items oi
                     JOIN plants p ON p.plant_id=oi.plant_id WHERE oi.order_id=?""", (order_id,))
    W = 44
    L = ["=" * W, APP_NAME.upper().center(W), "TAX INVOICE".center(W), "=" * W,
         f"Bill No  : {o['order_id']:05d}", f"Date     : {o['order_date']}",
         f"Customer : {o['cname']} ({o['phone']})", f"Cashier  : {o['cashier'] or '-'}",
         f"Payment  : {o['payment_method']}", "-" * W,
         f"{'Item':<20}{'Qty':>4}{'Price':>9}{'Total':>11}", "-" * W]
    for i in items:
        L.append(f"{i['plant_name'][:19]:<20}{i['quantity']:>4}{i['unit_price']:>9.2f}{i['subtotal']:>11.2f}")
    L.append("-" * W)
    L.append(f"{'Subtotal':<30}{o['subtotal']:>14.2f}")
    if o["discount"] > 0:
        L.append(f"{'Discount':<30}{-o['discount']:>14.2f}")
    L.append(f"{'GST / Tax':<30}{o['tax_amount']:>14.2f}")
    L += ["=" * W, f"{'NET PAYABLE (' + CURRENCY + ')':<30}{o['net_amount']:>14.2f}", "=" * W,
          "Thank you for shopping with us!".center(W), "Happy Gardening!".center(W)]
    return "\n".join(L)


# ════════════════════════════════════════════════════════════════════════════
# 4. REUSABLE UI HELPERS
# ════════════════════════════════════════════════════════════════════════════
def setup_style(root):
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=C["bg"], foreground=C["text"], font=FONT)
    s.configure("TFrame", background=C["bg"])
    s.configure("TLabel", background=C["bg"], foreground=C["text"])
    s.configure("Title.TLabel", font=(FAM, 20, "bold"), foreground=C["primary"])
    s.configure("Muted.TLabel", foreground=C["muted"], font=(FAM, 9))
    s.configure("Big.TLabel", font=(FAM, 12, "bold"), foreground=C["primary"])
    s.configure("TLabelframe", background=C["bg"], bordercolor=C["line"])
    s.configure("TLabelframe.Label", background=C["bg"], foreground=C["primary"], font=FONT_B)
    s.configure("TEntry", padding=5, fieldbackground="white", bordercolor=C["line"])
    s.configure("TCombobox", padding=5, fieldbackground="white", bordercolor=C["line"])
    s.configure("TButton", padding=(14, 7), font=FONT_B, background="#e4efe7", foreground=C["primary"],
                bordercolor=C["line"], borderwidth=1)
    s.map("TButton", background=[("active", "#d3e6d9")])
    s.configure("Accent.TButton", background=C["primary"], foreground="white", bordercolor=C["primary"])
    s.map("Accent.TButton", background=[("active", C["dark"])])
    s.configure("Danger.TButton", background=C["danger"], foreground="white", bordercolor=C["danger"])
    s.map("Danger.TButton", background=[("active", "#8f2c2c")])
    s.configure("Treeview", rowheight=28, background="white", fieldbackground="white",
                bordercolor=C["line"], font=FONT)
    s.configure("Treeview.Heading", background=C["primary"], foreground="white", font=FONT_B, padding=6)
    s.map("Treeview.Heading", background=[("active", C["dark"])])
    s.map("Treeview", background=[("selected", C["accent"])], foreground=[("selected", "white")])
    s.configure("TNotebook", background=C["bg"], borderwidth=0)
    s.configure("TNotebook.Tab", padding=(18, 8), font=FONT_B, background="#e4efe7", foreground=C["primary"])
    s.map("TNotebook.Tab", background=[("selected", "white")])


def make_table(parent, cols, widths, height=10):
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=cols, show="headings", height=height)
    sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    for col, w in zip(cols, widths):
        tree.heading(col, text=col)
        tree.column(col, width=w, anchor="center")
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    tree.tag_configure("odd", background="#f4f9f5")
    tree.tag_configure("bad", foreground=C["danger"])
    tree.tag_configure("warn", foreground=C["warn"])
    return frame, tree


def fill(tree, rows, tagger=None):
    tree.delete(*tree.get_children())
    for i, row in enumerate(rows):
        tags = ["odd"] if i % 2 else []
        if tagger and tagger(row):
            tags.append(tagger(row))
        tree.insert("", "end", values=row, tags=tags)


def selected_id(tree):
    sel = tree.selection()
    return tree.item(sel[0])["values"][0] if sel else None


def stat_card(parent, title, value, color):
    f = tk.Frame(parent, bg="white", highlightthickness=1, highlightbackground=C["line"])
    tk.Frame(f, bg=color, height=4).pack(fill="x")
    tk.Label(f, text=title, bg="white", fg=C["muted"], font=FONT).pack(anchor="w", padx=14, pady=(10, 0))
    tk.Label(f, text=value, bg="white", fg=color, font=(FAM, 18, "bold")).pack(anchor="w", padx=14, pady=(0, 12))
    return f


class Form(ttk.Frame):
    """Grid of labelled inputs. fields = [(key, label, 'entry'|'combo', values)]"""

    def __init__(self, parent, fields, cols=3, show=None):
        super().__init__(parent)
        self.w = {}
        for i, (key, label, kind, vals) in enumerate(fields):
            r, c = divmod(i, cols)
            cell = ttk.Frame(self)
            cell.grid(row=r, column=c, sticky="ew", padx=8, pady=4)
            ttk.Label(cell, text=label, style="Muted.TLabel").pack(anchor="w")
            if kind == "combo":
                w = ttk.Combobox(cell, values=list(vals or []), state="readonly", width=26)
            else:
                w = ttk.Entry(cell, width=28, show=(show or {}).get(key, ""))
            w.pack(fill="x")
            self.w[key] = w
        for c in range(cols):
            self.columnconfigure(c, weight=1)

    def get(self, key):
        return self.w[key].get().strip()

    def set(self, key, value):
        w = self.w[key]
        if isinstance(w, ttk.Combobox):
            w.set("" if value is None else value)
        else:
            w.delete(0, "end")
            w.insert(0, "" if value is None else value)

    def clear(self):
        for k in self.w:
            self.set(k, "")

    def choices(self, key, values):
        self.w[key]["values"] = list(values)


def button_row(parent, specs):
    bar = ttk.Frame(parent)
    for text, cmd, style in specs:
        ttk.Button(bar, text=text, command=cmd, style=style).pack(side="left", padx=5, pady=6)
    return bar


class Page(ttk.Frame):
    title = ""

    def __init__(self, parent, app):
        super().__init__(parent, padding=(24, 16))
        self.app, self.user = app, app.user
        ttk.Label(self, text=self.title, style="Title.TLabel").pack(anchor="w", pady=(0, 10))
        self.build()

    def build(self):
        pass


# ════════════════════════════════════════════════════════════════════════════
# 5. PAGES
# ════════════════════════════════════════════════════════════════════════════
class Dashboard(Page):
    title = "Dashboard"

    def build(self):
        sales = query("SELECT COUNT(*) n, COALESCE(SUM(net_amount),0) t FROM orders", one=True)
        day = query("SELECT COUNT(*) n, COALESCE(SUM(net_amount),0) t FROM orders WHERE order_date=?",
                    (today(),), one=True)
        low = query("""SELECT plant_name, stock_quantity, minimum_stock FROM plants
                       WHERE stock_quantity<=minimum_stock ORDER BY stock_quantity""")
        due = query("""SELECT p.plant_name, c.care_type, c.next_due_date FROM care_schedules c
                       JOIN plants p ON p.plant_id=c.plant_id WHERE c.next_due_date<=?
                       ORDER BY c.next_due_date""", (today(),))
        cards = [("Orders Today", day["n"], C["accent"]), ("Sales Today", money(day["t"]), C["primary"]),
                 ("Total Revenue", money(sales["t"]), C["blue"])]
        if self.user["role"] != "Cashier":
            inv = query("SELECT COALESCE(SUM(stock_quantity*cost_price),0) v FROM plants", one=True)["v"]
            cards += [("Stock Value", money(inv), C["gold"]), ("Low Stock Items", len(low), C["danger"])]
        row = ttk.Frame(self)
        row.pack(fill="x")
        for i, (t, v, col) in enumerate(cards):
            stat_card(row, t, v, col).grid(row=0, column=i, padx=6, pady=4, sticky="nsew")
            row.columnconfigure(i, weight=1)

        ttk.Label(self, text="Sales — last 7 days", style="Big.TLabel").pack(anchor="w", pady=(14, 4))
        self.chart(self)

        bottom = ttk.Frame(self)
        bottom.pack(fill="both", expand=True, pady=(12, 0))
        left = ttk.Frame(bottom)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        right = ttk.Frame(bottom)
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))
        ttk.Label(left, text="⚠ Low stock alerts", style="Big.TLabel").pack(anchor="w", pady=(0, 4))
        f1, t1 = make_table(left, ("Plant", "Stock", "Minimum"), (200, 80, 80), 5)
        f1.pack(fill="both", expand=True)
        fill(t1, [(r["plant_name"], r["stock_quantity"], r["minimum_stock"]) for r in low] or
             [("All plants are well stocked", "-", "-")], lambda r: "bad" if r[1] != "-" else None)
        ttk.Label(right, text="🌱 Care tasks due", style="Big.TLabel").pack(anchor="w", pady=(0, 4))
        f2, t2 = make_table(right, ("Plant", "Task", "Due"), (200, 110, 100), 5)
        f2.pack(fill="both", expand=True)
        fill(t2, [(r["plant_name"], r["care_type"], r["next_due_date"]) for r in due] or
             [("Nothing due today", "-", "-")], lambda r: "warn" if r[1] != "-" else None)

    def chart(self, parent):
        days = [add_days(today(), -i) for i in range(6, -1, -1)]
        got = {r["order_date"]: r["t"] for r in query(
            "SELECT order_date, SUM(net_amount) t FROM orders WHERE order_date>=? GROUP BY order_date", (days[0],))}
        vals = [got.get(d, 0) for d in days]
        cv = tk.Canvas(parent, height=170, bg="white", highlightthickness=1, highlightbackground=C["line"])
        cv.pack(fill="x")

        def draw(_=None):
            cv.delete("all")
            w, h = cv.winfo_width(), cv.winfo_height()
            top = max(vals) or 1
            bw = (w - 40) / 7
            for i, v in enumerate(vals):
                x0, x1 = 20 + i * bw + bw * 0.22, 20 + (i + 1) * bw - bw * 0.22
                y0 = h - 26 - (h - 60) * v / top
                cv.create_rectangle(x0, y0, x1, h - 26, fill=C["accent"], outline="")
                cv.create_text((x0 + x1) / 2, h - 12, text=days[i][5:], fill=C["muted"], font=(FAM, 8))
                if v:
                    cv.create_text((x0 + x1) / 2, y0 - 9, text=f"{v:,.0f}", fill=C["text"], font=(FAM, 8, "bold"))
        cv.bind("<Configure>", draw)


class Plants(Page):
    title = "Plant Catalog"

    def build(self):
        self.sel = None
        box = ttk.LabelFrame(self, text="Plant details", padding=8)
        box.pack(fill="x")
        self.f = Form(box, [("name", "Plant name", "entry", None), ("cat", "Category", "combo", []),
                            ("cost", f"Cost price ({CURRENCY})", "entry", None),
                            ("price", f"Selling price ({CURRENCY})", "entry", None),
                            ("stock", "Stock quantity", "entry", None), ("minstock", "Minimum stock", "entry", None),
                            ("sun", "Sunlight", "combo", SUNLIGHT), ("water", "Watering", "combo", WATERING),
                            ("desc", "Description", "entry", None)])
        self.f.pack(fill="x")
        button_row(box, [("Add Plant", self.add, "Accent.TButton"), ("Update", self.update, "TButton"),
                         ("Delete", self.delete, "Danger.TButton"), ("Clear", self.clear, "TButton"),
                         ("+ Category", self.add_category, "TButton")]).pack(anchor="w")
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(10, 4))
        ttk.Label(bar, text="Search:").pack(side="left")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.refresh())
        ttk.Entry(bar, textvariable=self.search, width=34).pack(side="left", padx=8)
        cols = ("ID", "Plant", "Category", "Cost", "Price", "Stock", "Min", "Sunlight", "Watering")
        frame, self.tree = make_table(self, cols, (45, 180, 140, 80, 80, 70, 60, 120, 120), 9)
        frame.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.load_categories()
        self.refresh()

    def load_categories(self):
        self.cats = query("SELECT * FROM categories ORDER BY category_name")
        self.f.choices("cat", [c["category_name"] for c in self.cats])

    def refresh(self):
        s = f"%{self.search.get()}%"
        rows = query("""SELECT p.*, c.category_name FROM plants p JOIN categories c ON c.category_id=p.category_id
                        WHERE p.plant_name LIKE ? OR c.category_name LIKE ? ORDER BY p.plant_name""", (s, s))
        fill(self.tree, [(r["plant_id"], r["plant_name"], r["category_name"], r["cost_price"], r["selling_price"],
                          r["stock_quantity"], r["minimum_stock"], r["sunlight"], r["water_frequency"])
                         for r in rows], lambda r: "bad" if r[5] <= r[6] else None)

    def on_select(self, _):
        pid = selected_id(self.tree)
        if pid is None:
            return
        p = query("""SELECT p.*, c.category_name FROM plants p JOIN categories c ON c.category_id=p.category_id
                     WHERE plant_id=?""", (pid,), one=True)
        self.sel = pid
        for key, col in (("name", "plant_name"), ("cat", "category_name"), ("cost", "cost_price"),
                         ("price", "selling_price"), ("stock", "stock_quantity"), ("minstock", "minimum_stock"),
                         ("sun", "sunlight"), ("water", "water_frequency"), ("desc", "description")):
            self.f.set(key, p[col])

    def data(self):
        name = self.f.get("name")
        if not name:
            raise ValueError("Plant name is required.")
        cat = next((c for c in self.cats if c["category_name"] == self.f.get("cat")), None)
        if not cat:
            raise ValueError("Please select a category.")
        cost, price = to_float(self.f.get("cost"), "Cost price"), to_float(self.f.get("price"), "Selling price")
        if price < cost and not messagebox.askyesno("Confirm", "Selling price is below cost price. Continue?"):
            raise ValueError("Cancelled.")
        return (name, cat["category_id"], cost, price, to_int(self.f.get("stock"), "Stock"),
                to_int(self.f.get("minstock"), "Minimum stock"), self.f.get("sun"), self.f.get("water"),
                self.f.get("desc"))

    @safe
    def add(self):
        execute("""INSERT INTO plants(plant_name,category_id,cost_price,selling_price,stock_quantity,
                   minimum_stock,sunlight,water_frequency,description) VALUES(?,?,?,?,?,?,?,?,?)""", self.data())
        messagebox.showinfo("Saved", "Plant added.")
        self.clear()
        self.refresh()

    @safe
    def update(self):
        if not self.sel:
            raise ValueError("Select a plant from the table first.")
        execute("""UPDATE plants SET plant_name=?,category_id=?,cost_price=?,selling_price=?,stock_quantity=?,
                   minimum_stock=?,sunlight=?,water_frequency=?,description=? WHERE plant_id=?""",
                self.data() + (self.sel,))
        messagebox.showinfo("Saved", "Plant updated.")
        self.clear()
        self.refresh()

    @safe
    def delete(self):
        if not self.sel:
            raise ValueError("Select a plant from the table first.")
        if messagebox.askyesno("Delete", "Delete the selected plant?"):
            execute("DELETE FROM plants WHERE plant_id=?", (self.sel,))
            self.clear()
            self.refresh()

    def clear(self):
        self.sel = None
        self.f.clear()
        self.tree.selection_remove(self.tree.selection())

    @safe
    def add_category(self):
        name = simpledialog.askstring("New category", "Category name:", parent=self)
        if name and name.strip():
            execute("INSERT INTO categories(category_name) VALUES(?)", (name.strip(),))
            self.load_categories()


class Inventory(Page):
    title = "Inventory & Suppliers"

    def build(self):
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        buy, sup = ttk.Frame(nb, padding=10), ttk.Frame(nb, padding=10)
        nb.add(buy, text="  Stock Purchases  ")
        nb.add(sup, text="  Suppliers  ")

        box = ttk.LabelFrame(buy, text="Record a purchase (adds to stock)", padding=8)
        box.pack(fill="x")
        self.pf = Form(box, [("plant", "Plant", "combo", []), ("supplier", "Supplier", "combo", []),
                             ("qty", "Quantity", "entry", None), ("cost", f"Unit cost ({CURRENCY})", "entry", None),
                             ("date", "Date (YYYY-MM-DD)", "entry", None)])
        self.pf.pack(fill="x")
        self.pf.set("date", today())
        button_row(box, [("Record Purchase", self.purchase, "Accent.TButton")]).pack(anchor="w")
        f, self.ptree = make_table(buy, ("ID", "Date", "Plant", "Supplier", "Qty", "Unit Cost", "Total"),
                                   (50, 100, 180, 180, 70, 100, 110), 9)
        f.pack(fill="both", expand=True, pady=(10, 0))

        box2 = ttk.LabelFrame(sup, text="Add supplier", padding=8)
        box2.pack(fill="x")
        self.sf = Form(box2, [("name", "Supplier name", "entry", None), ("phone", "Phone", "entry", None),
                              ("addr", "Address", "entry", None)])
        self.sf.pack(fill="x")
        button_row(box2, [("Add Supplier", self.add_supplier, "Accent.TButton"),
                          ("Delete Selected", self.del_supplier, "Danger.TButton")]).pack(anchor="w")
        f2, self.stree = make_table(sup, ("ID", "Supplier", "Phone", "Address"), (50, 220, 140, 300), 9)
        f2.pack(fill="both", expand=True, pady=(10, 0))
        self.refresh()

    def refresh(self):
        plants = query("SELECT plant_id, plant_name FROM plants ORDER BY plant_name")
        sups = query("SELECT * FROM suppliers ORDER BY supplier_name")
        self.pf.choices("plant", options(plants, "plant_id", "plant_name"))
        self.pf.choices("supplier", options(sups, "supplier_id", "supplier_name"))
        rows = query("""SELECT pu.*, p.plant_name, s.supplier_name FROM purchases pu
                        JOIN plants p ON p.plant_id=pu.plant_id JOIN suppliers s ON s.supplier_id=pu.supplier_id
                        ORDER BY pu.purchase_id DESC""")
        fill(self.ptree, [(r["purchase_id"], r["purchase_date"], r["plant_name"], r["supplier_name"], r["quantity"],
                           money(r["unit_cost"]), money(r["unit_cost"] * r["quantity"])) for r in rows])
        fill(self.stree, [(s["supplier_id"], s["supplier_name"], s["phone"], s["address"]) for s in sups])

    @safe
    def purchase(self):
        pid = picked_id(self.pf.get("plant"), "plant")
        sid = picked_id(self.pf.get("supplier"), "supplier")
        qty = to_int(self.pf.get("qty"), "Quantity", 1)
        cost = to_float(self.pf.get("cost"), "Unit cost")
        date = to_date(self.pf.get("date"), "Date")
        with tx() as c:
            c.execute("INSERT INTO purchases(plant_id,supplier_id,quantity,unit_cost,purchase_date) VALUES(?,?,?,?,?)",
                      (pid, sid, qty, cost, date))
            c.execute("UPDATE plants SET stock_quantity=stock_quantity+?, cost_price=? WHERE plant_id=?",
                      (qty, cost, pid))
        messagebox.showinfo("Saved", f"Purchase recorded. {qty} added to stock.")
        self.pf.set("qty", "")
        self.refresh()

    @safe
    def add_supplier(self):
        if not self.sf.get("name"):
            raise ValueError("Supplier name is required.")
        execute("INSERT INTO suppliers(supplier_name,phone,address) VALUES(?,?,?)",
                (self.sf.get("name"), self.sf.get("phone"), self.sf.get("addr")))
        self.sf.clear()
        self.refresh()

    @safe
    def del_supplier(self):
        sid = selected_id(self.stree)
        if sid is None:
            raise ValueError("Select a supplier first.")
        if messagebox.askyesno("Delete", "Delete this supplier?"):
            execute("DELETE FROM suppliers WHERE supplier_id=?", (sid,))
            self.refresh()


class Customers(Page):
    title = "Customers"

    def build(self):
        self.sel = None
        box = ttk.LabelFrame(self, text="Customer details", padding=8)
        box.pack(fill="x")
        self.f = Form(box, [("name", "Full name", "entry", None), ("phone", "Phone (unique)", "entry", None),
                            ("email", "Email", "entry", None), ("addr", "Address", "entry", None)], cols=4)
        self.f.pack(fill="x")
        button_row(box, [("Add Customer", self.add, "Accent.TButton"), ("Update", self.update, "TButton"),
                         ("Delete", self.delete, "Danger.TButton"), ("Clear", self.clear, "TButton")]).pack(anchor="w")
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(10, 4))
        ttk.Label(bar, text="Search:").pack(side="left")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.refresh())
        ttk.Entry(bar, textvariable=self.search, width=34).pack(side="left", padx=8)
        f, self.tree = make_table(self, ("ID", "Name", "Phone", "Email", "Address", "Loyalty Points"),
                                  (50, 180, 130, 200, 260, 110), 12)
        f.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.refresh()

    def refresh(self):
        s = f"%{self.search.get()}%"
        rows = query("SELECT * FROM customers WHERE name LIKE ? OR phone LIKE ? ORDER BY name", (s, s))
        fill(self.tree, [(r["customer_id"], r["name"], r["phone"], r["email"], r["address"], r["loyalty_points"])
                         for r in rows])

    def on_select(self, _):
        cid = selected_id(self.tree)
        if cid is None:
            return
        r = query("SELECT * FROM customers WHERE customer_id=?", (cid,), one=True)
        self.sel = cid
        for k, col in (("name", "name"), ("phone", "phone"), ("email", "email"), ("addr", "address")):
            self.f.set(k, r[col])

    def values(self):
        if not self.f.get("name") or not self.f.get("phone"):
            raise ValueError("Name and phone are required.")
        return (self.f.get("name"), self.f.get("phone"), self.f.get("email"), self.f.get("addr"))

    @safe
    def add(self):
        execute("INSERT INTO customers(name,phone,email,address) VALUES(?,?,?,?)", self.values())
        messagebox.showinfo("Saved", "Customer added.")
        self.clear()
        self.refresh()

    @safe
    def update(self):
        if not self.sel:
            raise ValueError("Select a customer first.")
        execute("UPDATE customers SET name=?,phone=?,email=?,address=? WHERE customer_id=?", self.values() + (self.sel,))
        self.clear()
        self.refresh()

    @safe
    def delete(self):
        if not self.sel:
            raise ValueError("Select a customer first.")
        if messagebox.askyesno("Delete", "Delete this customer?"):
            execute("DELETE FROM customers WHERE customer_id=?", (self.sel,))
            self.clear()
            self.refresh()

    def clear(self):
        self.sel = None
        self.f.clear()
        self.tree.selection_remove(self.tree.selection())


class Orders(Page):
    title = "Orders & Billing"

    def build(self):
        self.cart = []
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        new, hist = ttk.Frame(nb, padding=10), ttk.Frame(nb, padding=10)
        nb.add(new, text="  New Order  ")
        nb.add(hist, text="  Order History  ")

        # --- new order ---
        top = ttk.LabelFrame(new, text="Add items", padding=8)
        top.pack(fill="x")
        self.f = Form(top, [("cust", "Customer", "combo", []), ("plant", "Plant", "combo", []),
                            ("qty", "Quantity", "entry", None)])
        self.f.pack(fill="x")
        self.f.set("qty", "1")
        button_row(top, [("Add to Cart", self.add_item, "Accent.TButton"),
                         ("Remove Selected", self.remove_item, "TButton"),
                         ("Clear Cart", self.clear_cart, "TButton")]).pack(anchor="w")

        mid = ttk.Frame(new)
        mid.pack(fill="both", expand=True, pady=(10, 0))
        left = ttk.Frame(mid)
        left.pack(side="left", fill="both", expand=True)
        f, self.cart_tree = make_table(left, ("Plant", "Qty", "Unit Price", "Total"), (240, 60, 100, 110), 8)
        f.pack(fill="both", expand=True)

        pay = ttk.LabelFrame(mid, text="Billing", padding=12)
        pay.pack(side="left", fill="y", padx=(12, 0))
        self.discount, self.gst, self.method = tk.StringVar(value="0"), tk.StringVar(value=str(DEFAULT_GST)), \
            tk.StringVar(value=PAYMENTS[0])
        for label, var in ((f"Discount ({CURRENCY})", self.discount), ("GST %", self.gst)):
            ttk.Label(pay, text=label, style="Muted.TLabel").pack(anchor="w")
            ttk.Entry(pay, textvariable=var, width=18).pack(anchor="w", pady=(0, 8))
            var.trace_add("write", lambda *_: self.totals())
        ttk.Label(pay, text="Payment method", style="Muted.TLabel").pack(anchor="w")
        ttk.Combobox(pay, textvariable=self.method, values=PAYMENTS, state="readonly", width=16).pack(anchor="w")
        self.lbl_sub, self.lbl_tax, self.lbl_net = (ttk.Label(pay, text="") for _ in range(3))
        self.lbl_sub.pack(anchor="w", pady=(14, 0))
        self.lbl_tax.pack(anchor="w")
        self.lbl_net.configure(style="Big.TLabel", font=(FAM, 15, "bold"))
        self.lbl_net.pack(anchor="w", pady=(4, 10))
        ttk.Button(pay, text="Generate Bill", style="Accent.TButton", command=self.bill).pack(fill="x")

        # --- history ---
        bar = ttk.Frame(hist)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Search customer / date:").pack(side="left")
        self.hsearch = tk.StringVar()
        self.hsearch.trace_add("write", lambda *_: self.load_history())
        ttk.Entry(bar, textvariable=self.hsearch, width=30).pack(side="left", padx=8)
        ttk.Label(bar, text="Double-click an order to view its bill", style="Muted.TLabel").pack(side="right")
        f2, self.htree = make_table(hist, ("Bill #", "Date", "Customer", "Net Amount", "Payment", "Billed By"),
                                    (80, 110, 200, 130, 110, 180), 14)
        f2.pack(fill="both", expand=True)
        self.htree.bind("<Double-1>", lambda _: self.view_selected())
        self.reload_choices()
        self.load_history()
        self.totals()

    def reload_choices(self):
        cust = query("SELECT customer_id, name FROM customers ORDER BY name")
        plants = query("SELECT plant_id, plant_name, stock_quantity FROM plants WHERE stock_quantity>0 ORDER BY plant_name")
        self.f.choices("cust", options(cust, "customer_id", "name"))
        self.f.choices("plant", [f"{p['plant_id']} - {p['plant_name']}" for p in plants])

    def load_history(self):
        s = f"%{self.hsearch.get()}%"
        rows = query("""SELECT o.order_id, o.order_date, c.name, o.net_amount, o.payment_method, u.full_name AS bb
                        FROM orders o JOIN customers c ON c.customer_id=o.customer_id
                        LEFT JOIN users u ON u.user_id=o.created_by
                        WHERE c.name LIKE ? OR o.order_date LIKE ? ORDER BY o.order_id DESC""", (s, s))
        fill(self.htree, [(f"{r['order_id']:05d}", r["order_date"], r["name"], money(r["net_amount"]),
                           r["payment_method"], r["bb"] or "-") for r in rows])

    def calc(self):
        sub = sum(i["qty"] * i["price"] for i in self.cart)
        try:
            disc = max(0.0, float(self.discount.get() or 0))
            gst = max(0.0, float(self.gst.get() or 0))
        except ValueError:
            disc, gst = 0.0, 0.0
        tax = round(max(sub - disc, 0) * gst / 100, 2)
        return sub, disc, gst, tax, round(max(sub - disc, 0) + tax, 2)

    def totals(self):
        sub, disc, gst, tax, net = self.calc()
        self.lbl_sub.config(text=f"Subtotal:  {money(sub)}")
        self.lbl_tax.config(text=f"GST ({gst:g}%):  {money(tax)}")
        self.lbl_net.config(text=f"Net:  {money(net)}")

    def draw_cart(self):
        fill(self.cart_tree, [(i["name"], i["qty"], money(i["price"]), money(i["qty"] * i["price"]))
                              for i in self.cart])
        self.totals()

    @safe
    def add_item(self):
        pid = picked_id(self.f.get("plant"), "plant")
        qty = to_int(self.f.get("qty"), "Quantity", 1)
        p = query("SELECT * FROM plants WHERE plant_id=?", (pid,), one=True)
        existing = next((i for i in self.cart if i["plant_id"] == pid), None)
        if qty + (existing["qty"] if existing else 0) > p["stock_quantity"]:
            raise ValueError(f"Only {p['stock_quantity']} of {p['plant_name']} in stock.")
        if existing:
            existing["qty"] += qty
        else:
            self.cart.append(dict(plant_id=pid, name=p["plant_name"], qty=qty, price=p["selling_price"]))
        self.draw_cart()

    @safe
    def remove_item(self):
        sel = self.cart_tree.selection()
        if not sel:
            raise ValueError("Select a cart row first.")
        del self.cart[self.cart_tree.index(sel[0])]
        self.draw_cart()

    def clear_cart(self):
        self.cart.clear()
        self.draw_cart()

    @safe
    def bill(self):
        cid = picked_id(self.f.get("cust"), "customer")
        _, disc, gst, _, _ = self.calc()
        oid, net = create_order(cid, self.cart, to_float(self.discount.get() or 0, "Discount"),
                                to_float(self.gst.get() or 0, "GST"), self.method.get(), self.user["user_id"])
        self.cart.clear()
        self.discount.set("0")
        self.draw_cart()
        self.reload_choices()
        self.load_history()
        self.show_receipt(oid)

    def view_selected(self):
        sel = self.htree.selection()
        if sel:
            self.show_receipt(int(self.htree.item(sel[0])["values"][0]))

    def show_receipt(self, oid):
        text = receipt_text(oid)
        win = tk.Toplevel(self)
        win.title(f"Bill #{oid:05d}")
        win.configure(bg=C["bg"])
        box = tk.Text(win, width=46, height=min(34, text.count("\n") + 2), font=("Courier", 11), bg="white",
                      relief="flat", padx=14, pady=10)
        box.insert("1.0", text)
        box.config(state="disabled")
        box.pack(padx=14, pady=(14, 6))

        def save():
            path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=f"bill_{oid:05d}.txt",
                                                filetypes=[("Text file", "*.txt")])
            if path:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)
        button_row(win, [("Save as .txt", save, "TButton"), ("Close", win.destroy, "Accent.TButton")]).pack(pady=(0, 12))
        win.transient(self.winfo_toplevel())


class Care(Page):
    title = "Plant Care Schedule"

    def build(self):
        box = ttk.LabelFrame(self, text="Add a care task", padding=8)
        box.pack(fill="x")
        self.f = Form(box, [("plant", "Plant", "combo", []), ("type", "Care type", "combo", CARE_TYPES),
                            ("freq", "Repeat every (days)", "entry", None), ("notes", "Notes", "entry", None)], cols=4)
        self.f.pack(fill="x")
        button_row(box, [("Add Task", self.add, "Accent.TButton"), ("Mark Done ✔", self.done, "TButton"),
                         ("Delete Task", self.delete, "Danger.TButton")]).pack(anchor="w")
        f, self.tree = make_table(self, ("ID", "Plant", "Task", "Every (days)", "Last Done", "Next Due", "Status"),
                                  (45, 180, 120, 100, 110, 110, 110), 9)
        f.pack(fill="both", expand=True, pady=(10, 6))
        ttk.Label(self, text="Recent completed tasks", style="Big.TLabel").pack(anchor="w")
        f2, self.ltree = make_table(self, ("Date", "Plant", "Task", "Done By"), (110, 200, 140, 180), 4)
        f2.pack(fill="x", pady=(4, 0))
        self.f.choices("plant", options(query("SELECT plant_id, plant_name FROM plants ORDER BY plant_name"),
                                        "plant_id", "plant_name"))
        self.refresh()

    def refresh(self):
        rows = query("""SELECT c.*, p.plant_name FROM care_schedules c JOIN plants p ON p.plant_id=c.plant_id
                        ORDER BY c.next_due_date""")

        def status(d):
            return "Overdue" if d < today() else "Due today" if d == today() else "Upcoming"
        fill(self.tree, [(r["care_id"], r["plant_name"], r["care_type"], r["frequency_days"],
                          r["last_done_date"] or "-", r["next_due_date"], status(r["next_due_date"])) for r in rows],
             lambda r: "bad" if r[6] == "Overdue" else "warn" if r[6] == "Due today" else None)
        logs = query("""SELECT l.completed_date, p.plant_name, c.care_type, l.done_by FROM care_logs l
                        JOIN care_schedules c ON c.care_id=l.care_id JOIN plants p ON p.plant_id=c.plant_id
                        ORDER BY l.log_id DESC LIMIT 20""")
        fill(self.ltree, [(r["completed_date"], r["plant_name"], r["care_type"], r["done_by"] or "-") for r in logs])

    @safe
    def add(self):
        pid = picked_id(self.f.get("plant"), "plant")
        if not self.f.get("type"):
            raise ValueError("Please select a care type.")
        freq = to_int(self.f.get("freq"), "Frequency", 1)
        execute("""INSERT INTO care_schedules(plant_id,care_type,frequency_days,next_due_date,notes)
                   VALUES(?,?,?,?,?)""", (pid, self.f.get("type"), freq, add_days(today(), freq), self.f.get("notes")))
        self.f.set("freq", "")
        self.f.set("notes", "")
        self.refresh()

    @safe
    def done(self):
        cid = selected_id(self.tree)
        if cid is None:
            raise ValueError("Select a task first.")
        row = query("SELECT frequency_days FROM care_schedules WHERE care_id=?", (cid,), one=True)
        with tx() as c:
            c.execute("INSERT INTO care_logs(care_id,completed_date,done_by) VALUES(?,?,?)",
                      (cid, today(), self.user["full_name"]))
            c.execute("UPDATE care_schedules SET last_done_date=?, next_due_date=? WHERE care_id=?",
                      (today(), add_days(today(), row["frequency_days"]), cid))
        self.refresh()

    @safe
    def delete(self):
        cid = selected_id(self.tree)
        if cid is None:
            raise ValueError("Select a task first.")
        if messagebox.askyesno("Delete", "Delete this care task?"):
            execute("DELETE FROM care_schedules WHERE care_id=?", (cid,))
            self.refresh()


class Reports(Page):
    title = "Reports & Analytics"

    def build(self):
        self.rows = []
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Label(bar, text="From").pack(side="left")
        self.d1 = ttk.Entry(bar, width=12)
        self.d1.insert(0, today()[:8] + "01")
        self.d1.pack(side="left", padx=6)
        ttk.Label(bar, text="To").pack(side="left")
        self.d2 = ttk.Entry(bar, width=12)
        self.d2.insert(0, today())
        self.d2.pack(side="left", padx=6)
        ttk.Button(bar, text="Run Report", style="Accent.TButton", command=self.run).pack(side="left", padx=8)
        ttk.Button(bar, text="Export CSV", command=self.export).pack(side="left")
        self.cards = ttk.Frame(self)
        self.cards.pack(fill="x", pady=10)
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        left, right = ttk.Frame(body), ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))
        ttk.Label(left, text="Sales in period", style="Big.TLabel").pack(anchor="w", pady=(0, 4))
        f, self.tree = make_table(left, ("Bill #", "Date", "Customer", "Subtotal", "Discount", "Net"),
                                  (70, 95, 150, 90, 80, 100), 12)
        f.pack(fill="both", expand=True)
        ttk.Label(right, text="Top selling plants", style="Big.TLabel").pack(anchor="w", pady=(0, 4))
        f2, self.top = make_table(right, ("Plant", "Units Sold", "Revenue"), (200, 90, 120), 12)
        f2.pack(fill="both", expand=True)
        self.run()

    @safe
    def run(self):
        a, b = to_date(self.d1.get().strip(), "From date"), to_date(self.d2.get().strip(), "To date")
        self.rows = query("""SELECT o.order_id, o.order_date, c.name, o.subtotal, o.discount, o.tax_amount, o.net_amount
                             FROM orders o JOIN customers c ON c.customer_id=o.customer_id
                             WHERE o.order_date BETWEEN ? AND ? ORDER BY o.order_id DESC""", (a, b))
        profit = query("""SELECT COALESCE(SUM(oi.quantity*(oi.unit_price-p.cost_price)),0) v FROM order_items oi
                          JOIN orders o ON o.order_id=oi.order_id JOIN plants p ON p.plant_id=oi.plant_id
                          WHERE o.order_date BETWEEN ? AND ?""", (a, b), one=True)["v"]
        revenue = sum(r["net_amount"] for r in self.rows)
        for w in self.cards.winfo_children():
            w.destroy()
        data = [("Orders", len(self.rows), C["accent"]), ("Revenue", money(revenue), C["primary"]),
                ("Tax collected", money(sum(r["tax_amount"] for r in self.rows)), C["blue"]),
                ("Gross profit (items)", money(profit), C["gold"]),
                ("Average order", money(revenue / len(self.rows)) if self.rows else money(0), C["warn"])]
        for i, (t, v, col) in enumerate(data):
            stat_card(self.cards, t, v, col).grid(row=0, column=i, padx=6, sticky="nsew")
            self.cards.columnconfigure(i, weight=1)
        fill(self.tree, [(f"{r['order_id']:05d}", r["order_date"], r["name"], money(r["subtotal"]),
                          money(r["discount"]), money(r["net_amount"])) for r in self.rows])
        top = query("""SELECT p.plant_name, SUM(oi.quantity) q, SUM(oi.subtotal) rev FROM order_items oi
                       JOIN orders o ON o.order_id=oi.order_id JOIN plants p ON p.plant_id=oi.plant_id
                       WHERE o.order_date BETWEEN ? AND ? GROUP BY p.plant_id ORDER BY q DESC LIMIT 10""", (a, b))
        fill(self.top, [(r["plant_name"], r["q"], money(r["rev"])) for r in top])

    @safe
    def export(self):
        if not self.rows:
            raise ValueError("Nothing to export — run a report with results first.")
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="sales_report.csv",
                                            filetypes=[("CSV file", "*.csv")])
        if path:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["Bill", "Date", "Customer", "Subtotal", "Discount", "Tax", "Net"])
                w.writerows([[r["order_id"], r["order_date"], r["name"], r["subtotal"], r["discount"],
                              r["tax_amount"], r["net_amount"]] for r in self.rows])
            messagebox.showinfo("Exported", f"Saved to:\n{path}")


class Users(Page):
    title = "User Management"

    def build(self):
        box = ttk.LabelFrame(self, text="Create a user account", padding=8)
        box.pack(fill="x")
        self.f = Form(box, [("user", "Username", "entry", None), ("pw", "Password (min 6 chars)", "entry", None),
                            ("name", "Full name", "entry", None), ("role", "Role", "combo", ROLES)],
                      cols=4, show={"pw": "*"})
        self.f.pack(fill="x")
        button_row(box, [("Add User", self.add, "Accent.TButton"),
                         ("Delete Selected", self.delete, "Danger.TButton")]).pack(anchor="w")
        ttk.Label(self, text="Admin: full access • Manager: everything except users • "
                             "Cashier: dashboard, customers, billing", style="Muted.TLabel").pack(anchor="w", pady=6)
        f, self.tree = make_table(self, ("ID", "Username", "Full Name", "Role"), (50, 160, 240, 120), 12)
        f.pack(fill="both", expand=True)
        self.refresh()

    def refresh(self):
        rows = query("SELECT user_id, username, full_name, role FROM users ORDER BY user_id")
        fill(self.tree, [(r["user_id"], r["username"], r["full_name"], r["role"]) for r in rows])

    @safe
    def add(self):
        user, pw, name, role = (self.f.get(k) for k in ("user", "pw", "name", "role"))
        if not (user and name and role):
            raise ValueError("Username, full name and role are required.")
        if len(pw) < 6:
            raise ValueError("Password must be at least 6 characters.")
        execute("INSERT INTO users(username,password_hash,full_name,role) VALUES(?,?,?,?)",
                (user, hash_pw(pw), name, role))
        self.f.clear()
        self.refresh()

    @safe
    def delete(self):
        uid = selected_id(self.tree)
        if uid is None:
            raise ValueError("Select a user first.")
        if uid == self.user["user_id"]:
            raise ValueError("You can't delete the account you're logged in with.")
        if messagebox.askyesno("Delete", "Delete this user?"):
            execute("DELETE FROM users WHERE user_id=?", (uid,))
            self.refresh()


# ════════════════════════════════════════════════════════════════════════════
# 6. APP WINDOW + LOGIN
# ════════════════════════════════════════════════════════════════════════════
NAV = [("Dashboard", Dashboard, ROLES),
       ("Plants", Plants, ("Admin", "Manager")),
       ("Inventory", Inventory, ("Admin", "Manager")),
       ("Customers", Customers, ROLES),
       ("Orders & Billing", Orders, ROLES),
       ("Plant Care", Care, ("Admin", "Manager")),
       ("Reports", Reports, ("Admin", "Manager")),
       ("Users", Users, ("Admin",))]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1280x780")
        self.minsize(1120, 680)
        self.configure(bg=C["bg"])
        setup_style(self)
        self.user = None
        self.show_login()

    def clear(self):
        for w in self.winfo_children():
            w.destroy()

    # ---------- login ----------
    def show_login(self):
        self.clear()
        self.user = None
        bg = tk.Frame(self, bg=C["dark"])
        bg.pack(fill="both", expand=True)
        card = tk.Frame(bg, bg="white", padx=44, pady=34)
        card.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(card, text="🌿", bg="white", font=(FAM, 36)).pack()
        tk.Label(card, text=APP_NAME, bg="white", fg=C["primary"], font=(FAM, 22, "bold")).pack()
        tk.Label(card, text="Sign in to continue", bg="white", fg=C["muted"], font=FONT).pack(pady=(0, 18))
        self.e_user, self.e_pass = ttk.Entry(card, width=30), ttk.Entry(card, width=30, show="*")
        for label, entry in (("Username", self.e_user), ("Password", self.e_pass)):
            tk.Label(card, text=label, bg="white", fg=C["muted"], font=(FAM, 9)).pack(anchor="w")
            entry.pack(pady=(0, 10), ipady=3)
        show = tk.BooleanVar()
        tk.Checkbutton(card, text="Show password", variable=show, bg="white", activebackground="white",
                       command=lambda: self.e_pass.config(show="" if show.get() else "*")).pack(anchor="w")
        self.msg = tk.Label(card, text="", bg="white", fg=C["danger"], font=(FAM, 9))
        self.msg.pack(pady=4)
        ttk.Button(card, text="Login", style="Accent.TButton", command=self.do_login).pack(fill="x", pady=(2, 10))
       
        self.bind("<Return>", lambda _: self.do_login())
        self.e_user.focus()

    def do_login(self):
        u = query("SELECT * FROM users WHERE username=?", (self.e_user.get().strip(),), one=True)
        if u and check_pw(self.e_pass.get(), u["password_hash"]):
            self.unbind("<Return>")
            self.user = u
            self.show_main()
        else:
            self.msg.config(text="Invalid username or password.")
            self.e_pass.delete(0, "end")

    # ---------- main shell ----------
    def show_main(self):
        self.clear()
        head = tk.Frame(self, bg=C["primary"], height=58)
        head.pack(fill="x")
        head.pack_propagate(False)
        tk.Label(head, text=f"🌿  {APP_TITLE}", bg=C["primary"], fg="white", font=(FAM, 16, "bold")).pack(side="left", padx=20)
        tk.Label(head, text=f"{self.user['full_name']}  •  {self.user['role']}", bg=C["primary"], fg="#d8f3d8",
                 font=FONT_B).pack(side="right", padx=20)

        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True)
        side = tk.Frame(body, bg=C["side"], width=220)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        self.content = tk.Frame(body, bg=C["bg"])
        self.content.pack(side="left", fill="both", expand=True)

        tk.Label(side, text="MENU", bg=C["side"], fg="#8fc7a4", font=(FAM, 9, "bold")).pack(anchor="w", padx=22, pady=(20, 8))
        self.nav = {}
        for name, _, roles in NAV:
            if self.user["role"] in roles:
                lb = tk.Label(side, text=f"   {name}", bg=C["side"], fg="white", font=(FAM, 11), anchor="w",
                              pady=11, cursor="hand2")
                lb.pack(fill="x")
                lb.bind("<Button-1>", lambda _e, n=name: self.open(n))
                lb.bind("<Enter>", lambda _e, w=lb: w.config(bg=C["side_hover"]) if w is not self.active else None)
                lb.bind("<Leave>", lambda _e, w=lb: w.config(bg=C["side"]) if w is not self.active else None)
                self.nav[name] = lb
        out = tk.Label(side, text="   Logout", bg="#8f2c2c", fg="white", font=(FAM, 11, "bold"), anchor="w",
                       pady=11, cursor="hand2")
        out.pack(side="bottom", fill="x", pady=16, padx=14)
        out.bind("<Button-1>", lambda _: self.logout())
        self.active = None
        self.open("Dashboard")

    def open(self, name):
        for n, lb in self.nav.items():
            lb.config(bg=C["accent"] if n == name else C["side"], font=(FAM, 11, "bold" if n == name else "normal"))
        self.active = self.nav[name]
        for w in self.content.winfo_children():
            w.destroy()
        cls = next(c for n, c, _ in NAV if n == name)
        cls(self.content, self).pack(fill="both", expand=True)

    def logout(self):
        if messagebox.askyesno("Logout", "Do you want to log out?"):
            self.show_login()


if __name__ == "__main__":
    init_db()
    App().mainloop()
