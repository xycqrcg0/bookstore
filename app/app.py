"""网上书店管理系统 —— Flask 演示应用（MySQL 8+）"""
import json
import os
import re
import secrets
from decimal import Decimal, InvalidOperation
from functools import wraps

import pymysql
from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)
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

app = Flask(__name__)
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


# ---------------------------------------------------------------- 会话与模板
@app.before_request
def load_session_user():
    g.user = None
    if "uid" in session:
        g.user = query("SELECT * FROM v_customer_account WHERE customer_id=%s",
                       (session["uid"],), one=True)
    g.admin = bool(session.get("admin"))


@app.context_processor
def inject_globals():
    return {
        "user": g.get("user"),
        "is_admin": g.get("admin", False),
        "cart_count": sum(session.get("cart", {}).values()),
    }


@app.errorhandler(pymysql.MySQLError)
def handle_db_error(err):
    app.logger.warning("DB error: %s", err)
    msg = err.args[1] if len(err.args) > 1 else str(err)
    flash(f"数据库操作失败：{msg}", "error")
    return redirect(request.referrer or url_for("index"))


@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="页面或资源不存在"), 404


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not g.admin:
            return redirect(url_for("admin_login", next=request.path))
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


# ---------------------------------------------------------------- 顾客端
@app.route("/")
def index():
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
        books = query(f"SELECT * FROM v_book_catalog WHERE {where} ORDER BY title", args)
    else:
        books = query("SELECT * FROM v_book_catalog ORDER BY title LIMIT 24")
    return render_template("index.html", books=books, q=q, field=field)


@app.route("/book/<isbn>")
def book_detail(isbn):
    book = query("SELECT * FROM v_book_catalog WHERE isbn=%s", (isbn,), one=True)
    if not book:
        abort(404)
    suppliers = query("SELECT * FROM v_supplier_supply WHERE isbn=%s ORDER BY supply_price", (isbn,))
    return render_template("book.html", book=book, suppliers=suppliers)


@app.post("/cart/add")
def cart_add():
    isbn = (request.form.get("isbn") or "").strip()
    try:
        qty = int(request.form.get("qty", 1))
    except ValueError:
        qty = 0
    book = query("SELECT isbn, title FROM book WHERE isbn=%s", (isbn,), one=True)
    if not book or qty < 1 or qty > 99:
        flash("书号或数量不合法", "error")
        return redirect(request.referrer or url_for("index"))
    cart = get_cart()
    cart[isbn] = min(99, cart.get(isbn, 0) + qty)
    session["cart"] = cart
    flash(f"《{book['title']}》已加入购物车", "success")
    return redirect(request.referrer or url_for("index"))


@app.post("/cart/remove")
def cart_remove():
    cart = get_cart()
    cart.pop(request.form.get("isbn"), None)
    session["cart"] = cart
    return redirect(url_for("cart_view"))


@app.route("/cart")
def cart_view():
    items, total = cart_details()
    return render_template("cart.html", items=items, total=total)


@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    items, total = cart_details()
    if not items:
        flash("购物车为空", "info")
        return redirect(url_for("index"))
    if request.method == "POST":
        address = (request.form.get("address") or "").strip()
        if not address:
            flash("请填写收货地址", "error")
            return render_template("checkout.html", items=items, total=total,
                                   address=address)
        payload = json.dumps([{"isbn": i["isbn"], "qty": i["qty"]} for i in items])
        order_id = call_proc("sp_place_order", (g.user["customer_id"], address, payload))
        session["cart"] = {}
        flash(f"下单成功，订单号 #{order_id}。库存不足的书目已自动登记缺书。", "success")
        return redirect(url_for("order_detail", order_id=order_id))
    return render_template("checkout.html", items=items, total=total,
                           address=g.user.get("address") or "")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        login_id = (request.form.get("login_id") or "").strip()
        password = request.form.get("password") or ""
        name = (request.form.get("name") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        email = (request.form.get("email") or "").strip()
        address = (request.form.get("address") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,30}", login_id):
            flash("登录ID需为3-30位字母、数字或下划线", "error")
        elif len(password) < 6:
            flash("密码至少6位", "error")
        elif not name:
            flash("请填写客户名称", "error")
        else:
            cid = call_proc("sp_register_customer",
                            (login_id, generate_password_hash(password), name, phone, email, address))
            session["uid"] = cid
            flash("注册成功，已按一级信用等级开户", "success")
            return redirect(url_for("index"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        login_id = (request.form.get("login_id") or "").strip()
        password = request.form.get("password") or ""
        row = query("SELECT customer_id, password_hash, name FROM customer WHERE login_id=%s",
                    (login_id,), one=True)
        if row and check_password_hash(row["password_hash"], password):
            session["uid"] = row["customer_id"]
            flash(f"欢迎回来，{row['name']}", "success")
            return redirect(safe_next(request.args.get("next")) or url_for("index"))
        flash("登录ID或密码错误", "error")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.pop("uid", None)
    return redirect(url_for("index"))


@app.route("/orders")
@login_required
def orders():
    rows = query("SELECT * FROM v_order_summary WHERE customer_id=%s ORDER BY order_date DESC",
                 (g.user["customer_id"],))
    txns = query("SELECT * FROM account_txn WHERE customer_id=%s ORDER BY txn_time DESC LIMIT 8",
                 (g.user["customer_id"],))
    return render_template("orders.html", orders=rows, txns=txns)


@app.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    order = query("SELECT * FROM v_order_summary WHERE order_id=%s AND customer_id=%s",
                  (order_id, g.user["customer_id"]), one=True)
    if not order:
        abort(404)
    items = query("SELECT oi.*, b.title FROM order_item oi JOIN book b ON b.isbn=oi.isbn "
                  "WHERE oi.order_id=%s", (order_id,))
    return render_template("order_detail.html", order=order, items=items)


@app.post("/orders/<int:order_id>/pay")
@login_required
def pay_order(order_id):
    order = query("SELECT * FROM orders WHERE order_id=%s AND customer_id=%s",
                  (order_id, g.user["customer_id"]), one=True)
    if not order:
        abort(404)
    try:
        execute("CALL sp_pay_order(%s)", (order_id,))
        flash("支付成功", "success")
    except pymysql.MySQLError as err:
        flash(f"支付失败：{err.args[1]}", "error")
    return redirect(url_for("order_detail", order_id=order_id))


@app.post("/orders/<int:order_id>/cancel")
@login_required
def cancel_order(order_id):
    order = query("SELECT * FROM orders WHERE order_id=%s AND customer_id=%s",
                  (order_id, g.user["customer_id"]), one=True)
    if not order:
        abort(404)
    try:
        execute("CALL sp_cancel_order(%s)", (order_id,))
        flash("订单已取消", "info")
    except pymysql.MySQLError as err:
        flash(f"取消失败：{err.args[1]}", "error")
    return redirect(url_for("order_detail", order_id=order_id))


@app.post("/topup")
@login_required
def topup_self():
    try:
        amount = Decimal(request.form.get("amount", "0")).quantize(Decimal("0.01"))
    except InvalidOperation:
        amount = Decimal("0")
    if amount <= 0:
        flash("充值金额不合法", "error")
    else:
        execute("CALL sp_topup(%s, %s, %s)", (g.user["customer_id"], amount, "客户在线充值"))
        flash(f"充值 {amount:.2f} 元成功", "success")
    return redirect(url_for("orders"))


@app.route("/shortage", methods=["GET", "POST"])
def shortage_request():
    if request.method == "POST":
        isbn = (request.form.get("isbn") or "").strip()
        title = (request.form.get("title") or "").strip()
        publisher = (request.form.get("publisher") or "").strip()
        try:
            qty = int(request.form.get("qty", 1))
        except ValueError:
            qty = 0
        if qty < 1:
            flash("需求数量必须大于0", "error")
            return redirect(url_for("shortage_request"))
        if isbn:
            known = query("SELECT title, publisher_id FROM book WHERE isbn=%s", (isbn,), one=True)
            if known:
                title = known["title"]
                pub = query("SELECT name FROM publisher WHERE publisher_id=%s",
                            (known["publisher_id"],), one=True)
                publisher = pub["name"] if pub else publisher
        if not title:
            flash("请填写书名", "error")
            return redirect(url_for("shortage_request"))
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
            flash("缺书登记成功，到货后将通知您", "success")
        except pymysql.err.IntegrityError as err:
            if err.args[0] == 1062:
                flash("该书已有未完成的缺书登记，无需重复提交", "info")
            else:
                raise
        return redirect(url_for("shortage_request"))
    mine = query("SELECT * FROM v_open_shortage WHERE customer_id=%s ORDER BY reg_date DESC",
                 (g.user["customer_id"],)) if g.user else []
    return render_template("shortage.html", mine=mine)


# ---------------------------------------------------------------- 管理端
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if (request.form.get("username") == ADMIN_USER
                and secrets.compare_digest(request.form.get("password", ""), ADMIN_PASSWORD)):
            session["admin"] = True
            return redirect(safe_next(request.args.get("next")) or url_for("admin_dashboard"))
        flash("管理员账号或密码错误", "error")
    return render_template("admin_login.html")


@app.post("/admin/logout")
def admin_logout():
    session.pop("admin", None)
    return redirect(url_for("index"))


@app.route("/admin")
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
    return render_template("admin/dashboard.html", stats=stats, recent=recent,
                           sales=sales, alerts=alerts)


@app.route("/admin/books")
@admin_required
def admin_books():
    q = (request.args.get("q") or "").strip()
    if q:
        books = query("SELECT * FROM v_book_catalog WHERE title LIKE %s OR isbn LIKE %s "
                      "ORDER BY isbn", (f"%{q}%", f"%{q}%"))
    else:
        books = query("SELECT * FROM v_book_catalog ORDER BY isbn")
    publishers = query("SELECT * FROM publisher ORDER BY name")
    series = query("SELECT * FROM book_series ORDER BY series_name")
    return render_template("admin/books.html", books=books, publishers=publishers,
                           series=series, q=q)


@app.post("/admin/books/add")
@admin_required
def admin_book_add():
    f = request.form
    isbn = (f.get("isbn") or "").strip()
    title = (f.get("title") or "").strip()
    if not re.fullmatch(r"\d{13}", isbn):
        flash("书号必须是13位数字", "error")
        return redirect(url_for("admin_books"))
    if not title:
        flash("书名不能为空", "error")
        return redirect(url_for("admin_books"))
    try:
        price = Decimal(f.get("price", "0")).quantize(Decimal("0.01"))
        if price <= 0:
            raise InvalidOperation
    except InvalidOperation:
        flash("定价不合法", "error")
        return redirect(url_for("admin_books"))
    if query("SELECT 1 FROM book WHERE isbn=%s", (isbn,), one=True):
        flash("该书号已存在", "error")
        return redirect(url_for("admin_books"))
    authors = [x.strip() for x in re.split(r"[,，]", f.get("authors", "")) if x.strip()][:4]
    keywords = [x.strip() for x in re.split(r"[,，]", f.get("keywords", "")) if x.strip()][:10]
    series_name = (f.get("series_name") or "").strip()
    try:
        stock_qty = max(0, int(f.get("stock_qty", "0")))
        min_qty = max(0, int(f.get("min_qty", "5")))
    except ValueError:
        flash("库存数量必须是整数", "error")
        return redirect(url_for("admin_books"))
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
        flash(f"《{title}》入库成功", "success")
    except Exception:
        conn.rollback()
        raise
    return redirect(url_for("admin_books"))


@app.route("/admin/books/<isbn>", methods=["GET", "POST"])
@admin_required
def admin_book_edit(isbn):
    book = query("SELECT * FROM v_book_catalog WHERE isbn=%s", (isbn,), one=True)
    if not book:
        abort(404)
    if request.method == "POST":
        f = request.form
        price = Decimal(f.get("price", "0")).quantize(Decimal("0.01"))
        if price <= 0:
            flash("定价不合法", "error")
        else:
            execute("UPDATE book SET title=%s, publisher_id=%s, pub_date=%s, price=%s, "
                    "toc=%s, description=%s WHERE isbn=%s",
                    (f.get("title"), f.get("publisher_id"), f.get("pub_date") or None,
                     price, f.get("toc") or None, f.get("description") or None, isbn))
            execute("UPDATE stock SET min_qty=%s, location=%s WHERE isbn=%s",
                    (max(0, int(f.get("min_qty", 5))), f.get("location") or None, isbn))
            flash("书目信息已更新", "success")
        return redirect(url_for("admin_book_edit", isbn=isbn))
    publishers = query("SELECT * FROM publisher ORDER BY name")
    logs = query("SELECT * FROM stock_log WHERE isbn=%s ORDER BY log_time DESC LIMIT 10", (isbn,))
    return render_template("admin/book_edit.html", book=book, publishers=publishers, logs=logs)


@app.post("/admin/books/<isbn>/stock")
@admin_required
def admin_stock_adjust(isbn):
    try:
        delta = int(request.form.get("delta", "0"))
    except ValueError:
        delta = 0
    try:
        execute("CALL sp_adjust_stock(%s,%s,%s)",
                (isbn, delta, request.form.get("reason") or "manual"))
        flash(f"库存调整 {delta:+d} 完成", "success")
    except pymysql.MySQLError as err:
        flash(f"库存调整失败：{err.args[1]}", "error")
    return redirect(url_for("admin_book_edit", isbn=isbn))


@app.route("/admin/suppliers", methods=["GET", "POST"])
@admin_required
def admin_suppliers():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if not name:
            flash("供应商名称不能为空", "error")
        else:
            try:
                execute("INSERT INTO supplier(name,contact,phone,email,address) "
                        "VALUES(%s,%s,%s,%s,%s)",
                        (name, request.form.get("contact") or None,
                         request.form.get("phone") or None, request.form.get("email") or None,
                         request.form.get("address") or None))
                flash("供应商已新增", "success")
            except pymysql.err.IntegrityError:
                flash("供应商名称已存在", "error")
        return redirect(url_for("admin_suppliers"))
    suppliers = query("SELECT * FROM supplier ORDER BY supplier_id")
    supplies = query("SELECT * FROM v_supplier_supply ORDER BY supplier_id, isbn")
    books = query("SELECT isbn, title FROM book ORDER BY title")
    return render_template("admin/suppliers.html", suppliers=suppliers,
                           supplies=supplies, books=books)


@app.post("/admin/suppliers/supply")
@admin_required
def admin_supply_add():
    try:
        price = Decimal(request.form.get("supply_price", "0")).quantize(Decimal("0.01"))
        lead = max(0, int(request.form.get("lead_days", "5")))
        execute("INSERT INTO supplier_book(supplier_id,isbn,supply_price,lead_days) "
                "VALUES(%s,%s,%s,%s) ON DUPLICATE KEY UPDATE supply_price=%s, lead_days=%s",
                (request.form.get("supplier_id"), request.form.get("isbn"), price, lead,
                 price, lead))
        flash("供货信息已保存", "success")
    except (InvalidOperation, ValueError):
        flash("供货价或供货周期不合法", "error")
    return redirect(url_for("admin_suppliers"))


@app.route("/admin/shortages")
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
    return render_template("admin/shortages.html", shortages=shortages, suppliers=suppliers,
                           pos=pos, items=items)


@app.post("/admin/shortages/purchase")
@admin_required
def admin_create_purchase():
    try:
        po_id = call_proc("sp_generate_purchase", (request.form.get("supplier_id"),))
        flash(f"采购单 #{po_id} 已生成", "success")
    except pymysql.MySQLError as err:
        flash(f"生成采购单失败：{err.args[1]}", "error")
    return redirect(url_for("admin_shortages"))


@app.post("/admin/purchases/<int:po_id>/receive")
@admin_required
def admin_receive_purchase(po_id):
    try:
        execute("CALL sp_receive_purchase(%s)", (po_id,))
        flash(f"采购单 #{po_id} 已入库，缺书登记同步关闭", "success")
    except pymysql.MySQLError as err:
        flash(f"入库失败：{err.args[1]}", "error")
    return redirect(url_for("admin_shortages"))


@app.route("/admin/orders")
@admin_required
def admin_orders():
    status = request.args.get("status", "")
    if status in ("pending", "paid", "shipped", "completed", "cancelled"):
        rows = query("SELECT * FROM v_order_summary WHERE status=%s ORDER BY order_date DESC",
                     (status,))
    else:
        rows = query("SELECT * FROM v_order_summary ORDER BY order_date DESC")
    return render_template("admin/orders.html", orders=rows, status=status)


@app.post("/admin/orders/<int:order_id>/ship")
@admin_required
def admin_ship(order_id):
    try:
        execute("CALL sp_ship_order(%s,%s,%s)",
                (order_id, request.form.get("carrier") or None,
                 request.form.get("tracking_no") or None))
        flash(f"订单 #{order_id} 已发货，库存已扣减", "success")
    except pymysql.MySQLError as err:
        flash(f"发货失败：{err.args[1]}", "error")
    return redirect(url_for("admin_orders"))


@app.route("/admin/customers")
@admin_required
def admin_customers():
    customers = query("SELECT * FROM v_customer_account ORDER BY customer_id")
    levels = query("SELECT * FROM credit_level ORDER BY level")
    return render_template("admin/customers.html", customers=customers, levels=levels)


@app.post("/admin/customers/<int:customer_id>/topup")
@admin_required
def admin_customer_topup(customer_id):
    try:
        amount = Decimal(request.form.get("amount", "0")).quantize(Decimal("0.01"))
        execute("CALL sp_topup(%s,%s,%s)", (customer_id, amount, "书店确认收款"))
        flash("客户余额已增加", "success")
    except (InvalidOperation, pymysql.MySQLError) as err:
        msg = err.args[1] if isinstance(err, pymysql.MySQLError) else "金额不合法"
        flash(f"充值失败：{msg}", "error")
    return redirect(url_for("admin_customers"))


@app.post("/admin/customers/<int:customer_id>/credit")
@admin_required
def admin_customer_credit(customer_id):
    try:
        execute("CALL sp_set_credit_level(%s,%s)",
                (customer_id, request.form.get("level")))
        flash("信用等级已调整", "success")
    except pymysql.MySQLError as err:
        flash(f"调整失败：{err.args[1]}", "error")
    return redirect(url_for("admin_customers"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)