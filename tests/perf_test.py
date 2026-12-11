"""索引性能对比：10万订单表上按客户+状态查询，建索引前后各测5次"""
import random
import statistics
import time

import pymysql

ROOT = dict(host="127.0.0.1", port=10006, user="root", password="123456",
            charset="utf8mb4", autocommit=False, cursorclass=pymysql.cursors.DictCursor)
N_ORDERS = 100000
N_CUSTOMERS = 2000
STATUSES = ["pending", "paid", "shipped", "cancelled"]

conn = pymysql.connect(**ROOT)
try:
    with conn.cursor() as cur:
        cur.execute("DROP DATABASE IF EXISTS bookstore_perf")
        cur.execute("CREATE DATABASE bookstore_perf CHARACTER SET utf8mb4")
        cur.execute("USE bookstore_perf")
        cur.execute("""
            CREATE TABLE perf_orders (
              order_id INT PRIMARY KEY AUTO_INCREMENT,
              customer_id INT NOT NULL,
              status VARCHAR(10) NOT NULL,
              total_amount DECIMAL(10,2) NOT NULL,
              created_at DATETIME NOT NULL
            ) ENGINE=InnoDB""")
        cur.execute("""
            CREATE TABLE perf_items (
              order_id INT NOT NULL,
              isbn CHAR(13) NOT NULL,
              qty INT NOT NULL,
              subtotal DECIMAL(10,2) NOT NULL,
              PRIMARY KEY (order_id, isbn)
            ) ENGINE=InnoDB""")
    random.seed(20261210)
    rows = []
    for i in range(1, N_ORDERS + 1):
        rows.append((random.randint(1, N_CUSTOMERS), random.choice(STATUSES),
                     round(random.uniform(20, 400), 2), "2026-11-01 10:00:00"))
        if len(rows) == 5000:
            with conn.cursor() as cur:
                cur.executemany("INSERT INTO perf_orders(customer_id,status,total_amount,created_at) "
                                "VALUES(%s,%s,%s,%s)", rows)
            rows = []
    with conn.cursor() as cur:
        cur.execute("INSERT INTO perf_items(order_id,isbn,qty,subtotal) "
                    "SELECT order_id, '9787040406641', 1, total_amount FROM perf_orders "
                    "WHERE order_id % 3 = 0")
        cur.execute("ANALYZE TABLE perf_orders")
    conn.commit()

    sql = ("SELECT COUNT(*) AS cnt, IFNULL(SUM(total_amount),0) AS total "
           "FROM perf_orders WHERE customer_id=%s AND status IN ('paid','shipped')")
    args = (777,)

    def measure(times=5):
        with conn.cursor() as cur:
            cur.execute(sql, args)
            cur.fetchall()  # 预热
        samples = []
        for _ in range(times):
            t0 = time.perf_counter()
            with conn.cursor() as cur:
                cur.execute(sql, args)
                cur.fetchall()
            samples.append((time.perf_counter() - t0) * 1000)
        return samples

    print(f"数据规模：perf_orders {N_ORDERS} 行，{N_CUSTOMERS} 个客户")
    print(f"查询：{sql} 参数 customer_id=777\n")

    with conn.cursor() as cur:
        cur.execute("EXPLAIN ANALYZE " + sql, args)
        before_plan = "\n".join(list(cur.fetchone().values()))
    before = measure()
    print("建索引前 5 次耗时(ms): " + ", ".join(f"{x:.2f}" for x in before))
    print(f"中位数：{statistics.median(before):.2f} ms\n")
    print("建索引前执行计划：")
    print(before_plan)
    print()

    with conn.cursor() as cur:
        cur.execute("CREATE INDEX idx_perf_customer_status ON perf_orders(customer_id, status)")
        cur.execute("ANALYZE TABLE perf_orders")
    conn.commit()

    with conn.cursor() as cur:
        cur.execute("EXPLAIN ANALYZE " + sql, args)
        after_plan = "\n".join(list(cur.fetchone().values()))
    after = measure()
    print("建索引后 5 次耗时(ms): " + ", ".join(f"{x:.2f}" for x in after))
    print(f"中位数：{statistics.median(after):.2f} ms")
    print(f"提速：{statistics.median(before) / statistics.median(after):.1f} 倍\n")
    print("建索引后执行计划：")
    print(after_plan)
finally:
    conn.close()