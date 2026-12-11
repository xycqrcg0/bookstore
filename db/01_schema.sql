-- =============================================================
-- 网上书店管理系统  01 建库与建表脚本
-- MySQL 8.0+ / utf8mb4 / InnoDB
-- 执行方式：mysql -uroot -p < 01_schema.sql
-- 可重复执行：先删除同名库再重建
-- =============================================================
DROP DATABASE IF EXISTS bookstore;
CREATE DATABASE bookstore
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;
USE bookstore;

-- ---------- 信用等级 ----------
CREATE TABLE credit_level (
  level        TINYINT       NOT NULL COMMENT '信用等级 1-5',
  level_name   VARCHAR(10)   NOT NULL COMMENT '等级名称',
  discount     DECIMAL(4,2)  NOT NULL COMMENT '折扣率，如0.10表示9折',
  allow_defer  BOOLEAN       NOT NULL DEFAULT FALSE COMMENT '是否允许先发书后付款',
  credit_limit DECIMAL(10,2) NULL COMMENT '可透支额度，NULL表示无限制',
  PRIMARY KEY (level),
  CONSTRAINT chk_credit_discount CHECK (discount >= 0 AND discount < 1),
  CONSTRAINT chk_credit_limit CHECK (credit_limit IS NULL OR credit_limit >= 0)
) ENGINE=InnoDB COMMENT='信用等级（五级）';

-- ---------- 客户 ----------
CREATE TABLE customer (
  customer_id  INT           NOT NULL AUTO_INCREMENT,
  login_id     VARCHAR(30)   NOT NULL COMMENT '网上登录ID',
  password_hash VARCHAR(255) NOT NULL COMMENT '口令哈希，不存明文',
  name         VARCHAR(50)   NOT NULL COMMENT '客户名称',
  phone        VARCHAR(20)   NULL,
  email        VARCHAR(100)  NULL,
  address      VARCHAR(200)  NULL COMMENT '默认收货地址',
  balance      DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '账户余额，可为负（信用透支）',
  credit_level TINYINT       NOT NULL DEFAULT 1,
  total_spent  DECIMAL(12,2) NOT NULL DEFAULT 0 COMMENT '累计购书金额',
  created_at   DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (customer_id),
  UNIQUE KEY uk_customer_login (login_id),
  KEY idx_customer_level (credit_level),
  CONSTRAINT fk_customer_level FOREIGN KEY (credit_level)
    REFERENCES credit_level(level) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB COMMENT='客户';

-- ---------- 出版社 / 作者 / 丛书 ----------
CREATE TABLE publisher (
  publisher_id INT          NOT NULL AUTO_INCREMENT,
  name         VARCHAR(100) NOT NULL,
  contact      VARCHAR(50)  NULL,
  phone        VARCHAR(20)  NULL,
  email        VARCHAR(100) NULL,
  address      VARCHAR(200) NULL,
  PRIMARY KEY (publisher_id),
  UNIQUE KEY uk_publisher_name (name)
) ENGINE=InnoDB COMMENT='出版社';

CREATE TABLE author (
  author_id INT          NOT NULL AUTO_INCREMENT,
  name      VARCHAR(50)  NOT NULL,
  bio       VARCHAR(500) NULL,
  PRIMARY KEY (author_id),
  UNIQUE KEY uk_author_name (name)
) ENGINE=InnoDB COMMENT='作者';

CREATE TABLE book_series (
  series_id   INT          NOT NULL AUTO_INCREMENT,
  series_name VARCHAR(100) NOT NULL,
  description VARCHAR(300) NULL,
  PRIMARY KEY (series_id),
  UNIQUE KEY uk_series_name (series_name)
) ENGINE=InnoDB COMMENT='丛书';

-- ---------- 书目 ----------
CREATE TABLE book (
  isbn         CHAR(13)      NOT NULL COMMENT '13位书号',
  title        VARCHAR(200)  NOT NULL,
  publisher_id INT           NOT NULL,
  pub_date     DATE          NULL,
  price        DECIMAL(8,2)  NOT NULL COMMENT '定价',
  series_id    INT           NULL COMMENT '所属丛书，可空',
  toc          TEXT          NULL COMMENT '目录（可选）',
  cover_url    VARCHAR(300)  NULL COMMENT '封皮URL（可选）',
  description  TEXT          NULL,
  created_at   DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (isbn),
  KEY idx_book_title (title),
  KEY idx_book_publisher (publisher_id),
  KEY idx_book_series (series_id),
  CONSTRAINT chk_book_price CHECK (price > 0),
  CONSTRAINT fk_book_publisher FOREIGN KEY (publisher_id)
    REFERENCES publisher(publisher_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_book_series FOREIGN KEY (series_id)
    REFERENCES book_series(series_id) ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB COMMENT='书目';

CREATE TABLE book_author (
  isbn         CHAR(13) NOT NULL,
  author_id    INT      NOT NULL,
  author_order TINYINT  NOT NULL COMMENT '作者顺序 1-4',
  PRIMARY KEY (isbn, author_order),
  UNIQUE KEY uk_book_author (isbn, author_id),
  KEY idx_ba_author (author_id),
  CONSTRAINT chk_author_order CHECK (author_order BETWEEN 1 AND 4),
  CONSTRAINT fk_ba_book FOREIGN KEY (isbn)
    REFERENCES book(isbn) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_ba_author FOREIGN KEY (author_id)
    REFERENCES author(author_id) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB COMMENT='书目-作者（有序，最多4位）';

CREATE TABLE keyword (
  keyword_id INT          NOT NULL AUTO_INCREMENT,
  word       VARCHAR(30)  NOT NULL,
  PRIMARY KEY (keyword_id),
  UNIQUE KEY uk_keyword_word (word)
) ENGINE=InnoDB COMMENT='关键字';

CREATE TABLE book_keyword (
  isbn       CHAR(13) NOT NULL,
  keyword_id INT      NOT NULL,
  PRIMARY KEY (isbn, keyword_id),
  KEY idx_bk_keyword (keyword_id),
  CONSTRAINT fk_bk_book FOREIGN KEY (isbn)
    REFERENCES book(isbn) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_bk_keyword FOREIGN KEY (keyword_id)
    REFERENCES keyword(keyword_id) ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='书目-关键字（每本最多10个）';

-- ---------- 库存 ----------
CREATE TABLE stock (
  isbn     CHAR(13)    NOT NULL,
  qty      INT         NOT NULL DEFAULT 0 COMMENT '存货量',
  min_qty  INT         NOT NULL DEFAULT 5 COMMENT '最低存货量，低于则预警',
  location VARCHAR(50) NULL COMMENT '库存存放位置',
  PRIMARY KEY (isbn),
  KEY idx_stock_qty (qty),
  CONSTRAINT chk_stock_qty CHECK (qty >= 0),
  CONSTRAINT chk_stock_min CHECK (min_qty >= 0),
  CONSTRAINT fk_stock_book FOREIGN KEY (isbn)
    REFERENCES book(isbn) ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='库存';

CREATE TABLE stock_log (
  log_id     BIGINT      NOT NULL AUTO_INCREMENT,
  isbn       CHAR(13)    NOT NULL,
  change_qty INT         NOT NULL COMMENT '本次变动量，可为负',
  qty_after  INT         NOT NULL COMMENT '变动后数量',
  reason     VARCHAR(50) NOT NULL DEFAULT 'adjust' COMMENT 'sale/purchase/adjust',
  log_time   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (log_id),
  KEY idx_stock_log_isbn (isbn, log_time),
  CONSTRAINT fk_stock_log_book FOREIGN KEY (isbn)
    REFERENCES book(isbn) ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='库存变动日志';

-- ---------- 供应商 ----------
CREATE TABLE supplier (
  supplier_id INT          NOT NULL AUTO_INCREMENT,
  name        VARCHAR(100) NOT NULL,
  contact     VARCHAR(50)  NULL,
  phone       VARCHAR(20)  NULL,
  email       VARCHAR(100) NULL,
  address     VARCHAR(200) NULL,
  PRIMARY KEY (supplier_id),
  UNIQUE KEY uk_supplier_name (name)
) ENGINE=InnoDB COMMENT='供应商';

CREATE TABLE supplier_book (
  supplier_id  INT          NOT NULL,
  isbn         CHAR(13)     NOT NULL,
  supply_price DECIMAL(8,2) NOT NULL COMMENT '供货价',
  lead_days    INT          NOT NULL DEFAULT 5 COMMENT '供货周期（天）',
  PRIMARY KEY (supplier_id, isbn),
  KEY idx_sb_isbn (isbn),
  CONSTRAINT chk_supply_price CHECK (supply_price > 0),
  CONSTRAINT chk_lead_days CHECK (lead_days >= 0),
  CONSTRAINT fk_sb_supplier FOREIGN KEY (supplier_id)
    REFERENCES supplier(supplier_id) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_sb_book FOREIGN KEY (isbn)
    REFERENCES book(isbn) ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='供应商供货信息（一本书可有多个供应商）';

-- ---------- 缺书登记 ----------
CREATE TABLE shortage (
  shortage_id INT          NOT NULL AUTO_INCREMENT,
  isbn        CHAR(13)     NULL COMMENT '书号，手工登记可空',
  title       VARCHAR(200) NOT NULL COMMENT '书名',
  publisher   VARCHAR(100) NULL COMMENT '出版社名称',
  supplier_id INT          NULL COMMENT '建议供货商',
  qty         INT          NOT NULL COMMENT '需求数量',
  reg_date    DATE         NOT NULL DEFAULT (CURRENT_DATE),
  status      ENUM('open','ordered','closed','cancelled') NOT NULL DEFAULT 'open',
  customer_id INT          NULL COMMENT '登记客户，可空',
  open_flag   TINYINT GENERATED ALWAYS AS
              (CASE WHEN status IN ('open','ordered') THEN 1 ELSE NULL END) STORED
              COMMENT '用于保证同一书号只有一条未完成登记',
  PRIMARY KEY (shortage_id),
  UNIQUE KEY uk_shortage_open (isbn, open_flag),
  KEY idx_shortage_status (status),
  KEY idx_shortage_supplier (supplier_id),
  CONSTRAINT chk_shortage_qty CHECK (qty > 0),
  CONSTRAINT fk_shortage_supplier FOREIGN KEY (supplier_id)
    REFERENCES supplier(supplier_id) ON UPDATE CASCADE ON DELETE SET NULL,
  CONSTRAINT fk_shortage_customer FOREIGN KEY (customer_id)
    REFERENCES customer(customer_id) ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB COMMENT='缺书登记';

-- ---------- 采购 ----------
CREATE TABLE purchase_order (
  po_id       INT           NOT NULL AUTO_INCREMENT,
  supplier_id INT           NOT NULL,
  order_date  DATE          NOT NULL DEFAULT (CURRENT_DATE),
  status      ENUM('created','received','cancelled') NOT NULL DEFAULT 'created',
  total_amount DECIMAL(10,2) NOT NULL DEFAULT 0,
  received_at DATETIME      NULL,
  PRIMARY KEY (po_id),
  KEY idx_po_supplier (supplier_id),
  KEY idx_po_status (status),
  CONSTRAINT fk_po_supplier FOREIGN KEY (supplier_id)
    REFERENCES supplier(supplier_id) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB COMMENT='采购单';

CREATE TABLE purchase_item (
  po_id      INT          NOT NULL,
  isbn       CHAR(13)     NOT NULL,
  qty        INT          NOT NULL,
  unit_price DECIMAL(8,2) NOT NULL COMMENT '采购单价',
  PRIMARY KEY (po_id, isbn),
  KEY idx_pi_isbn (isbn),
  CONSTRAINT chk_pi_qty CHECK (qty > 0),
  CONSTRAINT chk_pi_price CHECK (unit_price > 0),
  CONSTRAINT fk_pi_po FOREIGN KEY (po_id)
    REFERENCES purchase_order(po_id) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_pi_book FOREIGN KEY (isbn)
    REFERENCES book(isbn) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB COMMENT='采购明细';

-- ---------- 订单与发货 ----------
CREATE TABLE orders (
  order_id     INT           NOT NULL AUTO_INCREMENT,
  customer_id  INT           NOT NULL,
  order_date   DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  status       ENUM('pending','paid','shipped','completed','cancelled')
                             NOT NULL DEFAULT 'pending',
  total_amount DECIMAL(10,2) NOT NULL DEFAULT 0,
  ship_address VARCHAR(200)  NOT NULL,
  paid_at      DATETIME      NULL,
  shipped_at   DATETIME      NULL,
  PRIMARY KEY (order_id),
  KEY idx_orders_customer (customer_id, order_date),
  KEY idx_orders_status (status, order_date),
  CONSTRAINT chk_order_total CHECK (total_amount >= 0),
  CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id)
    REFERENCES customer(customer_id) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB COMMENT='顾客订单';

CREATE TABLE order_item (
  order_id   INT          NOT NULL,
  isbn       CHAR(13)     NOT NULL,
  qty        INT          NOT NULL,
  unit_price DECIMAL(8,2) NOT NULL COMMENT '下单时定价快照',
  discount   DECIMAL(4,2) NOT NULL DEFAULT 0 COMMENT '下单时折扣快照',
  subtotal   DECIMAL(10,2) NOT NULL COMMENT '小计',
  PRIMARY KEY (order_id, isbn),
  KEY idx_oi_isbn (isbn),
  CONSTRAINT chk_oi_qty CHECK (qty > 0),
  CONSTRAINT chk_oi_discount CHECK (discount >= 0 AND discount < 1),
  CONSTRAINT chk_oi_subtotal CHECK (subtotal >= 0),
  CONSTRAINT fk_oi_order FOREIGN KEY (order_id)
    REFERENCES orders(order_id) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_oi_book FOREIGN KEY (isbn)
    REFERENCES book(isbn) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB COMMENT='订单明细';

CREATE TABLE shipment (
  shipment_id INT          NOT NULL AUTO_INCREMENT,
  order_id    INT          NOT NULL,
  ship_date   DATE         NOT NULL DEFAULT (CURRENT_DATE),
  carrier     VARCHAR(50)  NULL COMMENT '承运商',
  tracking_no VARCHAR(50)  NULL COMMENT '运单号',
  status      VARCHAR(20)  NOT NULL DEFAULT 'shipped',
  PRIMARY KEY (shipment_id),
  UNIQUE KEY uk_shipment_order (order_id),
  CONSTRAINT fk_shipment_order FOREIGN KEY (order_id)
    REFERENCES orders(order_id) ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='发货记录（一个订单一次发货）';

-- ---------- 账户流水 ----------
CREATE TABLE account_txn (
  txn_id        BIGINT        NOT NULL AUTO_INCREMENT,
  customer_id   INT           NOT NULL,
  txn_type      ENUM('topup','pay','refund') NOT NULL,
  amount        DECIMAL(10,2) NOT NULL COMMENT '正数入账，负数扣款',
  balance_after DECIMAL(10,2) NOT NULL,
  order_id      INT           NULL,
  txn_time      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  note          VARCHAR(200)  NULL,
  PRIMARY KEY (txn_id),
  KEY idx_txn_customer (customer_id, txn_time),
  KEY idx_txn_order (order_id),
  CONSTRAINT fk_txn_customer FOREIGN KEY (customer_id)
    REFERENCES customer(customer_id) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_txn_order FOREIGN KEY (order_id)
    REFERENCES orders(order_id) ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB COMMENT='账户余额流水';