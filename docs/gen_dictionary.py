"""从 information_schema 生成数据字典 Markdown 表"""
import pymysql

MEANING = {
    ("credit_level", "level"): "信用等级（1-5）",
    ("credit_level", "level_name"): "等级名称",
    ("credit_level", "discount"): "折扣率，0.10 表示 9 折",
    ("credit_level", "allow_defer"): "是否允许先发书后付款",
    ("credit_level", "credit_limit"): "可透支额度，NULL 表示无限制",
    ("customer", "customer_id"): "客户编号",
    ("customer", "login_id"): "网上登录 ID",
    ("customer", "password_hash"): "口令哈希（Werkzeug PBKDF2）",
    ("customer", "name"): "客户名称",
    ("customer", "phone"): "联系电话",
    ("customer", "email"): "电子邮箱",
    ("customer", "address"): "默认收货地址",
    ("customer", "balance"): "账户余额，可为负（信用透支）",
    ("customer", "credit_level"): "信用等级",
    ("customer", "total_spent"): "累计购书金额",
    ("customer", "created_at"): "注册时间",
    ("publisher", "publisher_id"): "出版社编号",
    ("publisher", "name"): "出版社名称",
    ("publisher", "contact"): "联系人",
    ("publisher", "phone"): "联系电话",
    ("publisher", "email"): "电子邮箱",
    ("publisher", "address"): "地址",
    ("author", "author_id"): "作者编号",
    ("author", "name"): "作者姓名",
    ("author", "bio"): "作者简介",
    ("book_series", "series_id"): "丛书编号",
    ("book_series", "series_name"): "丛书名称",
    ("book_series", "description"): "丛书说明",
    ("book", "isbn"): "13 位书号",
    ("book", "title"): "书名",
    ("book", "publisher_id"): "出版社",
    ("book", "pub_date"): "出版日期",
    ("book", "price"): "定价",
    ("book", "series_id"): "所属丛书，可空",
    ("book", "toc"): "目录（可选）",
    ("book", "cover_url"): "封皮 URL（可选）",
    ("book", "description"): "内容简介",
    ("book", "created_at"): "书目建立时间",
    ("book_author", "isbn"): "书号",
    ("book_author", "author_id"): "作者",
    ("book_author", "author_order"): "作者顺序 1-4",
    ("keyword", "keyword_id"): "关键字编号",
    ("keyword", "word"): "关键字",
    ("book_keyword", "isbn"): "书号",
    ("book_keyword", "keyword_id"): "关键字",
    ("stock", "isbn"): "书号",
    ("stock", "qty"): "存货量",
    ("stock", "min_qty"): "最低存货量（预警线）",
    ("stock", "location"): "库存存放位置",
    ("stock_log", "log_id"): "流水号",
    ("stock_log", "isbn"): "书号",
    ("stock_log", "change_qty"): "变动量，正入负出",
    ("stock_log", "qty_after"): "变动后库存",
    ("stock_log", "reason"): "变动原因：sale/purchase/adjust",
    ("stock_log", "log_time"): "变动时间",
    ("supplier", "supplier_id"): "供应商编号",
    ("supplier", "name"): "供应商名称",
    ("supplier", "contact"): "联系人",
    ("supplier", "phone"): "联系电话",
    ("supplier", "email"): "电子邮箱",
    ("supplier", "address"): "地址",
    ("supplier_book", "supplier_id"): "供应商",
    ("supplier_book", "isbn"): "书号",
    ("supplier_book", "supply_price"): "供货价",
    ("supplier_book", "lead_days"): "供货周期（天）",
    ("shortage", "shortage_id"): "登记编号",
    ("shortage", "isbn"): "书号，手工登记可空",
    ("shortage", "title"): "书名",
    ("shortage", "publisher"): "出版社名称快照",
    ("shortage", "supplier_id"): "建议供应商",
    ("shortage", "qty"): "需求数量",
    ("shortage", "reg_date"): "登记日期",
    ("shortage", "status"): "状态：open/ordered/closed/cancelled",
    ("shortage", "customer_id"): "登记客户",
    ("shortage", "open_flag"): "生成列：未完成=1，完成=NULL",
    ("purchase_order", "po_id"): "采购单号",
    ("purchase_order", "supplier_id"): "供应商",
    ("purchase_order", "order_date"): "采购日期",
    ("purchase_order", "status"): "状态：created/received/cancelled",
    ("purchase_order", "total_amount"): "采购金额",
    ("purchase_order", "received_at"): "入库时间",
    ("purchase_item", "po_id"): "采购单号",
    ("purchase_item", "isbn"): "书号",
    ("purchase_item", "qty"): "采购数量",
    ("purchase_item", "unit_price"): "采购单价",
    ("orders", "order_id"): "订单号",
    ("orders", "customer_id"): "客户",
    ("orders", "order_date"): "下单时间",
    ("orders", "status"): "状态：pending/paid/shipped/completed/cancelled",
    ("orders", "total_amount"): "订单金额",
    ("orders", "ship_address"): "收货地址快照",
    ("orders", "paid_at"): "付款时间",
    ("orders", "shipped_at"): "发货时间",
    ("order_item", "order_id"): "订单号",
    ("order_item", "isbn"): "书号",
    ("order_item", "qty"): "数量",
    ("order_item", "unit_price"): "定价快照",
    ("order_item", "discount"): "折扣快照",
    ("order_item", "subtotal"): "小计金额",
    ("shipment", "shipment_id"): "发货编号",
    ("shipment", "order_id"): "订单号",
    ("shipment", "ship_date"): "发货日期",
    ("shipment", "carrier"): "承运商",
    ("shipment", "tracking_no"): "运单号",
    ("shipment", "status"): "发货状态",
    ("account_txn", "txn_id"): "流水号",
    ("account_txn", "customer_id"): "客户",
    ("account_txn", "txn_type"): "类型：topup/pay/refund",
    ("account_txn", "amount"): "金额，正数入账、负数扣款",
    ("account_txn", "balance_after"): "变动后余额",
    ("account_txn", "order_id"): "关联订单",
    ("account_txn", "txn_time"): "发生时间",
    ("account_txn", "note"): "备注",
}

conn = pymysql.connect(host="127.0.0.1", port=10006, user="root", password="123456",
                       database="bookstore", charset="utf8mb4",
                       cursorclass=pymysql.cursors.DictCursor)
with conn.cursor() as cur:
    cur.execute("""
        SELECT c.table_name AS table_name, c.column_name AS column_name,
               c.column_type AS column_type, c.is_nullable AS is_nullable,
               c.column_key AS column_key, c.column_default AS column_default,
               c.extra AS extra, c.column_comment AS column_comment
        FROM information_schema.columns c
        JOIN information_schema.tables t
          ON t.table_schema=c.table_schema AND t.table_name=c.table_name
        WHERE c.table_schema='bookstore' AND t.table_type='BASE TABLE'
        ORDER BY c.table_name, c.ordinal_position""")
    rows = cur.fetchall()
    cur.execute("""
        SELECT table_name AS tn, column_name AS cn FROM information_schema.key_column_usage
        WHERE table_schema='bookstore' AND referenced_table_name IS NOT NULL""")
    fks = {(r["tn"], r["cn"]) for r in cur.fetchall()}

print("| 表 | 字段 | 类型 | 可空 | 键/约束 | 默认 | 说明 |")
print("|---|---|---|---|---|---|---|")
for r in rows:
    key = ""
    if r["column_key"] == "PRI":
        key = "PK"
    elif r["column_key"] == "UNI":
        key = "UQ"
    if (r["table_name"], r["column_name"]) in fks:
        key = (key + ",FK").strip(",")
    if not key and r["column_key"] == "MUL":
        key = "IDX"
    if r["extra"] == "auto_increment":
        key = (key + ",AI").strip(",")
    if "GENERATED" in (r["extra"] or "") and r["column_name"] == "open_flag":
        key = (key + ",GEN").strip(",")
    default = "" if r["column_default"] is None else str(r["column_default"])
    meaning = MEANING.get((r["table_name"], r["column_name"])) or r["column_comment"] or ""
    print(f"| {r['table_name']} | {r['column_name']} | {r['column_type']} | "
          f"{'是' if r['is_nullable'] == 'YES' else '否'} | {key or '—'} | "
          f"{default or '—'} | {meaning} |")
conn.close()