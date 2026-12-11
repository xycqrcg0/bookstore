"""数据库约束、存储过程与事务的自动化测试（独立测试数据，运行后清理）"""
import json
import os
import pymysql

CFG = dict(host="127.0.0.1", port=10006, user="root", password="123456",
           database="bookstore", charset="utf8mb4", autocommit=True,
           cursorclass=pymysql.cursors.DictCursor)

TEST_ISBN = "9990000000001"
TEST_TITLE = "测试约束书"
passed = failed = 0


def check(name, fn):
    global passed, failed
    try:
        fn()
        print(f"PASS  {name}")
        passed += 1
    except AssertionError as exc:
        print(f"FAIL  {name}: {exc}")
        failed += 1


def expect_error(sql, args, code):
    try:
        with CONN.cursor() as cur:
            cur.execute(sql, args)
    except pymysql.MySQLError as exc:
        assert exc.args[0] == code, f"期望错误码 {code}，实际 {exc.args[0]}: {exc.args[1]}"
        return
    raise AssertionError(f"期望错误码 {code}，但语句执行成功")


CONN = pymysql.connect(**CFG)
TEST_CUSTOMER = None

try:
    # 准备测试书目（触发器自动建库存）
    with CONN.cursor() as cur:
        cur.execute("DELETE FROM shortage WHERE isbn=%s", (TEST_ISBN,))
        cur.execute("DELETE FROM book WHERE isbn=%s", (TEST_ISBN,))
        cur.execute("INSERT INTO book(isbn,title,publisher_id,price) VALUES(%s,%s,1,10.00)",
                    (TEST_ISBN, TEST_TITLE))
        cur.execute("UPDATE stock SET qty=0, min_qty=1 WHERE isbn=%s", (TEST_ISBN,))

    def author_limit():
        with CONN.cursor() as cur:
            for i in range(1, 5):
                cur.execute("INSERT INTO book_author(isbn,author_id,author_order) VALUES(%s,%s,%s)",
                            (TEST_ISBN, i, i))
        expect_error("INSERT INTO book_author(isbn,author_id,author_order) VALUES(%s,%s,%s)",
                     (TEST_ISBN, 5, 5), 1644)
    check("每本书最多4位作者（触发器）", author_limit)

    def keyword_limit():
        with CONN.cursor() as cur:
            for i in range(1, 11):
                cur.execute("INSERT INTO book_keyword(isbn,keyword_id) VALUES(%s,%s)", (TEST_ISBN, i))
        expect_error("INSERT INTO book_keyword(isbn,keyword_id) VALUES(%s,%s)",
                     (TEST_ISBN, 11), 1644)
    check("每本书最多10个关键字（触发器）", keyword_limit)

    def stock_negative():
        expect_error("UPDATE stock SET qty=-1 WHERE isbn=%s", (TEST_ISBN,), 3819)
    check("库存非负（CHECK 约束）", stock_negative)

    def open_shortage_unique():
        with CONN.cursor() as cur:
            cur.execute("INSERT INTO shortage(isbn,title,qty,status) VALUES(%s,%s,1,'open')",
                        (TEST_ISBN, TEST_TITLE))
        expect_error("INSERT INTO shortage(isbn,title,qty,status) VALUES(%s,%s,1,'open')",
                     (TEST_ISBN, TEST_TITLE), 1062)
    check("同一书号只允许一条未完成缺书登记（生成列唯一索引）", open_shortage_unique)

    with CONN.cursor() as cur:
        cur.execute("CALL sp_register_customer(%s,%s,%s,NULL,NULL,NULL,@id)",
                    ("test_case_user", "x", "测试客户"))
        cur.execute("SELECT @id AS id")
        TEST_CUSTOMER = cur.fetchone()["id"]
        cur.execute("SELECT COUNT(*) AS c FROM customer WHERE customer_id=%s", (TEST_CUSTOMER,))
        assert cur.fetchone()["c"] == 1

    def invalid_order_rollback():
        with CONN.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM orders")
            before = cur.fetchone()["c"]
            bad = json.dumps([{"isbn": "9990000000002", "qty": 1}])
            try:
                cur.execute("CALL sp_place_order(%s,%s,%s,@oid)",
                            (TEST_CUSTOMER, "测试地址", bad))
            except pymysql.MySQLError as exc:
                assert exc.args[0] == 1644
            else:
                raise AssertionError("无效书号未被拒绝")
            cur.execute("SELECT COUNT(*) AS c FROM orders")
            assert cur.fetchone()["c"] == before, "失败订单未回滚"
    check("下单失败回滚（无效书号）", invalid_order_rollback)

    def credit_limit():
        with CONN.cursor() as cur:
            items = json.dumps([{"isbn": "9787115428028", "qty": 1}])  # 128元
            cur.execute("CALL sp_place_order(%s,%s,%s,@oid)",
                        (TEST_CUSTOMER, "测试地址", items))
            cur.execute("SELECT @oid AS oid")
            oid = cur.fetchone()["oid"]
        expect_error("CALL sp_pay_order(%s)", (oid,), 1644)
        with CONN.cursor() as cur:
            cur.execute("SELECT status FROM orders WHERE order_id=%s", (oid,))
            assert cur.fetchone()["status"] == "pending"
            cur.execute("SELECT balance FROM customer WHERE customer_id=%s", (TEST_CUSTOMER,))
            assert cur.fetchone()["balance"] == 0
            cur.execute("SELECT @oid := %s", (oid,))
        # 未付款订单不能发货
        expect_error("CALL sp_ship_order(%s,'测试','T1')", (oid,), 1644)
        with CONN.cursor() as cur:
            cur.execute("CALL sp_cancel_order(%s)", (oid,))
        return oid
    check("一级信用不可透支，未付款订单不可发货", credit_limit)

    def shortage_auto():
        with CONN.cursor() as cur:
            cur.execute("DELETE FROM shortage WHERE isbn=%s", (TEST_ISBN,))
            items = json.dumps([{"isbn": TEST_ISBN, "qty": 2}])
            cur.execute("CALL sp_place_order(%s,%s,%s,@oid)",
                        (TEST_CUSTOMER, "测试地址", items))
            cur.execute("SELECT @oid AS oid")
            oid = cur.fetchone()["oid"]
            cur.execute("SELECT qty,status FROM shortage WHERE isbn=%s", (TEST_ISBN,))
            row = cur.fetchone()
            assert row and row["qty"] == 2 and row["status"] == "open", "缺书未自动登记"
            cur.execute("CALL sp_cancel_order(%s)", (oid,))
    check("库存不足时自动登记缺书", shortage_auto)

    def pay_and_ship_once():
        with CONN.cursor() as cur:
            cur.execute("CALL sp_topup(%s,100,'测试充值')", (TEST_CUSTOMER,))
            cur.execute("UPDATE stock SET qty=5 WHERE isbn=%s", (TEST_ISBN,))
            items = json.dumps([{"isbn": TEST_ISBN, "qty": 1}])
            cur.execute("CALL sp_place_order(%s,%s,%s,@oid)",
                        (TEST_CUSTOMER, "测试地址", items))
            cur.execute("SELECT @oid AS oid")
            oid = cur.fetchone()["oid"]
            cur.execute("CALL sp_pay_order(%s)", (oid,))
            cur.execute("CALL sp_ship_order(%s,'测试快递','T100')", (oid,))
            cur.execute("SELECT qty FROM stock WHERE isbn=%s", (TEST_ISBN,))
            assert cur.fetchone()["qty"] == 4
            cur.execute("SELECT reason FROM stock_log WHERE isbn=%s ORDER BY log_id DESC LIMIT 1",
                        (TEST_ISBN,))
            assert cur.fetchone()["reason"] == "sale"
        expect_error("CALL sp_ship_order(%s,'测试','T101')", (oid,), 1644)
        expect_error("CALL sp_pay_order(%s)", (oid,), 1644)
        with CONN.cursor() as cur:
            cur.execute("UPDATE stock SET qty=qty+1 WHERE isbn=%s", (TEST_ISBN,))
    check("付款扣余额、发货扣库存且订单不可重复发货/付款", pay_and_ship_once)
finally:
    with CONN.cursor() as cur:
        cur.execute("DELETE FROM shortage WHERE isbn=%s", (TEST_ISBN,))
        if TEST_CUSTOMER:
            cur.execute("DELETE FROM orders WHERE customer_id=%s", (TEST_CUSTOMER,))
            cur.execute("DELETE FROM customer WHERE customer_id=%s", (TEST_CUSTOMER,))
        cur.execute("DELETE FROM book WHERE isbn=%s", (TEST_ISBN,))
    CONN.close()

print(f"\n结果：{passed} 通过，{failed} 失败")
raise SystemExit(1 if failed else 0)