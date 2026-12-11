-- =============================================================
-- 网上书店管理系统  03 视图 / 触发器 / 存储过程
-- 依赖 01_schema.sql、02_seed.sql；可重复执行（先删后建）
-- =============================================================
USE bookstore;

-- ============================================================
-- 一、视图
-- ============================================================
DROP VIEW IF EXISTS v_book_catalog;
CREATE VIEW v_book_catalog AS
SELECT b.isbn, b.title, p.name AS publisher, b.price, b.pub_date,
       b.toc, b.cover_url, b.description,
       s.qty AS stock_qty, s.min_qty, s.location,
       se.series_name,
       GROUP_CONCAT(a.name ORDER BY ba.author_order SEPARATOR ', ') AS authors,
       (SELECT GROUP_CONCAT(k.word ORDER BY k.word SEPARATOR ',')
          FROM book_keyword bk JOIN keyword k ON k.keyword_id = bk.keyword_id
         WHERE bk.isbn = b.isbn) AS keywords
FROM book b
JOIN publisher p ON p.publisher_id = b.publisher_id
JOIN stock s ON s.isbn = b.isbn
LEFT JOIN book_series se ON se.series_id = b.series_id
LEFT JOIN book_author ba ON ba.isbn = b.isbn
LEFT JOIN author a ON a.author_id = ba.author_id
GROUP BY b.isbn, b.title, p.name, b.price, b.pub_date,
         s.qty, s.min_qty, s.location, se.series_name;

DROP VIEW IF EXISTS v_customer_account;
CREATE VIEW v_customer_account AS
SELECT c.customer_id, c.login_id, c.name, c.phone, c.email, c.address,
       c.balance, c.credit_level, cl.level_name, cl.discount, cl.allow_defer,
       cl.credit_limit, c.total_spent, c.created_at,
       CASE WHEN cl.allow_defer = 0 THEN c.balance
            WHEN cl.credit_limit IS NULL THEN NULL
            ELSE c.balance + cl.credit_limit END AS available_credit
FROM customer c JOIN credit_level cl ON cl.level = c.credit_level;

DROP VIEW IF EXISTS v_order_summary;
CREATE VIEW v_order_summary AS
SELECT o.order_id, o.customer_id, c.name AS customer_name, o.order_date,
       o.status, o.total_amount, o.ship_address, o.paid_at, o.shipped_at,
       COUNT(oi.isbn) AS item_kinds, IFNULL(SUM(oi.qty), 0) AS total_qty,
       sh.carrier, sh.tracking_no, sh.ship_date
FROM orders o
JOIN customer c ON c.customer_id = o.customer_id
LEFT JOIN order_item oi ON oi.order_id = o.order_id
LEFT JOIN shipment sh ON sh.order_id = o.order_id
GROUP BY o.order_id, o.customer_id, c.name, o.order_date, o.status,
         o.total_amount, o.ship_address, o.paid_at, o.shipped_at,
         sh.carrier, sh.tracking_no, sh.ship_date;

DROP VIEW IF EXISTS v_open_shortage;
CREATE VIEW v_open_shortage AS
SELECT s.shortage_id, s.isbn, s.title, s.publisher, s.qty, s.reg_date, s.status,
       s.supplier_id, sp.name AS supplier_name, s.customer_id, c.name AS customer_name
FROM shortage s
LEFT JOIN supplier sp ON sp.supplier_id = s.supplier_id
LEFT JOIN customer c ON c.customer_id = s.customer_id;

DROP VIEW IF EXISTS v_stock_alert;
CREATE VIEW v_stock_alert AS
SELECT b.isbn, b.title, s.qty, s.min_qty, s.location,
       (s.min_qty - s.qty) AS short_qty
FROM stock s JOIN book b ON b.isbn = s.isbn
WHERE s.qty < s.min_qty;

DROP VIEW IF EXISTS v_sales_by_book;
CREATE VIEW v_sales_by_book AS
SELECT b.isbn, b.title, SUM(oi.qty) AS sold_qty,
       SUM(oi.subtotal) AS revenue
FROM order_item oi
JOIN orders o ON o.order_id = oi.order_id
JOIN book b ON b.isbn = oi.isbn
WHERE o.status IN ('paid', 'shipped', 'completed')
GROUP BY b.isbn, b.title;

DROP VIEW IF EXISTS v_supplier_supply;
CREATE VIEW v_supplier_supply AS
SELECT sb.supplier_id, sp.name AS supplier_name, sb.isbn, b.title,
       sb.supply_price, sb.lead_days
FROM supplier_book sb
JOIN supplier sp ON sp.supplier_id = sb.supplier_id
JOIN book b ON b.isbn = sb.isbn;

-- ============================================================
-- 二、触发器
-- ============================================================
DROP TRIGGER IF EXISTS trg_book_ai;
CREATE TRIGGER trg_book_ai AFTER INSERT ON book
FOR EACH ROW
  INSERT INTO stock(isbn, qty, min_qty) VALUES (NEW.isbn, 0, 5);

DROP TRIGGER IF EXISTS trg_book_author_bi;
DELIMITER $$
CREATE TRIGGER trg_book_author_bi BEFORE INSERT ON book_author
FOR EACH ROW
BEGIN
  IF NEW.author_order < 1 OR NEW.author_order > 4 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '作者顺序必须在1-4之间';
  END IF;
  IF (SELECT COUNT(*) FROM book_author WHERE isbn = NEW.isbn) >= 4 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '每本书最多4位作者';
  END IF;
END$$
DELIMITER ;

DROP TRIGGER IF EXISTS trg_book_keyword_bi;
DELIMITER $$
CREATE TRIGGER trg_book_keyword_bi BEFORE INSERT ON book_keyword
FOR EACH ROW
BEGIN
  IF (SELECT COUNT(*) FROM book_keyword WHERE isbn = NEW.isbn) >= 10 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '每本书最多10个关键字';
  END IF;
END$$
DELIMITER ;

DROP TRIGGER IF EXISTS trg_stock_au;
DELIMITER $$
CREATE TRIGGER trg_stock_au AFTER UPDATE ON stock
FOR EACH ROW
BEGIN
  IF NEW.qty <> OLD.qty THEN
    INSERT INTO stock_log(isbn, change_qty, qty_after, reason)
    VALUES (NEW.isbn, NEW.qty - OLD.qty, NEW.qty,
            COALESCE(@stock_reason, 'adjust'));
  END IF;
END$$
DELIMITER ;

-- ============================================================
-- 三、存储过程
-- ============================================================
DROP PROCEDURE IF EXISTS sp_register_customer;
DELIMITER $$
CREATE PROCEDURE sp_register_customer(
  IN  p_login    VARCHAR(30),
  IN  p_password VARCHAR(255),
  IN  p_name     VARCHAR(50),
  IN  p_phone    VARCHAR(20),
  IN  p_email    VARCHAR(100),
  IN  p_address  VARCHAR(200),
  OUT p_id       INT)
BEGIN
  DECLARE EXIT HANDLER FOR 1062
  BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '登录名已被注册';
  END;
  IF p_login IS NULL OR p_login = '' OR p_password IS NULL OR p_name IS NULL OR p_name = '' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '登录名、密码和姓名不能为空';
  END IF;
  INSERT INTO customer(login_id, password_hash, name, phone, email, address, credit_level)
  VALUES (p_login, p_password, p_name, p_phone, p_email, p_address, 1);
  SET p_id = LAST_INSERT_ID();
END$$
DELIMITER ;

DROP PROCEDURE IF EXISTS sp_topup;
DELIMITER $$
CREATE PROCEDURE sp_topup(
  IN p_customer INT,
  IN p_amount   DECIMAL(10,2),
  IN p_note     VARCHAR(200))
BEGIN
  DECLARE v_balance DECIMAL(10,2);
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    RESIGNAL;
  END;
  IF p_amount IS NULL OR p_amount <= 0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '充值金额必须大于0';
  END IF;
  START TRANSACTION;
  SELECT balance INTO v_balance FROM customer WHERE customer_id = p_customer FOR UPDATE;
  IF v_balance IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '客户不存在';
  END IF;
  SET v_balance = v_balance + p_amount;
  UPDATE customer SET balance = v_balance WHERE customer_id = p_customer;
  INSERT INTO account_txn(customer_id, txn_type, amount, balance_after, note)
  VALUES (p_customer, 'topup', p_amount, v_balance, COALESCE(p_note, '账户充值'));
  COMMIT;
END$$
DELIMITER ;

DROP PROCEDURE IF EXISTS sp_place_order;
DELIMITER $$
CREATE PROCEDURE sp_place_order(
  IN  p_customer INT,
  IN  p_address  VARCHAR(200),
  IN  p_items    JSON,
  OUT p_order_id INT)
BEGIN
  DECLARE v_level     TINYINT;
  DECLARE v_discount  DECIMAL(4,2);
  DECLARE v_total     DECIMAL(10,2);
  DECLARE v_bad       INT;
  DECLARE v_done      INT DEFAULT 0;
  DECLARE v_isbn      CHAR(13);
  DECLARE v_title     VARCHAR(200);
  DECLARE v_publisher VARCHAR(100);
  DECLARE v_qty       INT;
  DECLARE v_supplier  INT;
  DECLARE v_cust      INT;
  DECLARE cur CURSOR FOR
    SELECT oi.isbn, b.title, p.name, oi.qty
    FROM order_item oi
    JOIN book b ON b.isbn = oi.isbn
    JOIN publisher p ON p.publisher_id = b.publisher_id
    JOIN stock s ON s.isbn = oi.isbn
    WHERE oi.order_id = p_order_id AND s.qty < oi.qty;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = 1;
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    RESIGNAL;
  END;

  IF p_items IS NULL OR JSON_LENGTH(p_items) = 0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '购物车为空';
  END IF;
  IF p_address IS NULL OR p_address = '' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '收货地址不能为空';
  END IF;

  START TRANSACTION;
  SELECT credit_level INTO v_level FROM customer
   WHERE customer_id = p_customer FOR UPDATE;
  IF v_level IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '客户不存在';
  END IF;
  SELECT discount INTO v_discount FROM credit_level WHERE level = v_level;

  SELECT COUNT(*) INTO v_bad
  FROM JSON_TABLE(p_items, '$[*]' COLUMNS(
         isbn CHAR(13) PATH '$.isbn',
         qty  INT      PATH '$.qty')) j
  LEFT JOIN book b ON b.isbn = j.isbn
  WHERE b.isbn IS NULL OR j.qty IS NULL OR j.qty <= 0;
  IF v_bad > 0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '存在无效书号或数量';
  END IF;

  INSERT INTO orders(customer_id, status, total_amount, ship_address)
  VALUES (p_customer, 'pending', 0, p_address);
  SET p_order_id = LAST_INSERT_ID();

  INSERT INTO order_item(order_id, isbn, qty, unit_price, discount, subtotal)
  SELECT p_order_id, j.isbn, j.qty, b.price, v_discount,
         ROUND(b.price * (1 - v_discount) * j.qty, 2)
  FROM JSON_TABLE(p_items, '$[*]' COLUMNS(
         isbn CHAR(13) PATH '$.isbn',
         qty  INT      PATH '$.qty')) j
  JOIN book b ON b.isbn = j.isbn;

  SELECT SUM(subtotal) INTO v_total FROM order_item WHERE order_id = p_order_id;
  UPDATE orders SET total_amount = v_total WHERE order_id = p_order_id;

  -- 库存不足的行自动生成缺书登记；已有未完成登记则累加数量
  SET v_cust = p_customer;
  OPEN cur;
  read_loop: LOOP
    FETCH cur INTO v_isbn, v_title, v_publisher, v_qty;
    IF v_done THEN
      LEAVE read_loop;
    END IF;
    SET v_supplier = (SELECT supplier_id FROM supplier_book
                       WHERE isbn = v_isbn ORDER BY supply_price LIMIT 1);
    INSERT INTO shortage(isbn, title, publisher, supplier_id, qty, status, customer_id)
    VALUES (v_isbn, v_title, v_publisher, v_supplier, v_qty, 'open', v_cust)
    ON DUPLICATE KEY UPDATE qty = qty + v_qty, customer_id = v_cust;
  END LOOP;
  CLOSE cur;

  COMMIT;
END$$
DELIMITER ;

DROP PROCEDURE IF EXISTS sp_pay_order;
DELIMITER $$
CREATE PROCEDURE sp_pay_order(IN p_order INT)
BEGIN
  DECLARE v_customer INT;
  DECLARE v_status   VARCHAR(10);
  DECLARE v_total    DECIMAL(10,2);
  DECLARE v_balance  DECIMAL(10,2);
  DECLARE v_level    TINYINT;
  DECLARE v_defer    BOOLEAN;
  DECLARE v_limit    DECIMAL(10,2);
  DECLARE v_new      DECIMAL(10,2);
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    RESIGNAL;
  END;

  START TRANSACTION;
  SELECT customer_id, status, total_amount
    INTO v_customer, v_status, v_total
    FROM orders WHERE order_id = p_order FOR UPDATE;
  IF v_customer IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '订单不存在';
  END IF;
  IF v_status <> 'pending' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '只有待付款订单可以付款';
  END IF;

  SELECT balance, credit_level INTO v_balance, v_level
    FROM customer WHERE customer_id = v_customer FOR UPDATE;
  SELECT allow_defer, credit_limit INTO v_defer, v_limit
    FROM credit_level WHERE level = v_level;

  IF v_balance < v_total THEN
    IF v_defer = 0 THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '余额不足，请先充值';
    END IF;
    IF v_limit IS NOT NULL AND v_balance - v_total < -v_limit THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '余额不足且超出信用额度';
    END IF;
  END IF;

  SET v_new = v_balance - v_total;
  UPDATE customer
     SET balance = v_new, total_spent = total_spent + v_total
   WHERE customer_id = v_customer;
  INSERT INTO account_txn(customer_id, txn_type, amount, balance_after, order_id, note)
  VALUES (v_customer, 'pay', -v_total, v_new, p_order, '订单付款');
  UPDATE orders SET status = 'paid', paid_at = NOW() WHERE order_id = p_order;
  COMMIT;
END$$
DELIMITER ;

DROP PROCEDURE IF EXISTS sp_ship_order;
DELIMITER $$
CREATE PROCEDURE sp_ship_order(
  IN p_order    INT,
  IN p_carrier  VARCHAR(50),
  IN p_tracking VARCHAR(50))
BEGIN
  DECLARE v_status VARCHAR(10);
  DECLARE v_isbn   CHAR(13);
  DECLARE v_qty    INT;
  DECLARE v_stock  INT;
  DECLARE v_done   INT DEFAULT 0;
  DECLARE cur CURSOR FOR
    SELECT isbn, qty FROM order_item WHERE order_id = p_order;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = 1;
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    SET @stock_reason = NULL;
    RESIGNAL;
  END;

  START TRANSACTION;
  SELECT status INTO v_status FROM orders WHERE order_id = p_order FOR UPDATE;
  IF v_status IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '订单不存在';
  END IF;
  IF v_status <> 'paid' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '只有已付款订单可以发货';
  END IF;

  SET @stock_reason = 'sale';
  OPEN cur;
  ship_loop: LOOP
    FETCH cur INTO v_isbn, v_qty;
    IF v_done THEN
      LEAVE ship_loop;
    END IF;
    SELECT qty INTO v_stock FROM stock WHERE isbn = v_isbn FOR UPDATE;
    IF v_stock IS NULL OR v_stock < v_qty THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '库存不足，无法发货';
    END IF;
    UPDATE stock SET qty = qty - v_qty WHERE isbn = v_isbn;
  END LOOP;
  CLOSE cur;
  SET @stock_reason = NULL;

  INSERT INTO shipment(order_id, ship_date, carrier, tracking_no, status)
  VALUES (p_order, CURRENT_DATE, p_carrier, p_tracking, 'shipped');
  UPDATE orders SET status = 'shipped', shipped_at = NOW() WHERE order_id = p_order;
  COMMIT;
END$$
DELIMITER ;

DROP PROCEDURE IF EXISTS sp_cancel_order;
DELIMITER $$
CREATE PROCEDURE sp_cancel_order(IN p_order INT)
BEGIN
  DECLARE v_status VARCHAR(10);
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    RESIGNAL;
  END;
  START TRANSACTION;
  SELECT status INTO v_status FROM orders WHERE order_id = p_order FOR UPDATE;
  IF v_status IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '订单不存在';
  END IF;
  IF v_status <> 'pending' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '只有待付款订单可以取消';
  END IF;
  UPDATE orders SET status = 'cancelled' WHERE order_id = p_order;
  COMMIT;
END$$
DELIMITER ;

DROP PROCEDURE IF EXISTS sp_generate_purchase;
DELIMITER $$
CREATE PROCEDURE sp_generate_purchase(
  IN  p_supplier INT,
  OUT p_po       INT)
BEGIN
  DECLARE v_cnt INT;
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    RESIGNAL;
  END;

  START TRANSACTION;
  IF NOT EXISTS (SELECT 1 FROM supplier WHERE supplier_id = p_supplier) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '供应商不存在';
  END IF;

  INSERT INTO purchase_order(supplier_id, order_date, status, total_amount)
  VALUES (p_supplier, CURRENT_DATE, 'created', 0);
  SET p_po = LAST_INSERT_ID();

  INSERT INTO purchase_item(po_id, isbn, qty, unit_price)
  SELECT p_po, s.isbn, SUM(s.qty), sb.supply_price
  FROM shortage s
  JOIN supplier_book sb
    ON sb.isbn = s.isbn AND sb.supplier_id = p_supplier
  WHERE s.supplier_id = p_supplier AND s.status = 'open'
  GROUP BY s.isbn, sb.supply_price;

  SET v_cnt = ROW_COUNT();
  IF v_cnt = 0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '该供应商没有待采购的缺书记录';
  END IF;

  UPDATE purchase_order
     SET total_amount = (SELECT SUM(qty * unit_price) FROM purchase_item WHERE po_id = p_po)
   WHERE po_id = p_po;

  UPDATE shortage s
  JOIN purchase_item pi ON pi.po_id = p_po AND pi.isbn = s.isbn
  SET s.status = 'ordered'
  WHERE s.supplier_id = p_supplier AND s.status = 'open';

  COMMIT;
END$$
DELIMITER ;

DROP PROCEDURE IF EXISTS sp_receive_purchase;
DELIMITER $$
CREATE PROCEDURE sp_receive_purchase(IN p_po INT)
BEGIN
  DECLARE v_status VARCHAR(10);
  DECLARE v_isbn   CHAR(13);
  DECLARE v_qty    INT;
  DECLARE v_done   INT DEFAULT 0;
  DECLARE cur CURSOR FOR
    SELECT isbn, qty FROM purchase_item WHERE po_id = p_po;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = 1;
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    SET @stock_reason = NULL;
    RESIGNAL;
  END;

  START TRANSACTION;
  SELECT status INTO v_status FROM purchase_order WHERE po_id = p_po FOR UPDATE;
  IF v_status IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '采购单不存在';
  END IF;
  IF v_status <> 'created' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '该采购单不可入库';
  END IF;

  SET @stock_reason = 'purchase';
  OPEN cur;
  receive_loop: LOOP
    FETCH cur INTO v_isbn, v_qty;
    IF v_done THEN
      LEAVE receive_loop;
    END IF;
    UPDATE stock SET qty = qty + v_qty WHERE isbn = v_isbn;
    UPDATE shortage
       SET status = 'closed'
     WHERE isbn = v_isbn AND status IN ('open', 'ordered');
  END LOOP;
  CLOSE cur;
  SET @stock_reason = NULL;

  UPDATE purchase_order
     SET status = 'received', received_at = NOW()
   WHERE po_id = p_po;
  COMMIT;
END$$
DELIMITER ;

DROP PROCEDURE IF EXISTS sp_adjust_stock;
DELIMITER $$
CREATE PROCEDURE sp_adjust_stock(
  IN p_isbn   CHAR(13),
  IN p_delta  INT,
  IN p_reason VARCHAR(50))
BEGIN
  DECLARE v_qty INT;
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    SET @stock_reason = NULL;
    RESIGNAL;
  END;
  IF p_delta = 0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '调整数量不能为0';
  END IF;
  START TRANSACTION;
  SELECT qty INTO v_qty FROM stock WHERE isbn = p_isbn FOR UPDATE;
  IF v_qty IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '书号不存在';
  END IF;
  IF v_qty + p_delta < 0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '库存不能为负数';
  END IF;
  SET @stock_reason = COALESCE(p_reason, 'adjust');
  UPDATE stock SET qty = qty + p_delta WHERE isbn = p_isbn;
  SET @stock_reason = NULL;
  COMMIT;
END$$
DELIMITER ;

DROP PROCEDURE IF EXISTS sp_set_credit_level;
DELIMITER $$
CREATE PROCEDURE sp_set_credit_level(
  IN p_customer INT,
  IN p_level    TINYINT)
BEGIN
  IF NOT EXISTS (SELECT 1 FROM credit_level WHERE level = p_level) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '信用等级不存在';
  END IF;
  UPDATE customer SET credit_level = p_level WHERE customer_id = p_customer;
END$$
DELIMITER ;