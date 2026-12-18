"""网上书店管理系统 —— Flask JSON API 演示应用（MySQL 8 + Flask + React）"""
import json
import os
import re
import secrets
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import wraps

import pymysql
from flask import Flask, g, jsonify, request, send_from_directory, session
from flask.json.provider import DefaultJSONProvider
from pymysql.cursors import DictCursor
from werkzeug.security import check_password_hash, generate_password_hash

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("DB_PORT", "10006")),
    "user": os.environ.get("DB_USER", "bookstore_app"),
    "password": os.environ.get("DB_PASSWORD", "App@123456"),
    "database": os.environ.get("DB_NAME", "bookstore"),
    "charset": "utf8mb4",
    "cursorclass": DictCursor,
    "autocommit": True,
}

ADMIN_USER = os.environ.get("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "123456")


class ShopJSONProvider(DefaultJSONProvider):
    @staticmethod
    def default(o):
        if isinstance(o, Decimal):
            return str(o)
        if isinstance(o, datetime):
            return o.strftime("%Y-%m-%d %H:%M")
        if isinstance(o, date):
            return o.isoformat()
        return DefaultJSONProvider.default(o)


app = Flask(__name__, static_folder="static")
app.json = ShopJSONProvider(app)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


# ---------------------------------------------------------------- 数据库工具
def get_db():
    if "db" not in g:
        g.db = pymysql.connect(**DB_CONFIG)
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, args=(), one=False):
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        rows = cur.fetchall()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        cur.fetchall()  # 消耗存储过程可能返回的结果集
        return cur.lastrowid


def call_proc(name, args):
    """调用带 OUT 参数的存储过程，返回第一个 OUT 值。"""
    with get_db().cursor() as cur:
        cur.execute(f"CALL {name}({', '.join(['%s'] * len(args))}, @out)", args)
        cur.fetchall()  # 消耗过程返回的结果集
        cur.execute("SELECT @out AS out_value")
        return cur.fetchone()["out_value"]


def get_or_create(table, id_col, name_col, value):
    row = query(f"SELECT {id_col} AS id FROM {table} WHERE {name_col}=%s", (value,), one=True)
    if row:
        return row["id"]
    with get_db().cursor() as cur:
        cur.execute(f"INSERT INTO {table}({name_col}) VALUES (%s)", (value,))
        return cur.lastrowid


# ---------------------------------------------------------------- 通用响应与鉴权
def ok(**data):
    return jsonify({"ok": True, **data})


def fail(message, status=200, type=None):
    body = {"ok": False, "message": message}
    if type:
        body["type"] = type
    return jsonify(body), status


def body_data():
    return request.get_json(silent=True) or request.form


@app.before_request
def load_session_user():
    g.user = None
    if "uid" in session:
        g.user = query("SELECT * FROM v_customer_account WHERE customer_id=%s",
                       (session["uid"],), one=True)
    g.admin = bool(session.get("admin"))


@app.errorhandler(pymysql.MySQLError)
def handle_db_error(err):
    app.logger.warning("DB error: %s", err)
    msg = err.args[1] if len(err.args) > 1 else str(err)
    return fail(f"数据库操作失败：{msg}", 500)


@app.errorhandler(404)
def not_found(_):
    return fail("页面或资源不存在", 404)


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return fail("请先登录", 401)
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not g.admin:
            return fail("请先管理员登录", 403)
        return view(*args, **kwargs)
    return wrapper


def safe_next(target):
    return target if target and target.startswith("/") and not target.startswith("//") else None


# ---------------------------------------------------------------- 购物车
def get_cart():
    return session.get("cart", {})


def cart_details():
    cart = get_cart()
    items, total = [], Decimal("0.00")
    if not cart:
        return items, total
    discount = Decimal(str(g.user["discount"])) if g.user else Decimal("0.00")
    rows = query(
        "SELECT isbn, title, price, stock_qty FROM v_book_catalog WHERE isbn IN ("
        + ",".join(["%s"] * len(cart)) + ")", tuple(cart))
    for row in rows:
        qty = cart[row["isbn"]]
        unit = (Decimal(str(row["price"])) * (Decimal("1") - discount)).quantize(Decimal("0.01"))
        subtotal = (unit * qty).quantize(Decimal("0.01"))
        total += subtotal
        items.append({**row, "qty": qty, "unit": unit, "subtotal": subtotal})
    return items, total


# ---------------------------------------------------------------- 顾客端 API
@app.get("/api/me")
def me():
    return ok(user=g.user, is_admin=g.admin,
              cart_count=sum(session.get("cart", {}).values()))


@app.get("/api/books")
def books():
    q = (request.args.get("q") or "").strip()
    field = request.args.get("field", "all")
    args = []
    if q:
        like = f"%{q}%"
        if field == "isbn":
            where, args = "isbn = %s", [q]
        elif field == "title":
            where, args = "title LIKE %s", [like]
        elif field == "author":
            where, args = "authors LIKE %s", [like]
        elif field == "publisher":
            where, args = "publisher LIKE %s", [like]
        elif field == "keyword":
            where, args = "keywords LIKE %s", [like]
        else:
            where = "(title LIKE %s OR authors LIKE %s OR publisher LIKE %s OR keywords LIKE %s OR isbn LIKE %s)"
            args = [like] * 5
        rows = query(f"SELECT * FROM v_book_catalog WHERE {where} ORDER BY title", args)
    else:
        rows = query("SELECT * FROM v_book_catalog ORDER BY title LIMIT 24")
    return ok(books=rows, q=q, field=field)


@app.get("/api/books/<isbn>")
def book_detail(isbn):
    book = query("SELECT * FROM v_book_catalog WHERE isbn=%s", (isbn,), one=True)
    if not book:
        return fail("页面或资源不存在", 404)
    suppliers = query("SELECT * FROM v_supplier_supply WHERE isbn=%s ORDER BY supply_price", (isbn,))
    return ok(book=book, suppliers=suppliers)


@app.post("/api/cart/add")
def cart_add():
    data = body_data()
    isbn = (data.get("isbn") or "").strip()
    try:
        qty = int(data.get("qty", 1))
    except (TypeError, ValueError):
        qty = 0
    book = query("SELECT isbn, title FROM book WHERE isbn=%s", (isbn,), one=True)
    if not book or qty < 1 or qty > 99:
        return fail("书号或数量不合法")
    cart = get_cart()
    cart[isbn] = min(99, cart.get(isbn, 0) + qty)
    session["cart"] = cart
    return ok(message=f"《{book['title']}》已加入购物车",
              cart_count=sum(cart.values()))


@app.post("/api/cart/remove")
def cart_remove():
    cart = get_cart()
    cart.pop(body_data().get("isbn"), None)
    session["cart"] = cart
    return ok(cart_count=sum(cart.values()))


@app.get("/api/cart")
def cart_view():
    items, total = cart_details()
    return ok(items=items, total=total, user=g.user)


@app.get("/api/checkout")
@login_required
def checkout_view():
    items, total = cart_details()
    if not items:
        return fail("购物车为空", type="info")
    return ok(items=items, total=total, address=g.user.get("address") or "", user=g.user)


@app.post("/api/checkout")
@login_required
def checkout():
    items, _ = cart_details()
    if not items:
        return fail("购物车为空", type="info")
    address = (body_data().get("address") or "").strip()
    if not address:
        return fail("请填写收货地址")
    payload = json.dumps([{"isbn": i["isbn"], "qty": i["qty"]} for i in items])
    order_id = call_proc("sp_place_order", (g.user["customer_id"], address, payload))
    session["cart"] = {}
    return ok(order_id=order_id, cart_count=0,
              message=f"下单成功，订单号 #{order_id}。库存不足的书目已自动登记缺书。")


@app.post("/api/register")
def register():
    data = body_data()
    login_id = (data.get("login_id") or "").strip()
    password = data.get("password") or ""
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    email = (data.get("email") or "").strip()
    address = (data.get("address") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{3,30}", login_id):
        return fail("登录ID需为3-30位字母、数字或下划线")
    if len(password) < 6:
        return fail("密码至少6位")
    if not name:
        return fail("请填写客户名称")
    cid = call_proc("sp_register_customer",
                    (login_id, generate_password_hash(password), name, phone, email, address))
    session["uid"] = cid
    return ok(message="注册成功，已按一级信用等级开户")


@app.post("/api/login")
def login():
    data = body_data()
    login_id = (data.get("login_id") or "").strip()
    password = data.get("password") or ""
    row = query("SELECT customer_id, password_hash, name FROM customer WHERE login_id=%s",
                (login_id,), one=True)
    if row and check_password_hash(row["password_hash"], password):
        session["uid"] = row["customer_id"]
        return ok(message=f"欢迎回来，{row['name']}", next=safe_next(data.get("next")))
    return fail("登录ID或密码错误")


@app.post("/api/logout")
def logout():
    session.pop("uid", None)
    return ok()


@app.get("/api/orders")
@login_required
def orders():
    rows = query("SELECT * FROM v_order_summary WHERE customer_id=%s ORDER BY order_date DESC",
                 (g.user["customer_id"],))
    txns = query("SELECT * FROM account_txn WHERE customer_id=%s ORDER BY txn_time DESC LIMIT 8",
                 (g.user["customer_id"],))
    return ok(user=g.user, orders=rows, txns=txns)


@app.get("/api/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    order = query("SELECT * FROM v_order_summary WHERE order_id=%s AND customer_id=%s",
                  (order_id, g.user["customer_id"]), one=True)
    if not order:
        return fail("页面或资源不存在", 404)
    items = query("SELECT oi.*, b.title FROM order_item oi JOIN book b ON b.isbn=oi.isbn "
                  "WHERE oi.order_id=%s", (order_id,))
    return ok(order=order, items=items)


@app.post("/api/orders/<int:order_id>/pay")
@login_required
def pay_order(order_id):
    order = query("SELECT * FROM orders WHERE order_id=%s AND customer_id=%s",
                  (order_id, g.user["customer_id"]), one=True)
    if not order:
        return fail("页面或资源不存在", 404)
    try:
        execute("CALL sp_pay_order(%s)", (order_id,))
        return ok(message="支付成功")
    except pymysql.MySQLError as err:
        return fail(f"支付失败：{err.args[1]}")


@app.post("/api/orders/<int:order_id>/cancel")
@login_required
def cancel_order(order_id):
    order = query("SELECT * FROM orders WHERE order_id=%s AND customer_id=%s",
                  (order_id, g.user["customer_id"]), one=True)
    if not order:
        return fail("页面或资源不存在", 404)
    try:
        execute("CALL sp_cancel_order(%s)", (order_id,))
        return ok(message="订单已取消", type="info")
    except pymysql.MySQLError as err:
        return fail(f"取消失败：{err.args[1]}")


@app.post("/api/topup")
@login_required
def topup_self():
    try:
        amount = Decimal(str(body_data().get("amount", "0"))).quantize(Decimal("0.01"))
    except InvalidOperation:
        amount = Decimal("0")
    if amount <= 0:
        return fail("充值金额不合法")
    execute("CALL sp_topup(%s, %s, %s)", (g.user["customer_id"], amount, "客户在线充值"))
    return ok(message=f"充值 {amount:.2f} 元成功")


@app.get("/api/shortage")
def shortage_view():
    mine = query("SELECT * FROM v_open_shortage WHERE customer_id=%s ORDER BY reg_date DESC",
                 (g.user["customer_id"],)) if g.user else []
    return ok(mine=mine)


@app.post("/api/shortage")
def shortage_request():
    data = body_data()
    isbn = (data.get("isbn") or "").strip()
    title = (data.get("title") or "").strip()
    publisher = (data.get("publisher") or "").strip()
    try:
        qty = int(data.get("qty", 1))
    except (TypeError, ValueError):
        qty = 0
    if qty < 1:
        return fail("需求数量必须大于0")
    if isbn:
        known = query("SELECT title, publisher_id FROM book WHERE isbn=%s", (isbn,), one=True)
        if known:
            title = known["title"]
            pub = query("SELECT name FROM publisher WHERE publisher_id=%s",
                        (known["publisher_id"],), one=True)
            publisher = pub["name"] if pub else publisher
    if not title:
        return fail("请填写书名")
    supplier = None
    if isbn:
        row = query("SELECT supplier_id FROM supplier_book WHERE isbn=%s "
                    "ORDER BY supply_price LIMIT 1", (isbn,), one=True)
        supplier = row["supplier_id"] if row else None
    try:
        execute("INSERT INTO shortage(isbn,title,publisher,supplier_id,qty,status,customer_id) "
                "VALUES(%s,%s,%s,%s,%s,'open',%s)",
                (isbn or None, title, publisher or None, supplier, qty,
                 g.user["customer_id"] if g.user else None))
        return ok(message="缺书登记成功，到货后将通知您")
    except pymysql.err.IntegrityError as err:
        if err.args[0] == 1062:
            return fail("该书已有未完成的缺书登记，无需重复提交", type="info")
        raise


# ---------------------------------------------------------------- 管理端 API
@app.post("/api/admin/login")
def admin_login():
    data = body_data()
    username = data.get("username") or ""
    password = data.get("password") or ""
    if username == ADMIN_USER and secrets.compare_digest(password, ADMIN_PASSWORD):
        session["admin"] = True
        return ok(message="管理员登录成功", next=safe_next(data.get("next")))
    return fail("管理员账号或密码错误")


@app.post("/api/admin/logout")
def admin_logout():
    session.pop("admin", None)
    return ok()


@app.get("/api/admin/dashboard")
@admin_required
def admin_dashboard():
    stats = {
        "books": query("SELECT COUNT(*) AS c FROM book", one=True)["c"],
        "customers": query("SELECT COUNT(*) AS c FROM customer", one=True)["c"],
        "pending": query("SELECT COUNT(*) AS c FROM orders WHERE status='pending'", one=True)["c"],
        "shortages": query("SELECT COUNT(*) AS c FROM shortage WHERE status IN ('open','ordered')",
                           one=True)["c"],
        "lowstock": query("SELECT COUNT(*) AS c FROM v_stock_alert", one=True)["c"],
        "revenue": query("SELECT IFNULL(SUM(total_amount),0) AS s FROM orders "
                         "WHERE status IN ('paid','shipped','completed')", one=True)["s"],
    }
    recent = query("SELECT * FROM v_order_summary ORDER BY order_date DESC LIMIT 8")
    sales = query("SELECT * FROM v_sales_by_book ORDER BY revenue DESC LIMIT 6")
    alerts = query("SELECT * FROM v_stock_alert ORDER BY short_qty DESC LIMIT 8")
    return ok(stats=stats, recent=recent, sales=sales, alerts=alerts)


@app.get("/api/admin/books")
@admin_required
def admin_books():
    q = (request.args.get("q") or "").strip()
    if q:
        rows = query("SELECT * FROM v_book_catalog WHERE title LIKE %s OR isbn LIKE %s "
                     "ORDER BY isbn", (f"%{q}%", f"%{q}%"))
    else:
        rows = query("SELECT * FROM v_book_catalog ORDER BY isbn")
    publishers = query("SELECT * FROM publisher ORDER BY name")
    series = query("SELECT * FROM book_series ORDER BY series_name")
    return ok(books=rows, publishers=publishers, series=series, q=q)


@app.post("/api/admin/books/add")
@admin_required
def admin_book_add():
    f = body_data()
    isbn = (f.get("isbn") or "").strip()
    title = (f.get("title") or "").strip()
    if not re.fullmatch(r"\d{13}", isbn):
        return fail("书号必须是13位数字")
    if not title:
        return fail("书名不能为空")
    try:
        price = Decimal(str(f.get("price", "0"))).quantize(Decimal("0.01"))
        if price <= 0:
            raise InvalidOperation
    except InvalidOperation:
        return fail("定价不合法")
    if query("SELECT 1 FROM book WHERE isbn=%s", (isbn,), one=True):
        return fail("该书号已存在")
    authors = [x.strip() for x in re.split(r"[,，]", f.get("authors", "") or "") if x.strip()][:4]
    keywords = [x.strip() for x in re.split(r"[,，]", f.get("keywords", "") or "") if x.strip()][:10]
    series_name = (f.get("series_name") or "").strip()
    try:
        stock_qty = max(0, int(f.get("stock_qty", "0")))
        min_qty = max(0, int(f.get("min_qty", "5")))
    except (TypeError, ValueError):
        return fail("库存数量必须是整数")
    conn = get_db()
    try:
        conn.begin()
        series_id = get_or_create("book_series", "series_id", "series_name", series_name) \
            if series_name else None
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO book(isbn,title,publisher_id,pub_date,price,series_id,toc,"
                "cover_url,description) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (isbn, title, f.get("publisher_id"), f.get("pub_date") or None, price,
                 series_id, f.get("toc") or None, f.get("cover_url") or None,
                 f.get("description") or None))
            for i, name in enumerate(authors, start=1):
                aid = get_or_create("author", "author_id", "name", name)
                cur.execute("INSERT INTO book_author(isbn,author_id,author_order) "
                            "VALUES(%s,%s,%s)", (isbn, aid, i))
            for word in keywords:
                kid = get_or_create("keyword", "keyword_id", "word", word)
                cur.execute("INSERT INTO book_keyword(isbn,keyword_id) VALUES(%s,%s)",
                            (isbn, kid))
            cur.execute("UPDATE stock SET qty=%s, min_qty=%s, location=%s WHERE isbn=%s",
                        (stock_qty, min_qty, f.get("location") or None, isbn))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return ok(message=f"《{title}》入库成功")


@app.get("/api/admin/books/<isbn>")
@admin_required
def admin_book_edit_view(isbn):
    book = query("SELECT * FROM v_book_catalog WHERE isbn=%s", (isbn,), one=True)
    if not book:
        return fail("页面或资源不存在", 404)
    publishers = query("SELECT * FROM publisher ORDER BY name")
    logs = query("SELECT * FROM stock_log WHERE isbn=%s ORDER BY log_time DESC LIMIT 10", (isbn,))
    return ok(book=book, publishers=publishers, logs=logs)


@app.post("/api/admin/books/<isbn>")
@admin_required
def admin_book_edit(isbn):
    if not query("SELECT 1 FROM book WHERE isbn=%s", (isbn,), one=True):
        return fail("页面或资源不存在", 404)
    f = body_data()
    try:
        price = Decimal(str(f.get("price", "0"))).quantize(Decimal("0.01"))
        if price <= 0:
            raise InvalidOperation
    except InvalidOperation:
        return fail("定价不合法")
    try:
        min_qty = max(0, int(f.get("min_qty", 5)))
    except (TypeError, ValueError):
        return fail("库存数量必须是整数")
    execute("UPDATE book SET title=%s, publisher_id=%s, pub_date=%s, price=%s, "
            "toc=%s, description=%s WHERE isbn=%s",
            (f.get("title"), f.get("publisher_id"), f.get("pub_date") or None,
             price, f.get("toc") or None, f.get("description") or None, isbn))
    execute("UPDATE stock SET min_qty=%s, location=%s WHERE isbn=%s",
            (min_qty, f.get("location") or None, isbn))
    return ok(message="书目信息已更新")


@app.post("/api/admin/books/<isbn>/stock")
@admin_required
def admin_stock_adjust(isbn):
    try:
        delta = int(body_data().get("delta", "0"))
    except (TypeError, ValueError):
        delta = 0
    try:
        execute("CALL sp_adjust_stock(%s,%s,%s)",
                (isbn, delta, body_data().get("reason") or "manual"))
        return ok(message=f"库存调整 {delta:+d} 完成")
    except pymysql.MySQLError as err:
        return fail(f"库存调整失败：{err.args[1]}")


@app.get("/api/admin/suppliers")
@admin_required
def admin_suppliers_view():
    suppliers = query("SELECT * FROM supplier ORDER BY supplier_id")
    supplies = query("SELECT * FROM v_supplier_supply ORDER BY supplier_id, isbn")
    books = query("SELECT isbn, title FROM book ORDER BY title")
    return ok(suppliers=suppliers, supplies=supplies, books=books)


@app.post("/api/admin/suppliers")
@admin_required
def admin_suppliers():
    f = body_data()
    name = (f.get("name") or "").strip()
    if not name:
        return fail("供应商名称不能为空")
    try:
        execute("INSERT INTO supplier(name,contact,phone,email,address) VALUES(%s,%s,%s,%s,%s)",
                (name, f.get("contact") or None,
                 f.get("phone") or None, f.get("email") or None, f.get("address") or None))
        return ok(message="供应商已新增")
    except pymysql.err.IntegrityError:
        return fail("供应商名称已存在")


@app.post("/api/admin/suppliers/supply")
@admin_required
def admin_supply_add():
    f = body_data()
    try:
        price = Decimal(str(f.get("supply_price", "0"))).quantize(Decimal("0.01"))
        lead = max(0, int(f.get("lead_days", "5") or 5))
    except (InvalidOperation, ValueError, TypeError):
        return fail("供货价或供货周期不合法")
    execute("INSERT INTO supplier_book(supplier_id,isbn,supply_price,lead_days) "
            "VALUES(%s,%s,%s,%s) ON DUPLICATE KEY UPDATE supply_price=%s, lead_days=%s",
            (f.get("supplier_id"), f.get("isbn"), price, lead, price, lead))
    return ok(message="供货信息已保存")


@app.get("/api/admin/shortages")
@admin_required
def admin_shortages():
    shortages = query("SELECT * FROM v_open_shortage ORDER BY reg_date DESC, shortage_id DESC")
    suppliers = query("SELECT * FROM supplier ORDER BY name")
    pos = query(
        "SELECT po.*, sp.name AS supplier_name, "
        "(SELECT COUNT(*) FROM purchase_item pi WHERE pi.po_id=po.po_id) AS item_kinds, "
        "(SELECT IFNULL(SUM(qty),0) FROM purchase_item pi WHERE pi.po_id=po.po_id) AS total_qty "
        "FROM purchase_order po JOIN supplier sp ON sp.supplier_id=po.supplier_id "
        "ORDER BY po.po_id DESC")
    items = query("SELECT pi.*, b.title FROM purchase_item pi JOIN book b ON b.isbn=pi.isbn "
                  "ORDER BY pi.po_id DESC, pi.isbn")
    return ok(shortages=shortages, suppliers=suppliers, pos=pos, items=items)


@app.post("/api/admin/shortages/purchase")
@admin_required
def admin_create_purchase():
    try:
        po_id = call_proc("sp_generate_purchase", (body_data().get("supplier_id"),))
        return ok(po_id=po_id, message=f"采购单 #{po_id} 已生成")
    except pymysql.MySQLError as err:
        return fail(f"生成采购单失败：{err.args[1]}")


@app.post("/api/admin/purchases/<int:po_id>/receive")
@admin_required
def admin_receive_purchase(po_id):
    try:
        execute("CALL sp_receive_purchase(%s)", (po_id,))
        return ok(message=f"采购单 #{po_id} 已入库，缺书登记同步关闭")
    except pymysql.MySQLError as err:
        return fail(f"入库失败：{err.args[1]}")


@app.get("/api/admin/orders")
@admin_required
def admin_orders():
    status = request.args.get("status", "")
    if status in ("pending", "paid", "shipped", "completed", "cancelled"):
        rows = query("SELECT * FROM v_order_summary WHERE status=%s ORDER BY order_date DESC",
                     (status,))
    else:
        rows = query("SELECT * FROM v_order_summary ORDER BY order_date DESC")
    return ok(orders=rows, status=status)


@app.post("/api/admin/orders/<int:order_id>/ship")
@admin_required
def admin_ship(order_id):
    f = body_data()
    try:
        execute("CALL sp_ship_order(%s,%s,%s)",
                (order_id, f.get("carrier") or None, f.get("tracking_no") or None))
        return ok(message=f"订单 #{order_id} 已发货，库存已扣减")
    except pymysql.MySQLError as err:
        return fail(f"发货失败：{err.args[1]}")


@app.get("/api/admin/customers")
@admin_required
def admin_customers():
    customers = query("SELECT * FROM v_customer_account ORDER BY customer_id")
    levels = query("SELECT * FROM credit_level ORDER BY level")
    return ok(customers=customers, levels=levels)


@app.post("/api/admin/customers/<int:customer_id>/topup")
@admin_required
def admin_customer_topup(customer_id):
    try:
        amount = Decimal(str(body_data().get("amount", "0"))).quantize(Decimal("0.01"))
        execute("CALL sp_topup(%s,%s,%s)", (customer_id, amount, "书店确认收款"))
        return ok(message="客户余额已增加")
    except (InvalidOperation, pymysql.MySQLError) as err:
        msg = err.args[1] if isinstance(err, pymysql.MySQLError) else "金额不合法"
        return fail(f"充值失败：{msg}")


@app.post("/api/admin/customers/<int:customer_id>/credit")
@admin_required
def admin_customer_credit(customer_id):
    try:
        execute("CALL sp_set_credit_level(%s,%s)",
                (customer_id, body_data().get("level")))
        return ok(message="信用等级已调整")
    except pymysql.MySQLError as err:
        return fail(f"调整失败：{err.args[1]}")


# ---------------------------------------------------------------- React 单页应用入口
@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def spa(path):
    if path.startswith("api/") or path == "api":
        return fail("页面或资源不存在", 404)
    dist = os.path.join(app.static_folder, "dist")
    if not os.path.isfile(os.path.join(dist, "index.html")):
        return "前端未构建：请先 cd app/frontend && npm install && npm run build", 503
    return send_from_directory(dist, "index.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
