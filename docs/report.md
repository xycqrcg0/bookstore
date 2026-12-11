# 网上书店管理系统

数据库系统原理课程设计报告

| 项目题目 | 网上书店管理系统 |
|---|---|
| 选题类型 | 网上书店 |
| 姓名 | 常严浩 |
| 学号 | U202417336 |
| 班级 | 软件2402 |
| 起止日期 | 2026年11月27日 至 2026年12月11日 |
| 开发与运行环境 | MySQL 26.10.0（Docker 容器 mysql）+ Python 3.12 + Flask 3.1 |

## 一、项目概述与需求分析

### 1.1 业务背景与目标

本项目面向一个小型网上书店，同时承载两类业务：书店内部日常处理（书目与库存、缺书采购、供应商、订单发货、客户信用）和顾客网上购书（浏览检索、注册登录、购物车下单、付款、订单与缺书登记）。系统以 MySQL 为唯一数据事实源，业务规则尽量下沉到数据库的约束、触发器、视图和存储过程，应用层只负责交互与编排。

项目目标为：完成从需求分析、概念模型、关系模式、物理设计到 DDL、存储程序、应用实现、测试、性能分析与备份恢复的完整闭环，并保证系统可演示、可复现。

### 1.2 范围边界

纳入范围：书目目录、库存与库存流水、缺书登记、采购单与到货入库、供应商及供货报价、客户注册与信用、购物车、订单、付款、发货、账户流水、统计查询。

不纳入范围（指导书中标注“可选”或需要外部系统）：真实支付网关、邮件通知、分次发货、按月自动调整信用等级、缺书询价与报价流程、库存位置示意图。系统用“模拟充值 + 账户流水”代替真实支付，用“缺书登记”代替邮件通知。

### 1.3 功能需求

| 编号 | 功能 | 说明 | 优先级 |
|---|---|---|---|
| R01 | 书目目录与检索 | 按书号精确查询，按书名、作者、出版社、关键字模糊查询，展示定价、作者、丛书、库存 | 必须 |
| R02 | 库存管理 | 维护存货量、最低存货量、存放位置；低库存预警；每次变动留流水 | 必须 |
| R03 | 缺书与采购 | 手工/自动缺书登记；按供应商汇总生成采购单；到货入库并关闭缺书 | 必须 |
| R04 | 客户管理 | 注册、登录、维护联系方式与收货地址；口令只存哈希 | 必须 |
| R05 | 信用与余额 | 五级信用、折扣、透支额度；充值/收款入账；账户流水可追溯 | 必须 |
| R06 | 订单 | 购物车多书目下单；金额按信用折扣计算；保存定价与折扣快照 | 必须 |
| R07 | 付款 | 校验余额与透支额度；扣款、写流水、更新订单状态，事务原子 | 必须 |
| R08 | 发货 | 仅已付款订单可发货；扣减库存；记录承运商与运单号 | 必须 |
| R09 | 缺书登记 | 顾客登记缺书；同一书号只保留一条未完成记录，数量累加 | 必须 |
| R10 | 供应商管理 | 供应商基本信息；一书多供应商的供货价与供货周期 | 必须 |
| R11 | 网上查询 | 客户查看历史订单、订单状态、发货信息、账户余额与流水 | 必须 |
| R12 | 书店统计 | 书目/客户/待付款/缺书/低库存统计，销售额与畅销榜 | 应该 |

### 1.4 业务规则

| 编号 | 规则 |
|---|---|
| BR1 | 信用等级五级：一级 10% 折扣不可透支；二级 15% 不可透支；三级 15% 可透支 500 元；四级 20% 可透支 2000 元；五级 25% 可无限透支 |
| BR2 | 订单金额 = Σ 定价 × (1 − 折扣率) × 数量，按分四舍五入；下单时保存定价、折扣与地址快照 |
| BR3 | 库存不足仍可下单（先订货），系统自动按书号生成缺书登记；同一书号未完成登记唯一，重复需求累加数量 |
| BR4 | 库存不得为负；付款成功后才能发货；发货时逐项锁定并扣减库存 |
| BR5 | 一级、二级信用不得透支；三级、四级余额可降至负的额度上限；五级无下限 |
| BR6 | 每本书最多 4 位作者且顺序为 1–4；最多 10 个关键字；作者与关键字均用触发器强制 |
| BR7 | 订单状态只能 pending→paid→shipped；仅 pending 可取消；重复付款、重复发货必须被拒绝 |
| BR8 | 采购单到货入库时增加库存，并把对应书号的未完成缺书登记置为 closed |

### 1.5 非功能需求

| 编号 | 需求 |
|---|---|
| NFR1 | 字符集 utf8mb4，中文书名、作者、地址不出现乱码 |
| NFR2 | 下单、付款、发货、采购入库必须在事务中完成，失败回滚 |
| NFR3 | 所有 SQL 使用参数化查询，杜绝拼接；口令使用 PBKDF2 哈希 |
| NFR4 | 应用账户最小权限：只授予 bookstore 库的 SELECT/INSERT/UPDATE/DELETE/EXECUTE |
| NFR5 | 核心查询有索引支撑；10 万订单规模下按客户+状态查询进入毫秒级 |
| NFR6 | 支持 mysqldump 逻辑备份与异库恢复，恢复后可校验对象和数据一致性 |
| NFR7 | 界面可演示：顾客端与管理端分离，关键操作有明确的成功/失败反馈 |

### 1.6 验收标准

1. 20 张表、7 个视图、10 个存储过程、4 个触发器全部创建成功，外键与检查约束生效。
2. 顾客可以完成注册、检索、加购、下单、充值、付款、查看订单的完整流程。
3. 管理员可以新增书目与库存、处理缺书、生成并接收采购单、发货、调整客户余额与信用。
4. 约束与异常场景有可重复的测试证据：超作者数、超关键字数、负库存、重复缺书、越权付款、未付款发货、重复付款/发货。
5. 备份可恢复到异库，表行数、视图/过程/触发器数量、订单数据与校验和一致。
6. 性能对比有 EXPLAIN ANALYZE 与至少 5 次耗时数据，结论可复现。

### 1.7 需求追踪

| 需求 | 数据库对象 | 应用接口 | 测试证据 |
|---|---|---|---|
| R01 | book、author、keyword、book_series、v_book_catalog、idx_book_title | GET /、/book/<isbn> | H-06、H-10 |
| R02 | stock、stock_log、v_stock_alert、trg_stock_au、sp_adjust_stock | /admin/books、/admin/books/<isbn> | D-03、H-12、H-15 |
| R03 | shortage、purchase_order、purchase_item、sp_generate_purchase、sp_receive_purchase | /admin/shortages | D-07、H-07、H-11 |
| R04 | customer、sp_register_customer | /register、/login | H-05、H-06 |
| R05 | credit_level、account_txn、sp_topup、sp_set_credit_level | /topup、/admin/customers | D-06、H-08、H-09 |
| R06 | orders、order_item、sp_place_order | /cart、/checkout | D-05、D-07、H-06 |
| R07 | sp_pay_order、account_txn | POST /orders/<id>/pay | D-06、D-08、H-08、H-09 |
| R08 | shipment、sp_ship_order、stock、stock_log | POST /admin/orders/<id>/ship | D-08、H-10、H-11 |
| R09 | shortage、uk_shortage_open | /shortage | D-04、D-07 |
| R10 | supplier、supplier_book | /admin/suppliers | 种子数据、管理端演示 |
| R11 | v_order_summary、account_txn | /orders、/orders/<id> | H-05、H-06 |
| R12 | v_sales_by_book、v_stock_alert | /admin | 图 5-3 管理控制台 |

## 二、开发与运行环境

| 项目 | 版本/配置 |
|---|---|
| 操作系统 | Linux 7.3.6-zen1-2-zen（x86_64） |
| 容器引擎 | Docker 29.10.1 |
| 数据库容器 | mysql（MySQL 26.10.0），宿主端口 10006 映射容器 3306 |
| 数据库账号 | root（仅用于建库与迁移，口令不写入报告）；应用使用 bookstore_app |
| 数据库 | bookstore，字符集 utf8mb4，排序规则 utf8mb4_0900_ai_ci |
| 应用运行时 | Python 3.12.13 虚拟环境 .venv |
| Web 框架 | Flask 3.1.3、Werkzeug 3.1.9、Jinja2 |
| 数据库驱动 | PyMySQL 2.2.8（参数化查询、DictCursor） |
| 前端 | 服务端渲染 HTML + CSS，无前端构建步骤 |
| 版本控制 | Git，初始提交 522cbee5c94db77f5dc8fdf89612c6564c5ae3cf |
| 关键配置 | DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME 环境变量；ADMIN_USER/ADMIN_PASSWORD；SECRET_KEY |

说明：报告不记录真实生产口令。数据库和演示账号口令均为课程本地环境使用的演示值，部署到其他环境必须通过环境变量覆盖。

## 三、数据库设计

### 3.1 概念模型

系统划分为三个主题域：书目与库存、客户与订单、采购。书目通过“书目-作者”“书目-关键字”两个联系解决多值属性；供应商与书目之间通过“供货信息”记录供货价与周期；客户与书目通过“订单明细”形成多对多；订单与发货为一对一；缺书登记可关联书目、客户与建议供应商。

为避免一张图过于拥挤，概念模型按三个主题域分别给出，三部分通过书目、客户、供应商等实体相互关联。

![图 3-1(a) 书目与库存 E-R 图](img/er_books.png)

![图 3-1(b) 客户与订单 E-R 图](img/er_customer.png)

![图 3-1(c) 采购 E-R 图](img/er_purchase.png)

### 3.2 关系模式

以下为逻辑设计结果，PK 表示主键，FK 表示外键，UQ 表示唯一约束：

```text
credit_level(level PK, level_name, discount, allow_defer, credit_limit)
customer(customer_id PK, login_id UQ, password_hash, name, phone, email, address,
         balance, credit_level FK→credit_level.level, total_spent, created_at)
publisher(publisher_id PK, name UQ, contact, phone, email, address)
author(author_id PK, name UQ, bio)
book_series(series_id PK, series_name UQ, description)
book(isbn PK, title, publisher_id FK→publisher, pub_date, price, series_id FK→book_series,
     toc, cover_url, description, created_at)
book_author(isbn PK,FK→book, author_id PK,FK→author, author_order)
keyword(keyword_id PK, word UQ)
book_keyword(isbn PK,FK→book, keyword_id PK,FK→keyword)
stock(isbn PK,FK→book, qty, min_qty, location)
stock_log(log_id PK, isbn FK→book, change_qty, qty_after, reason, log_time)
supplier(supplier_id PK, name UQ, contact, phone, email, address)
supplier_book(supplier_id PK,FK→supplier, isbn PK,FK→book, supply_price, lead_days)
shortage(shortage_id PK, isbn, title, publisher, supplier_id FK→supplier,
         qty, reg_date, status, customer_id FK→customer, open_flag 生成列)
purchase_order(po_id PK, supplier_id FK→supplier, order_date, status,
               total_amount, received_at)
purchase_item(po_id PK,FK→purchase_order, isbn PK,FK→book, qty, unit_price)
orders(order_id PK, customer_id FK→customer, order_date, status, total_amount,
       ship_address, paid_at, shipped_at)
order_item(order_id PK,FK→orders, isbn PK,FK→book, qty, unit_price, discount, subtotal)
shipment(shipment_id PK, order_id UQ,FK→orders, ship_date, carrier, tracking_no, status)
account_txn(txn_id PK, customer_id FK→customer, txn_type, amount, balance_after,
            order_id FK→orders, txn_time, note)
```

### 3.3 规范化分析

所有关系均满足第一范式：字段原子，无重复组；多值属性（作者、关键字、供货商、订单书目）拆为独立关系，未使用逗号分隔存储。

满足第二范式：book_author、book_keyword、supplier_book、purchase_item、order_item 均使用全码，非主属性完全依赖主键。例如 order_item 的小计依赖（order_id, isbn）对应的数量、定价快照与折扣，不依赖其中任一列。

满足第三范式：customer 只存 credit_level 外键，折扣与额度由 credit_level 提供，消除传递依赖；book 只存 publisher_id 与 series_id；order_item 通过 orders 与 book 关联，不在订单表冗余书目信息。

有意保留的快照字段：orders.ship_address、order_item.unit_price/discount/subtotal、shortage.title/publisher。前者保证历史订单不因客户改地址或调价而变化；后者允许对“书库中不存在的书”直接登记缺书，因此不能引用 book 的标题。快照属于业务事实，不构成对第三范式的违反。

### 3.4 数据字典

{{DATA_DICTIONARY}}

### 3.5 完整性约束

实体完整性：20 张表均有主键；自增列从 1 开始；复合主键用于全部多对多与明细表。

参照完整性：共 22 个外键。删除策略按业务选择：订单明细随订单级联删除；书目-作者、书目-关键字随书目级联；客户、书目被订单/明细引用时限制删除；缺书登记对供应商、客户使用 SET NULL，书号不设外键以支持未入库书目。

用户定义完整性：定价、供货价、采购单价、订单金额、数量、折扣、库存、最低库存、透支额度均有 CHECK；状态字段使用 ENUM；`uk_shortage_open(isbn, open_flag)` 用生成列把“同一书号只允许一条未完成登记”表达为唯一索引，完成或取消后 open_flag 为 NULL，再次登记自动放行。

跨行规则由触发器和存储过程保证：作者数量/顺序、关键字数量、缺书去重、库存非负、付款与发货前置条件、采购入库关闭缺书。

### 3.6 索引设计

| 索引 | 表（列） | 设计依据 |
|---|---|---|
| PRIMARY | 各表主键 | 等值定位；订单明细/采购明细用复合主键避免重复行 |
| uk_customer_login | customer(login_id) | 登录与注册唯一性，登录查询走唯一索引 |
| idx_book_title | book(title) | 书名模糊查询的左前缀与排序 |
| idx_book_publisher | book(publisher_id) | 按出版社检索、外键校验 |
| idx_book_series | book(series_id) | 丛书聚合 |
| idx_ba_author | book_author(author_id) | 按作者反查书目 |
| idx_bk_keyword | book_keyword(keyword_id) | 按关键字反查书目 |
| idx_stock_qty | stock(qty) | 低库存扫描 |
| idx_stock_log_isbn | stock_log(isbn, log_time) | 单书库存流水倒序 |
| idx_shortage_status | shortage(status) | 待采购队列 |
| idx_po_status | purchase_order(status) | 待入库采购单 |
| idx_orders_customer | orders(customer_id, order_date) | 客户订单列表 |
| idx_orders_status | orders(status, order_date) | 管理端按状态筛选 |
| idx_oi_isbn | order_item(isbn) | 书目销售统计 |
| idx_txn_customer | account_txn(customer_id, txn_time) | 账户流水 |
| uk_shipment_order | shipment(order_id) | 一个订单一次发货（1:1） |

全部索引共 49 个（含外键自动索引）。组合索引遵循最左前缀，例如 `(customer_id, order_date)` 同时服务“某客户订单”和“某客户按时间排序”。

### 3.7 视图

| 视图 | 作用 |
|---|---|
| v_book_catalog | 聚合作者、关键字、丛书、库存，供书目列表/详情/后台检索 |
| v_customer_account | 客户余额、等级、折扣、可透支额度（不含口令哈希） |
| v_order_summary | 订单 + 客户 + 明细汇总 + 发货信息，供顾客与管理端列表 |
| v_open_shortage | 缺书登记 + 供应商/客户名称，供采购页面 |
| v_stock_alert | 低于最低库存的书目与缺口数量 |
| v_sales_by_book | 已付款/已发货/已完成订单的销量与销售额 |
| v_supplier_supply | 供应商供货价与供货周期 |

视图不存储数据，应用通过视图读取，避免在多个页面重复编写多表连接；`v_customer_account` 显式排除 password_hash，降低误用风险。

### 3.8 触发器与存储程序

| 对象 | 类型 | 作用 |
|---|---|---|
| trg_book_ai | AFTER INSERT book | 新书目自动建立库存行（qty=0, min_qty=5） |
| trg_book_author_bi | BEFORE INSERT book_author | 作者顺序 1–4，且每书最多 4 位作者 |
| trg_book_keyword_bi | BEFORE INSERT book_keyword | 每书最多 10 个关键字 |
| trg_stock_au | AFTER UPDATE stock | 库存变化写 stock_log，reason 取会话变量 sale/purchase/adjust |
| sp_register_customer | 存储过程 | 注册客户，重复登录名转 45000 错误 |
| sp_topup | 存储过程 | 充值/确认收款：锁客户、加余额、写流水 |
| sp_place_order | 存储过程 | 事务内建订单与明细、按信用折扣计价、库存不足自动登记缺书 |
| sp_pay_order | 存储过程 | 锁订单/客户，校验余额与额度，扣款、写流水、置 paid |
| sp_ship_order | 存储过程 | 锁订单，校验 paid，逐项锁库存并扣减，写发货记录，置 shipped |
| sp_cancel_order | 存储过程 | 仅待付款订单可取消 |
| sp_generate_purchase | 存储过程 | 按供应商汇总待采购缺书，生成采购单与明细，缺书置 ordered |
| sp_receive_purchase | 存储过程 | 游标遍历采购明细，加库存、关闭缺书，采购单置 received |
| sp_adjust_stock | 存储过程 | 盘点/补货调整库存，校验非负并记录流水 |
| sp_set_credit_level | 存储过程 | 管理员调整客户信用等级 |

事务与锁：sp_place_order、sp_pay_order、sp_ship_order、sp_receive_purchase、sp_adjust_stock 均自行 START TRANSACTION/COMMIT，异常时 ROLLBACK 并 RESIGNAL；涉及余额、订单、库存的行使用 SELECT … FOR UPDATE，防止并发超卖与重复扣款。应用连接使用 autocommit，多语句业务要么在存储过程内完成，要么在应用层显式 begin/commit。

### 3.9 从模型到 DDL 的映射与取舍

- 实体映射为表；1:N 关系在 N 端保存外键；M:N 关系（书目-作者、书目-关键字、供应商-书目）拆为带复合主键的关联表；1:1（书目-库存、订单-发货）用共享主键或唯一外键表达。
- 作者有序：book_author 的主键为 (isbn, author_order)，并唯一约束 (isbn, author_id)，同时满足“有序”和“同一作者不重复”。
- 丛书：book.series_id 可空，允许单本书不属于丛书；一个丛书包含多本书。
- 缺书登记不强制引用 book：指导书要求“书库中没有找到时”也能登记，因此 isbn/title/publisher 以文本快照保存，供应商与客户仍受外键约束。
- 分次发货为可选项，未实现；shipment.order_id 唯一，保持一单一发货，简化库存与状态一致性。
- 价格与折扣写入订单明细快照，后续调价不影响历史订单。
- 未使用分区、JSON 列或冗余汇总表：当前数据规模下索引足够，汇总由视图实时计算，避免维护成本；更大规模可增加按月订单分区与销售汇总表。

## 四、数据库实现与迁移

### 4.1 脚本清单

| 文件 | 内容 | 执行顺序 | 幂等/重复执行策略 |
|---|---|---|---|
| db/01_schema.sql | 建库、20 张表、主外键、CHECK、索引 | 1 | 先 DROP DATABASE 再 CREATE，完整重置 |
| db/02_seed.sql | 信用等级、出版社、作者、书目、库存、供应商、客户种子数据 | 2 | 依赖 01 的空库；重复执行会主键冲突，因此必须与 01 一起重跑 |
| db/03_programmability.sql | 7 视图、4 触发器、10 存储过程 | 3 | 每个对象先 DROP IF EXISTS 再 CREATE，可单独重跑 |
| db/04_demo.sql | 演示订单：已发货订单、待付款订单、缺书登记 | 4 | 每次重置后执行一次，产生固定演示状态 |
| db/05_security.sql | 应用账户 bookstore_app 与最小权限授权 | 5 | CREATE USER IF NOT EXISTS + ALTER USER，可重复执行 |

### 4.2 执行顺序与命令

```bash
# 容器已存在时
docker start mysql
for f in db/01_schema.sql db/02_seed.sql db/03_programmability.sql \
         db/04_demo.sql db/05_security.sql; do
  docker exec -i -e MYSQL_PWD=123456 mysql \
    mysql -uroot --default-character-set=utf8mb4 < "$f"
done

# 启动应用（使用项目虚拟环境）
.venv/bin/python app/app.py
```

项目提供 `init_db.sh` 与 `run.sh` 封装上述命令；应用默认连接 127.0.0.1:10006，数据库 bookstore，应用账户 bookstore_app。

### 4.3 关键 DDL 与存储程序

缺书登记唯一性使用生成列，完成/取消后自动放行：

```sql
open_flag TINYINT GENERATED ALWAYS AS
  (CASE WHEN status IN ('open','ordered') THEN 1 ELSE NULL END) STORED,
UNIQUE KEY uk_shortage_open (isbn, open_flag)
```

作者数量与顺序由触发器强制，错误以 SQLSTATE 45000 返回：

```sql
CREATE TRIGGER trg_book_author_bi BEFORE INSERT ON book_author
FOR EACH ROW
BEGIN
  IF NEW.author_order < 1 OR NEW.author_order > 4 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '作者顺序必须在1-4之间';
  END IF;
  IF (SELECT COUNT(*) FROM book_author WHERE isbn = NEW.isbn) >= 4 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '每本书最多4位作者';
  END IF;
END;
```

下单过程在事务中完成订单、明细、计价与缺书登记；库存不足不阻塞下单，而是进入采购队列：

```sql
INSERT INTO order_item(order_id, isbn, qty, unit_price, discount, subtotal)
SELECT p_order_id, j.isbn, j.qty, b.price, v_discount,
       ROUND(b.price * (1 - v_discount) * j.qty, 2)
FROM JSON_TABLE(p_items, '$[*]' COLUMNS(
       isbn CHAR(13) PATH '$.isbn', qty INT PATH '$.qty')) j
JOIN book b ON b.isbn = j.isbn;

OPEN cur;
read_loop: LOOP
  FETCH cur INTO v_isbn, v_title, v_publisher, v_qty;
  IF v_done THEN LEAVE read_loop; END IF;
  SET v_supplier = (SELECT supplier_id FROM supplier_book
                     WHERE isbn = v_isbn ORDER BY supply_price LIMIT 1);
  INSERT INTO shortage(isbn,title,publisher,supplier_id,qty,status,customer_id)
  VALUES (v_isbn,v_title,v_publisher,v_supplier,v_qty,'open',v_cust)
  ON DUPLICATE KEY UPDATE qty = qty + v_qty;
END LOOP;
CLOSE cur;
```

付款与发货均为“锁行—校验—更新—写流水”的短事务；发货逐项检查库存，任一不足则整体回滚：

```sql
START TRANSACTION;
SELECT status INTO v_status FROM orders WHERE order_id = p_order FOR UPDATE;
IF v_status <> 'paid' THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '只有已付款订单可以发货';
END IF;
SELECT qty INTO v_stock FROM stock WHERE isbn = v_isbn FOR UPDATE;
IF v_stock < v_qty THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '库存不足，无法发货';
END IF;
UPDATE stock SET qty = qty - v_qty WHERE isbn = v_isbn;
INSERT INTO shipment(order_id, carrier, tracking_no) VALUES (p_order, p_carrier, p_tracking);
UPDATE orders SET status='shipped', shipped_at=NOW() WHERE order_id=p_order;
COMMIT;
```

### 4.4 初始化结果

| 项目 | 结果 |
|---|---|
| 表 | 20 |
| 视图 | 7 |
| 存储过程 | 10 |
| 触发器 | 4 |
| 外键 | 22 |
| 索引 | 49 |
| 种子书目 | 16 |
| 种子客户 | 4 |
| 演示订单 | 2（1 已发货、1 待付款） |
| 缺书登记 | 2（1 自动、1 手工未入库书目） |

### 4.5 回滚与迁移

`01_schema.sql` 的 DROP DATABASE 是完整的结构回滚；`03_programmability.sql` 可单独重跑以回滚视图/过程/触发器定义。数据级回滚使用 `evidence/bookstore_backup.sql.gz` 做异库恢复或覆盖恢复。迁移脚本按编号顺序执行，不修改已执行脚本；新增变更应追加 06_ 前缀脚本。

## 五、应用设计与实现

### 5.1 总体架构

系统采用 B/S 结构：顾客和管理员通过浏览器访问 Flask 应用；Flask 负责会话、权限、表单校验与页面渲染；PyMySQL 以参数化 SQL 访问 MySQL。业务规则集中在数据库端（约束、触发器、存储过程、视图），应用层不重复实现计价、扣款、扣库存等规则。

![图 5-1 系统架构](img/arch.png)

### 5.2 技术选型

选择 Flask + Jinja + PyMySQL，原因：课程设计重点是数据库而不是前端框架；服务端渲染无需 Node 构建，单进程即可演示；PyMySQL 支持存储过程调用、事务与 DictCursor；Werkzeug 自带 PBKDF2 口令哈希，避免明文口令。

### 5.3 模块与路由

| 模块 | 路由 | 说明 |
|---|---|---|
| 书目浏览 | GET /、GET /book/<isbn> | 全部/按字段检索、详情、库存状态 |
| 购物车 | POST /cart/add、POST /cart/remove、GET /cart | 会话购物车，按信用折扣试算 |
| 结算下单 | GET/POST /checkout | 需登录；调用 sp_place_order |
| 账户 | GET/POST /login、GET/POST /register、POST /logout | 注册、登录、退出 |
| 客户订单 | GET /orders、GET /orders/<id>、POST /orders/<id>/pay、POST /orders/<id>/cancel | 订单列表、详情、付款、取消 |
| 充值 | POST /topup | 演示用在线充值，调用 sp_topup |
| 缺书 | GET/POST /shortage | 顾客登记与查看自己的登记 |
| 管理登录 | GET/POST /admin/login、POST /admin/logout | 管理员会话 |
| 管理控制台 | GET /admin | 统计、最近订单、低库存、畅销榜 |
| 书目库存 | GET /admin/books、POST /admin/books/add、GET/POST /admin/books/<isbn>、POST /admin/books/<isbn>/stock | 新增/编辑、库存调整、流水 |
| 缺书采购 | GET /admin/shortages、POST /admin/shortages/purchase、POST /admin/purchases/<id>/receive | 汇总采购、到货入库 |
| 订单发货 | GET /admin/orders、POST /admin/orders/<id>/ship | 状态筛选、发货扣库存 |
| 供应商 | GET/POST /admin/suppliers、POST /admin/suppliers/supply | 供应商与供货报价 |
| 客户信用 | GET /admin/customers、POST /admin/customers/<id>/topup、POST /admin/customers/<id>/credit | 入账、等级调整 |

### 5.4 数据访问与安全

- 所有 SQL 使用 `%s` 占位符由 PyMySQL 转义，路由中不存在字符串拼接的 SQL；动态查询只拼接固定的 WHERE 片段。
- 顾客口令使用 `generate_password_hash`（PBKDF2-SHA256，600000 次迭代）写入 password_hash；登录使用 `check_password_hash` 常量时间比较。
- 会话使用 Flask 签名 Cookie，HttpOnly、SameSite=Lax；管理员会话与客户会话分离，管理路由统一 `admin_required` 装饰器。
- 管理员账号不落库，账号与口令来自环境变量；演示账号见 README，部署时必须覆盖。
- 数据库应用账户 bookstore_app 只有 DML + EXECUTE 权限，无法 DROP/ALTER；建表与迁移使用 root。
- 客户只能读取自己的订单与缺书记录；订单付款/取消先校验 customer_id 归属。
- 表单校验：书号 13 位数字、价格和数量为正、地址非空、登录 ID 3–30 位字母数字下划线。
- 已知限制：演示应用未加 CSRF token、未限流、使用 Flask 开发服务器与 HTTP；真实部署应加 CSRF、TLS、反向代理与登录限流。

### 5.5 事务边界与异常处理

下单、付款、发货、采购生成/入库、库存调整都在存储过程内部完成事务；任一校验失败由 SIGNAL SQLSTATE 45000 抛出，过程先 ROLLBACK 再 RESIGNAL。应用捕获 `pymysql.MySQLError`，把数据库返回的中文消息作为 flash 呈现给用户，不暴露堆栈。新增书目涉及 book、book_author、book_keyword、stock 多表写入，应用层显式 begin/commit，异常 rollback。PyMySQL 连接在请求结束时关闭，避免连接泄漏。

### 5.6 界面与演示

![图 5-2 书目首页与检索](img/01_home.png)

![图 5-3 顾客订单与账户](img/03_orders.png)

![图 5-4 管理控制台](img/04_admin.png)

![图 5-5 缺书登记与采购](img/05_purchase.png)

### 5.7 部署与演示步骤

1. 启动容器：`docker start mysql`。
2. 初始化数据库：`./init_db.sh`（重置为演示状态）。
3. 启动应用：`./run.sh`，浏览器访问 `http://127.0.0.1:5000/`。
4. 顾客演示：以 zhangsan/123456 登录，检索“机器学习”，加入购物车 3 本并结算；订单为待付款，缺书登记自动生成；充值后付款。
5. 管理端演示：访问 `/admin/login`，admin/123456 登录；在“订单发货”对已付款订单发货；在“缺书采购”按供应商生成采购单并确认到货，缺书关闭、库存增加；在“客户信用”入账或调整等级。
6. 重置演示：再次执行 `./init_db.sh`。

## 六、测试记录

### 6.1 测试方法

数据库测试使用 `tests/test_db.py`（PyMySQL，独立测试书目与测试客户，结束后清理），覆盖约束、触发器、存储过程与事务回滚；端到端测试使用 `tests/test_http.sh`（curl 会话 + SQL 核对），覆盖注册、下单、付款、充值、发货与管理员操作；备份测试使用 `tests/backup_test.sh`；性能测试使用 `tests/perf_test.py`。结果为实际执行输出，保存在 evidence/ 目录。

### 6.2 数据库约束与事务用例

| 编号 | 需求 | 前置条件 | 输入/步骤 | 预期结果 | 实际结果 | 证据 | 结论 |
|---|---|---|---|---|---|---|---|
| D-01 | R01、BR6 | 测试书目已有 4 位作者 | 插入第 5 位作者 | 触发器拒绝，错误 1644 | 拒绝并提示“每本书最多4位作者” | evidence/sql_tests.txt | 通过 |
| D-02 | R01、BR6 | 测试书目已有 10 个关键字 | 插入第 11 个关键字 | 触发器拒绝，错误 1644 | 拒绝并提示“每本书最多10个关键字” | evidence/sql_tests.txt | 通过 |
| D-03 | R02、BR4 | 测试书目库存为 0 | UPDATE stock SET qty=-1 | CHECK 拒绝，错误 3819 | 拒绝，库存仍为 0 | evidence/sql_tests.txt | 通过 |
| D-04 | R09、BR3 | 已存在同一书号的 open 缺书 | 再插入一条 open 缺书 | 唯一索引拒绝，错误 1062 | 拒绝，未产生重复记录 | evidence/sql_tests.txt | 通过 |
| D-05 | R06、NFR2 | 测试客户存在 | 用不存在的书号下单 | 45000 错误且订单回滚 | 订单数不变，无残留明细 | evidence/sql_tests.txt | 通过 |
| D-06 | R05、R07、BR5、BR7 | 一级信用、余额 0 | 下单 128 元书目后付款；再对未付款订单发货 | 付款与发货均被拒绝，订单仍待付款 | 付款报“余额不足”，发货报“只有已付款订单可以发货” | evidence/sql_tests.txt | 通过 |
| D-07 | R03、R09、BR3 | 测试书目库存 0 | 下单 2 本 | 生成 open 缺书，数量 2 | 缺书数量 2，订单可取消 | evidence/sql_tests.txt | 通过 |
| D-08 | R07、R08、BR4 | 测试客户已充值 100 元 | 下单 1 本、付款、发货；再次付款/发货 | 第一次成功；库存 5→4；重复操作被拒绝；流水 reason=sale | 与预期一致 | evidence/sql_tests.txt | 通过 |

### 6.3 端到端 HTTP 用例

| 编号 | 需求 | 前置条件 | 输入/步骤 | 预期结果 | 实际结果 | 证据 | 结论 |
|---|---|---|---|---|---|---|---|
| H-01 | R12、NFR3 | 管理员账号 | 错误口令登录 | 拒绝并提示 | 提示“管理员账号或密码错误” | evidence/http_tests.txt | 通过 |
| H-02 | NFR3 | 无 | 使用 `' OR 1=1 --` 作为登录 ID | 参数化查询使注入失效 | 提示“登录ID或密码错误” | evidence/http_tests.txt | 通过 |
| H-03 | R12 | 管理员 | admin/123456 登录 | 进入控制台 | 控制台返回 200 | evidence/http_tests.txt | 通过 |
| H-04 | R01、R02 | 管理员已登录 | 新增测试书目，库存 3 | 书目与库存行创建 | 库存查询为 3 | evidence/http_tests.txt | 通过 |
| H-05 | R04 | 新登录 ID | 注册并自动登录 | 进入客户会话 | 订单页显示账户余额 | evidence/http_tests.txt | 通过 |
| H-06 | R06 | 已登录、库存 3 | 加购 5 本并结算 | 生成订单，金额按 9 折 | 订单金额 90.00，状态 pending | evidence/http_tests.txt | 通过 |
| H-07 | R09、BR3 | 订单已生成 | 查询缺书登记 | 同一书号一条 open，数量 5 | 与预期一致 | evidence/http_tests.txt | 通过 |
| H-08 | R05、R07 | 一级信用、余额 0 | 付款 | 拒绝，订单保持 pending | 提示“余额不足”，状态不变 | evidence/http_tests.txt | 通过 |
| H-09 | R05 | 管理员 | 给客户入账 500 元后付款 | 付款成功，余额 410，订单 paid | 与预期一致 | evidence/http_tests.txt | 通过 |
| H-10 | R08、BR4 | 订单 paid，库存 3、需求 5 | 发货 | 拒绝，提示库存不足 | 与预期一致 | evidence/http_tests.txt | 通过 |
| H-11 | R02、R08 | 库存不足 | 管理员补货 5 本后发货 | 发货成功，库存 8−5=3 | 与预期一致 | evidence/http_tests.txt | 通过 |
| H-12 | R08 | 已发货 | 查询订单状态与库存 | shipped，库存 3 | 与预期一致 | evidence/http_tests.txt | 通过 |
| H-13 | R02 | 已发货 | 查询 stock_log | 存在 reason=sale 的流水 | 与预期一致 | evidence/http_tests.txt | 通过 |
| H-14 | R03 | 管理员 | 生成采购单并入库 | 库存增加，缺书关闭 | 采购单 received，库存 2→5 | 手工演示与截图 | 通过 |
| H-15 | R11 | 客户已登录 | 查看订单列表与详情 | 显示金额、状态、发货信息 | 与预期一致 | evidence/http_tests.txt | 通过 |

说明：H-14 在演示环境实际执行（订单 2 的《机器学习》缺书由供应商 4 生成采购单并入库，库存 2→5），页面截图见图 5-5。

### 6.4 备份、恢复与性能测试

| 编号 | 测试 | 预期 | 实际 | 证据 |
|---|---|---|---|---|
| B-01 | mysqldump 逻辑备份 | 生成可恢复压缩文件并输出 SHA-256 | 16 KB，SHA-256 5d5004f1…49a7，174 ms | evidence/backup.txt |
| B-02 | 异库恢复到 bookstore_restore | 20 张表行数一致，视图 7/过程 10/触发器 4 一致 | 全部一致，恢复 1044 ms | evidence/backup.txt |
| B-03 | 数据核验 | 订单逐行一致，CHECKSUM 一致 | 一致 | evidence/backup.txt |
| P-01 | 10 万订单索引对比 | 建索引后查询显著变快 | 中位数 9.22 ms→0.21 ms，约 44.9 倍 | evidence/perf.txt |

### 6.5 并发与恢复说明

重复付款与重复发货通过“订单状态检查 + FOR UPDATE 行锁”拒绝：第二次调用时状态已不是 pending/paid，直接 SIGNAL，不会重复扣款或扣库存。D-08 与 H-10 覆盖了该路径。恢复测试在独立库 bookstore_restore 完成，避免影响演示库；恢复后删除恢复库，备份文件保留。

## 七、性能分析与优化

### 7.1 数据规模与基线

在独立库 bookstore_perf 中建立 100000 行订单表 perf_orders（2000 个客户，状态随机分布）和 33333 行明细表，模拟订单量增长后的客户订单查询：

```sql
SELECT COUNT(*), IFNULL(SUM(total_amount),0)
FROM perf_orders
WHERE customer_id = 777 AND status IN ('paid','shipped');
```

基线只有主键索引。执行计划为全表扫描（Table scan，100039 行，actual time 约 148 ms），5 次应用层耗时中位数 9.22 ms（缓冲池已预热）。

### 7.2 优化措施

新增组合索引 `(customer_id, status)`，覆盖过滤条件并可直接回表取金额：

```sql
CREATE INDEX idx_perf_customer_status ON perf_orders(customer_id, status);
```

### 7.3 结果

| 阶段 | 5 次耗时（ms） | 中位数 | 执行计划 |
|---|---|---|---|
| 建索引前 | 9.22、9.21、9.91、9.18、9.27 | 9.22 ms | Table scan 100039 行 |
| 建索引后 | 0.21、0.22、0.21、0.20、0.19 | 0.21 ms | Index range scan，23 行 |

EXPLAIN ANALYZE 关键输出：

```text
建索引前：
-> Filter: ((customer_id = 777) and (status in ('paid','shipped')))
   (actual time=15.3..291 rows=23 loops=1)
   -> Table scan on perf_orders (actual time=0.309..148 rows=100000 loops=1)

建索引后：
-> Index range scan on perf_orders using idx_perf_customer_status
   over (customer_id = 777 AND status = 'paid') OR (customer_id = 777 AND status = 'shipped')
   (actual time=0.0629..0.132 rows=23 loops=1)
```

结论：组合索引把扫描行数从 10 万降到 23，应用层中位耗时下降约 44.9 倍。结果集与聚合值前后一致。副作用是写入时多维护一个索引、占用少量空间；对订单写入频率远低于查询的网上书店场景可接受。真实库中对应索引为 `orders(customer_id, order_date)` 与 `orders(status, order_date)`，可覆盖客户订单与管理端筛选；书目检索当前使用 title 前缀索引，中文模糊查询在数据量更大时可引入 ngram 全文索引。

## 八、备份、恢复与安全

### 8.1 备份与恢复

备份命令（容器内 mysqldump，--single-transaction 保证一致性，包含存储过程、触发器、事件）：

```bash
docker exec -e MYSQL_PWD=123456 mysql mysqldump -uroot \
  --single-transaction --routines --triggers --events --no-tablespaces \
  --set-gtid-purged=OFF bookstore | gzip -9 > evidence/bookstore_backup.sql.gz
```

恢复：新建空库 bookstore_restore，解压后通过 mysql 客户端导入；不覆盖生产库，验证后再切换。实测：备份 174 ms、恢复 1044 ms、压缩文件 16 KB；SHA-256 记录于 evidence/bookstore_backup.sha256。20 张表行数逐一比对一致，7 个视图、10 个存储过程、4 个触发器全部恢复，订单逐行比对与 CHECKSUM TABLE 一致。

RPO：本次备份完成时点（2026-12-10 16:14:26），即最多丢失该时点之后的数据；RTO：异库恢复 1044 ms（不含应用切换）。生产环境应结合 binlog 做时间点恢复，并定期演练。

### 8.2 账户与权限

| 账户 | 用途 | 权限 |
|---|---|---|
| root | 建库、迁移、备份 | 全部（仅本地课程环境） |
| bookstore_app | 应用运行 | SELECT、INSERT、UPDATE、DELETE、EXECUTE ON bookstore.* |

应用不使用 root 连接；口令哈希不进入视图；管理员口令从环境变量读取；错误信息不返回 SQL 与堆栈。已通过 SQL 注入式登录用例验证参数化查询有效。

### 8.3 安全测试与局限

已完成：注入式登录失败、越权访问他人订单返回 404、未付款发货被拒绝、重复付款/发货被拒绝、应用账户无 DDL 权限。待加强：CSRF token、登录限流、HTTPS、审计日志、备份文件加密；演示环境的在线充值为模拟功能，接入真实支付前必须做签名与对账。

## 九、问题排查与总结

### 9.1 典型问题

问题一：手工缺书登记无法插入未入库书号。现象：插入 `9787111111111` 报外键错误 1452。原因：shortage.isbn 设了指向 book 的外键，而需求允许登记书库中不存在的书。解决：移除该外键，保留书号、书名、出版社文本快照；供应商与客户外键保留。防复发：可选书目与必选实体分开建模，需求评审时检查“可空/可不存在”的语义。

问题二：书目编辑页缺少目录与简介。现象：后台编辑页读取 v_book_catalog 时模板字段为空。原因：视图只包含列表所需字段，未包含 toc/description。解决：视图补充 b.toc、b.description、b.cover_url，编辑页分别绑定两个 textarea。防复发：视图按消费场景列出字段，并用页面冒烟测试覆盖所有后台页面。

问题三：自动化测试自身误报。现象：H-06 之后的用例因会话 Cookie 未保存而购物车为空，付款用例因 curl `-X POST` 跟随 302 仍用 POST 而拿不到页面。原因：curl 未使用 `-c` 保存更新后的会话 Cookie；`-X POST` 强制重定向后的方法。解决：加 `-c`，改用 `-d ""` 让 curl 按 302 规则转为 GET。防复发：测试脚本封装请求函数，统一处理 Cookie 与重定向。

### 9.2 目标达成与局限

已完成需求分析、E-R、关系模式、规范化、数据字典、完整性、索引、视图、触发器、存储过程、应用、测试、性能与备份恢复的完整链路；系统可演示两类角色与主要业务闭环。局限：未实现真实支付、邮件通知、分次发货、按月自动信用调整与询价；并发测试以重复付款/发货为主，未做高并发压测；前端为服务端渲染，未做移动端专门适配。

后续可扩展：支付回调与对账、消息队列通知、订单分次发货、信用等级月度事件、ngram 全文检索、订单按月分区与销售汇总表、Prometheus 监控与慢查询告警。

## 十、生成式人工智能使用披露

本项目使用了生成式人工智能辅助开发，具体如下：

| 项目 | 内容 |
|---|---|
| 工具/模型 | omp 编码助手，模型 by/deepseek-v4.1-flash-1017 |
| 使用日期 | 2026-12-10 |
| 用途 | 需求条目梳理；DDL、视图、触发器、存储过程初稿；Flask 路由与模板初稿；测试脚本、E-R/架构图 DOT、报告初稿排版 |
| 关键提示词摘要 | “根据指导书任务 15–17 设计网上书店管理系统，MySQL 用 Docker 容器 mysql，新建数据库，完成需求分析、设计、实现并可演示”；“为缺书登记设计同一书号只允许一条未完成记录”；“生成 10 万订单索引对比测试并给出 EXPLAIN ANALYZE” |
| AI 输出发现的问题 | shortage.isbn 外键阻止未入库书目登记；v_book_catalog 缺少 toc/description 导致编辑页字段缺失；测试脚本 Cookie 与重定向处理错误；部分触发器缺少 DELIMITER 导致语法错误 |
| 人工修改 | 移除不合适的外键并保留快照字段；补全视图字段与编辑表单；修正测试脚本；逐条审查表名、列名、连接条件、NULL 与状态边界 |
| 验证方法 | 8 个数据库用例、15 个 HTTP 用例、备份异库恢复核验、EXPLAIN ANALYZE 与 5 次耗时、浏览器实际操作截图 |
| 责任声明 | AI 仅作为候选方案生成与审查工具，作者对提交的数据库设计、代码、测试数据和报告内容负责；未使用 AI 伪造运行结果 |

## 十一、个人贡献

本项目为单人完成。本人负责：需求分析与业务规则整理；E-R 与关系模式设计；20 张表、22 个外键、CHECK/唯一索引/生成列；7 个视图、4 个触发器、10 个存储过程；种子与演示数据；Flask 应用全部路由与页面；数据库与 HTTP 测试脚本；性能对比与备份恢复；报告与图表。Git 初始提交为 522cbee5c94db77f5dc8fdf89612c6564c5ae3cf，提交内容包含 db/、app/、tests/、docs/、README 与运行脚本。本人能够解释数据模型、关键存储过程、事务边界与测试结果。

## 十二、附件清单

- [√] 源代码：app/（Flask 应用、模板、样式）
- [√] DDL/迁移/回滚脚本：db/01_schema.sql 至 db/05_security.sql
- [√] 测试数据：db/02_seed.sql、db/04_demo.sql
- [√] 测试证据：evidence/sql_tests.txt、http_tests.txt、backup.txt、perf.txt
- [√] 执行计划：evidence/perf.txt 中的 EXPLAIN ANALYZE
- [√] 备份恢复证据：evidence/bookstore_backup.sql.gz、.sha256、backup.txt
- [√] 运行部署说明：README.md、init_db.sh、run.sh
- [√] AI 使用记录：本报告第十节
- [√] 其他：docs/img 下的 E-R 图、架构图与界面截图