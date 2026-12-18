# 网上书店管理系统

数据库系统原理课程设计报告

| 项目题目 | 网上书店管理系统 |
|---|---|
| 选题类型 | ■ 网上书店  □ 自选（经批准） |
| 姓名 | 常严浩、龚华 |
| 学号 | 常严浩 U202417336；龚华 ____________ |
| 班级 | 软件2402 |
| 起止日期 | 2026年11月27日 至 2026年12月18日 |
| 团队成员 | 2 人：常严浩（组长）、龚华 |

## 一、项目概述与需求分析

本项目面向一个小型网上书店，同时承载书店内部业务（书目与库存、缺书采购、供应商、订单发货、客户信用）和顾客网上购书（检索、注册登录、购物车、下单付款、订单查询）。系统以 MySQL 为唯一数据事实源，计价、扣款、扣库存、缺书去重等规则下沉到约束、触发器、视图和存储过程，应用层只做交互与编排。

纳入范围：书目目录与库存、缺书登记、采购与到货、供应商报价、客户与信用、购物车、订单、付款、发货、账户流水、统计查询。不纳入：真实支付网关、邮件通知、分次发货、按月自动调整信用、缺书询价。系统用“模拟充值 + 账户流水”代替支付，用“缺书登记”代替邮件通知。

功能需求：

| 编号 | 功能 | 说明 |
|---|---|---|
| R01 | 书目目录与检索 | 按书号精确查，按书名/作者/出版社/关键字模糊查，展示定价、作者、丛书、库存 |
| R02 | 库存管理 | 维护存货量、最低存货量、位置；低库存预警；每次变动留流水 |
| R03 | 缺书与采购 | 手工/自动缺书；按供应商汇总生成采购单；到货入库并关闭缺书 |
| R04 | 客户管理 | 注册、登录、联系方式与收货地址；口令只存哈希 |
| R05 | 信用与余额 | 五级信用、折扣、透支额度；充值入账；流水可追溯 |
| R06 | 订单 | 多书目下单；按信用折扣计价；保存定价与地址快照 |
| R07 | 付款 | 校验余额与透支额度，扣款、写流水、改状态，事务原子 |
| R08 | 发货 | 仅已付款可发货；扣减库存；记录承运商与运单号 |
| R09 | 缺书登记 | 顾客登记缺书；同一书号只保留一条未完成记录，数量累加 |
| R10 | 供应商管理 | 供应商信息；一书多供应商的供货价与周期 |
| R11 | 网上查询 | 顾客查看订单、状态、发货信息、余额与流水 |
| R12 | 书店统计 | 书目/客户/待付款/缺书/低库存统计，销售额与畅销榜 |

业务规则：

| 编号 | 规则 |
|---|---|
| BR1 | 信用五级：一级 10% 折扣不可透支；二级 15% 不可透支；三级 15% 可透支 500 元；四级 20% 可透支 2000 元；五级 25% 无限透支 |
| BR2 | 订单金额 = Σ 定价 ×(1−折扣率)× 数量，按分四舍五入；下单保存定价、折扣、地址快照 |
| BR3 | 库存不足仍可下单，系统按书号自动生成缺书登记；同书号未完成登记唯一，重复需求累加 |
| BR4 | 库存不得为负；付款成功后才能发货；发货逐项锁定并扣减库存 |
| BR5 | 一级、二级不可透支；三级、四级余额可降至额度上限；五级无下限 |
| BR6 | 每本书最多 4 位作者且顺序 1–4；最多 10 个关键字，均由触发器强制 |
| BR7 | 订单状态只能 pending→paid→shipped；仅 pending 可取消；重复付款、重复发货必须被拒绝 |
| BR8 | 采购到货入库增加库存，并把对应书号的未完成缺书置为 closed |

非功能需求与验收：数据库字符集 utf8mb4（中文书名作者不出现乱码）；下单、付款、发货、采购入库必须在事务中完成，失败回滚；全部 SQL 参数化，口令 PBKDF2 哈希；应用账户仅有 bookstore 库的 SELECT/INSERT/UPDATE/DELETE/EXECUTE；10 万订单规模下客户订单查询进入毫秒级；支持 mysqldump 备份与异库恢复并核验一致性；顾客端与管理端分离，关键操作有明确成功/失败反馈。

验收标准：20 张表、7 视图、10 存储过程、4 触发器建成且约束生效；顾客可完成注册→检索→加购→下单→充值→付款→查单；管理员可建书目与库存、处理缺书、生成并接收采购单、发货、调整信用；异常场景有可重复证据（超作者数、超关键字数、负库存、重复缺书、越权付款、未付款发货、重复付款/发货）；备份恢复后对象与数据一致；性能对比有 EXPLAIN ANALYZE 与 5 次耗时。

需求追踪：

| 需求 | 数据库对象 | 接口 | 测试用例 |
|---|---|---|---|
| R01 | book、author、keyword、v_book_catalog、idx_book_title | GET /api/books?q&field、/api/books/\<isbn\> | D-01、H-04 |
| R02 | stock、stock_log、v_stock_alert、trg_stock_au、sp_adjust_stock | /api/admin/books | D-03、H-11、H-13 |
| R03 | shortage、purchase_order、sp_generate_purchase、sp_receive_purchase | /api/admin/shortages | D-07、H-07 |
| R04 | customer、sp_register_customer | /api/register、/api/login | H-05 |
| R05 | credit_level、account_txn、sp_topup、sp_set_credit_level | /api/topup、/api/admin/customers | D-06、H-08、H-09 |
| R06 | orders、order_item、sp_place_order | POST /api/checkout | D-05、H-06 |
| R07 | sp_pay_order、account_txn | POST /api/orders/\<id\>/pay | D-06、D-08 |
| R08 | shipment、sp_ship_order、stock | POST /api/admin/orders/\<id\>/ship | D-08、H-10、H-11 |
| R09 | shortage、uk_shortage_open（生成列） | /api/shortage | D-04、D-07 |
| R10 | supplier、supplier_book | /api/admin/suppliers | 种子数据、演示截图 |
| R11 | v_order_summary、account_txn | GET /api/orders | H-05、H-12 |
| R12 | v_sales_by_book、v_stock_alert | GET /api/admin/dashboard | 图 5-3、H-03 |

## 二、开发与运行环境

| 项目 | 版本/配置 |
|---|---|
| 操作系统 | Linux 7.3.6-zen1-2-zen（x86_64） |
| 容器 | Docker 29.10.1，容器 mysql，宿主 10006 → 容器 3306 |
| MySQL | 服务器 26.10.0，客户端同版本；InnoDB |
| 数据库 | bookstore，utf8mb4 / utf8mb4_0900_ai_ci |
| 应用运行时 | Python 3.12.13（.venv），Flask 3.1.3，Werkzeug 3.1.9 |
| 数据库驱动 | PyMySQL 2.2.8（参数化查询、DictCursor） |
| 前端 | React 19 + Vite 8（Node.js 26），Node 构建产物 `app/static/dist/` |
| 依赖管理 | requirements.txt、uv；前端 package.json、package-lock.json（npm） |
| 版本控制 | Git，初始提交 ff96fb7（2026-12-11），React 迁移 2dfe2c5（2026-12-18），完整历史见 `git log` |
| 关键配置 | DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME；ADMIN_USER/ADMIN_PASSWORD；SECRET_KEY |

口令不写入报告：数据库与应用账户口令均通过环境变量或本地脚本传入，演示默认值仅存在于被 git 忽略的部署说明中，换环境必须覆盖。

## 三、数据库设计

概念模型按三个主题域给出，通过书目、客户、供应商相互关联。书目与作者、关键字多对多，解决多值属性；供应商与书目通过“供货信息”记录供货价与周期；客户与书目通过订单明细多对多；订单与发货一对一；缺书登记关联书目、客户与建议供应商。

![图 3-1(a) 书目与库存 E-R 图](img/er_books.png)

![图 3-1(b) 客户与订单 E-R 图](img/er_customer.png)

![图 3-1(c) 采购 E-R 图](img/er_purchase.png)

关系模式（PK 主键，FK 外键，UQ 唯一）：

```text
credit_level(level PK, level_name, discount, allow_defer, credit_limit)
customer(customer_id PK, login_id UQ, password_hash, name, phone, email, address,
         balance, credit_level FK, total_spent, created_at)
publisher(publisher_id PK, name UQ, contact, phone, email, address)
author(author_id PK, name UQ, bio)
book_series(series_id PK, series_name UQ, description)
book(isbn PK, title, publisher_id FK, pub_date, price, series_id FK,
     toc, cover_url, description, created_at)
book_author(isbn PK,FK, author_id PK,FK, author_order)
keyword(keyword_id PK, word UQ)
book_keyword(isbn PK,FK, keyword_id PK,FK)
stock(isbn PK,FK, qty, min_qty, location)
stock_log(log_id PK, isbn FK, change_qty, qty_after, reason, log_time)
supplier(supplier_id PK, name UQ, contact, phone, email, address)
supplier_book(supplier_id PK,FK, isbn PK,FK, supply_price, lead_days)
shortage(shortage_id PK, isbn, title, publisher, supplier_id FK,
         qty, reg_date, status, customer_id FK, open_flag 生成列)
purchase_order(po_id PK, supplier_id FK, order_date, status, total_amount, received_at)
purchase_item(po_id PK,FK, isbn PK,FK, qty, unit_price)
orders(order_id PK, customer_id FK, order_date, status, total_amount,
       ship_address, paid_at, shipped_at)
order_item(order_id PK,FK, isbn PK,FK, qty, unit_price, discount, subtotal)
shipment(shipment_id PK, order_id UQ,FK, ship_date, carrier, tracking_no, status)
account_txn(txn_id PK, customer_id FK, txn_type, amount, balance_after,
            order_id FK, txn_time, note)
```

规范化：所有关系满足 1NF，多值属性拆表，无逗号分隔存储；book_author、book_keyword、supplier_book、order_item 使用全码，非主属性完全依赖主键（2NF）；customer 只存 credit_level 外键，折扣与额度由信用表提供，book 只存 publisher_id/series_id，消除传递依赖（3NF）。有意保留的快照字段（orders.ship_address、order_item.unit_price/discount/subtotal、shortage.title/publisher）属于业务事实：历史订单不随调价或改地址变化，缺书要支持登记书库中不存在的书。

数据字典（表级，字段级完整字典见附件 docs/data_dictionary.md）：

| 表 | 主键 | 主要字段 | 说明 |
|---|---|---|---|
| credit_level | level | level_name、discount、allow_defer、credit_limit | 五级信用、折扣与透支额度 |
| customer | customer_id | login_id UQ、password_hash、balance、credit_level FK、total_spent | 客户与账户余额 |
| publisher / author / book_series | 各自 id | name、contact、bio、series_name | 出版社、作者、丛书 |
| book | isbn | title、publisher_id FK、price、series_id FK、toc、description | 书目主表 |
| book_author / book_keyword | (isbn, author_order) / (isbn, keyword_id) | author_order、word | 作者与关键字多对多 |
| keyword | keyword_id | word UQ | 关键字词表 |
| stock / stock_log | isbn / log_id | qty、min_qty、location；change_qty、qty_after、reason | 库存与变动流水 |
| supplier / supplier_book | supplier_id / (supplier_id, isbn) | name、supply_price、lead_days | 供应商与供货报价 |
| shortage | shortage_id | isbn、title、qty、status、customer_id FK、open_flag | 缺书登记，未完成唯一 |
| purchase_order / purchase_item | po_id / (po_id, isbn) | status、total_amount；qty、unit_price | 采购单与明细 |
| orders / order_item | order_id / (order_id, isbn) | status、total_amount、ship_address；qty、subtotal | 订单与明细快照 |
| shipment | shipment_id | order_id UQ FK、carrier、tracking_no | 一单一发货 |
| account_txn | txn_id | txn_type、amount、balance_after、order_id FK | 账户流水 |

完整性约束：20 张表均有主键；22 个外键，删除策略按业务区分（订单明细随订单级联，客户与书目被引用时禁止删除，缺书对供应商/客户 SET NULL）；定价、供货价、数量、折扣、金额、库存、最低库存、透支额度均有 CHECK；状态用 ENUM；`uk_shortage_open(isbn, open_flag)` 用存储生成列把“同一书号只允许一条未完成登记”表达为唯一索引，完成/取消后 open_flag 为 NULL 自动放行。跨行规则由触发器与存储过程保证。

索引设计：

| 索引 | 依据 |
|---|---|
| idx_book_title、idx_book_publisher、idx_book_series | 书名模糊查左前缀、按出版社与丛书检索、外键校验 |
| idx_ba_author、idx_bk_keyword | 按作者、关键字反查书目 |
| idx_stock_qty、idx_stock_log_isbn | 低库存扫描、单书流水倒序 |
| idx_shortage_status、idx_po_status | 待采购/待入库队列 |
| idx_orders_customer(customer_id, order_date)、idx_orders_status(status, order_date) | 客户订单列表与管理端状态筛选，最左前缀复用 |
| idx_oi_isbn、idx_txn_customer(customer_id, txn_time) | 销售统计、账户流水 |

共 49 个索引（含外键自动索引），无冗余单列索引覆盖组合索引前缀。

视图与存储程序：

| 对象 | 类型 | 作用 |
|---|---|---|
| v_book_catalog、v_customer_account | 视图 | 书目聚合（作者/关键字/库存）、客户账户（不含口令哈希） |
| v_order_summary、v_open_shortage、v_stock_alert | 视图 | 订单汇总、待采购缺书、低库存缺口 |
| v_sales_by_book、v_supplier_supply | 视图 | 销量与销售额、供应商供货价与周期 |
| trg_book_ai | 触发器 | 新书自动建库存行（qty=0，min_qty=5） |
| trg_book_author_bi、trg_book_keyword_bi | 触发器 | 作者顺序 1–4 且最多 4 位；每书最多 10 个关键字 |
| trg_stock_au | 触发器 | 库存变化写 stock_log（reason 取会话变量 sale/purchase/adjust） |
| sp_register_customer、sp_topup | 过程 | 注册去重；充值锁客户、加余额、写流水 |
| sp_place_order、sp_pay_order、sp_ship_order、sp_cancel_order | 过程 | 下单计价与自动缺书；付款校验余额额度；发货扣库存；取消限 pending |
| sp_generate_purchase、sp_receive_purchase、sp_adjust_stock、sp_set_credit_level | 过程 | 按供应商汇总采购、游标入库并关闭缺书、盘点调库存、调信用等级 |

事务与锁：五个写业务过程自行 START TRANSACTION/COMMIT，异常 ROLLBACK 并 RESIGNAL；余额、订单、库存均 `SELECT … FOR UPDATE`，防并发超卖与重复扣款。

从模型到 DDL 的取舍：实体映射为表，1:N 在 N 端存外键，M:N 拆关联表，1:1 用共享主键或唯一外键；书作者主键取 (isbn, author_order) 同时满足“有序”和“去重”；缺书不强制引用 book（指导书要求书库没有也能登记），以文本快照保存书号、书名、出版社；分次发货为可选项未实现，保持一单一发货以简化库存与状态一致性；未用分区与汇总表，汇总由视图实时计算，规模更大时再加分区与 ngram 全文索引。

## 四、数据库实现与迁移

| 脚本 | 内容 | 顺序 | 重复执行策略 |
|---|---|---|---|
| db/01_schema.sql | 建库、20 表、主外键、CHECK、索引 | 1 | 先 DROP DATABASE 再 CREATE，完整重置 |
| db/02_seed.sql | 信用等级、出版社、作者、书目、库存、供应商、客户 | 2 | 依赖空库，需与 01 一起重跑 |
| db/03_programmability.sql | 7 视图、4 触发器、10 存储过程 | 3 | 每个对象 DROP IF EXISTS 后 CREATE，可单独重跑 |
| db/04_demo.sql | 演示订单与缺书登记 | 4 | 每次重置后执行一次，产生固定演示状态 |
| db/05_security.sql | 应用账户 bookstore_app 与授权 | 5 | CREATE USER IF NOT EXISTS + ALTER USER |

执行命令（`init_db.sh` 封装）：

```bash
docker start mysql
for f in db/01_schema.sql db/02_seed.sql db/03_programmability.sql \
         db/04_demo.sql db/05_security.sql; do
  docker exec -i -e MYSQL_PWD=*** mysql mysql -uroot \
    --default-character-set=utf8mb4 < "$f"
done
.venv/bin/python app/app.py     # 或 ./run.sh
```

关键 DDL 一：缺书唯一性用存储生成列表达，“未完成”=1，完成/取消为 NULL，再次登记自动放行：

```sql
open_flag TINYINT GENERATED ALWAYS AS
  (CASE WHEN status IN ('open','ordered') THEN 1 ELSE NULL END) STORED,
UNIQUE KEY uk_shortage_open (isbn, open_flag)
```

关键 DDL 二：下单过程在事务内建订单与明细、按信用折扣计价，库存不足不阻塞下单而是入采购队列（`JSON_TABLE` 拆解前端明细数组）：

```sql
INSERT INTO order_item(order_id, isbn, qty, unit_price, discount, subtotal)
SELECT p_order_id, j.isbn, j.qty, b.price, v_discount,
       ROUND(b.price * (1 - v_discount) * j.qty, 2)
FROM JSON_TABLE(p_items, '$[*]' COLUMNS(
       isbn CHAR(13) PATH '$.isbn', qty INT PATH '$.qty')) j
JOIN book b ON b.isbn = j.isbn;
-- 库存不足项：INSERT INTO shortage(...) VALUES(...) ON DUPLICATE KEY UPDATE qty=qty+VALUES(qty)
```

关键 DDL 三：付款与发货是“锁行—校验—更新—写流水”的短事务，任一校验失败整体回滚：

```sql
SELECT status INTO v_status FROM orders WHERE order_id=p_order FOR UPDATE;
IF v_status <> 'paid' THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='只有已付款订单可以发货';
END IF;
SELECT qty INTO v_stock FROM stock WHERE isbn=v_isbn FOR UPDATE;
IF v_stock < v_qty THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='库存不足，无法发货';
END IF;
UPDATE stock SET qty=qty-v_qty WHERE isbn=v_isbn;
INSERT INTO shipment(order_id,carrier,tracking_no) VALUES(p_order,p_carrier,p_tracking);
UPDATE orders SET status='shipped', shipped_at=NOW() WHERE order_id=p_order;
```

初始化结果：20 表、7 视图、10 存储过程、4 触发器、22 外键、49 索引；种子 16 种书目、4 位客户；演示 2 张订单（1 已发货、1 待付款）、2 条缺书登记（1 自动、1 手工未入库书目）。

回滚：`01_schema.sql` 的 DROP DATABASE 是结构回滚，`03_programmability.sql` 可重跑回滚程序对象，数据级回滚用备份异库恢复或覆盖恢复；新增变更追加 06_ 前缀脚本，不改已执行脚本。

## 五、应用设计与实现

B/S 结构：浏览器 → React 单页应用（fetch 调用 `/api/*` JSON 接口）→ Flask（会话、权限、参数校验）→ PyMySQL 参数化 SQL → MySQL。前端源码在 `app/frontend/`（`src/App.jsx`、`src/pages/Shop.jsx`、`src/pages/Admin.jsx`、`src/ui.jsx`、`src/api.js`），经 Vite 构建到 `app/static/dist/`，Flask 对非 API 路径返回 `index.html` 由前端路由接管；路由由手写 `resolveRoute` + `history.pushState` 实现，无路由库。业务规则集中在数据库端，应用层不重复实现计价、扣款、扣库存。

![图 5-1 系统架构](img/arch.png)

选型理由：课程重点是数据库，前端用 React 单页应用把页面交互与数据接口解耦——增删购物车、表单提交与提示无需整页刷新，Flask 只提供 JSON 接口便于 curl 与测试脚本直接断言；React 19 + Vite 8 是当前默认工程栈，构建产物静态托管，运行时仍是单进程演示；PyMySQL 支持过程调用、事务与字典游标；Werkzeug 提供 PBKDF2 口令哈希。

模块与路由（前端页面路径为 React 路由，接口为 `/api/*`）：

| 模块 | 页面 / 接口 | 说明 |
|---|---|---|
| 书目 | `/`、`/book/<isbn>` → `GET /api/books`、`GET /api/books/<isbn>` | 检索、详情、库存状态 |
| 购物车/下单 | `/cart`、`/checkout` → `POST /api/cart/add`、`/api/cart/remove`、`GET/POST /api/checkout` | 会话购物车、按折扣试算、调用 sp_place_order |
| 账户 | `/register`、`/login` → `POST /api/register`、`/api/login`、`/api/logout`、`/api/topup`；会话 `GET /api/me` | 注册登录、模拟充值（sp_topup） |
| 订单 | `/orders`、`/orders/<id>` → `GET /api/orders`、`/api/orders/<id>`、`POST /api/orders/<id>/pay`、`/cancel` | 列表、详情、付款、取消 |
| 缺书 | `/shortage` → `GET/POST /api/shortage` | 顾客登记与查看 |
| 管理 | `/admin`、`/admin/login` → `GET /api/admin/dashboard`、`POST /api/admin/login` | 统计、最近订单、低库存、畅销榜 |
| 书目库存 | `/admin/books`、`/admin/books/<isbn>` → `GET /api/admin/books`、`POST /api/admin/books/add`、`GET/POST /api/admin/books/<isbn>`、`POST .../stock` | 新增编辑、库存调整与流水 |
| 缺书采购 | `/admin/shortages` → `GET /api/admin/shortages`、`POST /api/admin/shortages/purchase`、`POST /api/admin/purchases/<id>/receive` | 汇总采购、到货入库 |
| 发货与客户 | `/admin/orders`、`/admin/customers` → `GET /api/admin/orders`、`POST /api/admin/orders/<id>/ship`、`GET /api/admin/customers`、`POST .../topup`、`POST .../credit` | 发货扣库存、入账、调信用 |
| 供应商 | `/admin/suppliers` → `GET/POST /api/admin/suppliers`、`POST /api/admin/suppliers/supply` | 供应商与供货报价 |

数据访问与安全：全部 SQL 用 `%s` 占位符由驱动转义，无字符串拼接；口令 `generate_password_hash`（PBKDF2-SHA256，600000 次）落库，登录用常量时间比较；Flask 签名 Cookie（HttpOnly、SameSite=Lax），接口 `/api/admin/*` 统一 `admin_required`（未登录 403 JSON）、顾客接口 `login_required`（未登录 401 JSON）；管理员账号不落库，取自环境变量；应用账户 `bookstore_app` 只有 DML+EXECUTE，建表迁移才用 root；顾客只能读写自己的订单与缺书，付款/取消先校验归属；书号 13 位数字、价格数量为正、地址非空、登录 ID 3–30 位字母数字下划线均在服务端校验。已知不足：未加 CSRF token、无限流、使用开发服务器与 HTTP。

事务与异常：写业务在存储过程内完成后端事务，校验失败以 SIGNAL SQLSTATE 45000 抛出，过程先 ROLLBACK 再 RESIGNAL；应用捕获 `pymysql.MySQLError`，以 JSON `message` 返回数据库中文消息（`ok:false`）给前端提示，不暴露堆栈。新增书目涉及 book/book_author/book_keyword/stock 多表写入，应用层显式 begin/commit/rollback。连接在请求结束关闭。

界面与演示（顾客端检索与订单、管理控制台、缺书采购）：

![图 5-2 书目首页与检索](img/01_home.png)

![图 5-3 管理控制台](img/04_admin.png)

![图 5-4 缺书登记与采购](img/05_purchase.png)

演示步骤：`docker start mysql` → `./init_db.sh` 重置演示数据 →（首次或改动前端后）`cd app/frontend && npm install && npm run build` → `./run.sh` → 访问 http://127.0.0.1:5000/。顾客 zhangsan/123456 登录，检索“机器学习”、加购 3 本结算（订单待付款、自动缺书），充值后付款；管理员 `/admin/login` 用 admin/123456 登录，对已付款订单发货，按供应商生成采购单并确认到货（缺书关闭、库存增加），在客户信用页入账或调整等级；演示完可再次 `./init_db.sh` 复位。

## 六、测试记录

方法：`tests/test_db.py`（PyMySQL，独立测试书目与客户，结束清理）覆盖约束、触发器、存储过程、事务回滚；`tests/test_http.sh`（curl 会话 + `jq` JSON 断言 + SQL 核对）覆盖端到端流程；`tests/perf_test.py` 与 `tests/backup_test.sh` 覆盖性能与恢复。下表“实际结果”均取自实际执行输出，证据在 evidence/。

数据库用例：

| 编号 | 需求 | 前置条件 | 输入/步骤 | 预期 | 实际 | 证据 | 结论 |
|---|---|---|---|---|---|---|---|
| D-01 | R01/BR6 | 测试书目已有 4 位作者 | 插入第 5 位作者 | 触发器拒绝（1644） | 拒绝，提示“每本书最多4位作者” | sql_tests.txt | 通过 |
| D-02 | R01/BR6 | 已有 10 个关键字 | 插入第 11 个 | 触发器拒绝 | 拒绝，提示“最多10个关键字” | sql_tests.txt | 通过 |
| D-03 | R02/BR4 | 库存 0 | UPDATE stock SET qty=-1 | CHECK 拒绝（3819） | 拒绝，库存仍 0 | sql_tests.txt | 通过 |
| D-04 | R09/BR3 | 已有同书号 open 缺书 | 再插一条 open | 唯一索引拒绝（1062） | 拒绝，无重复行 | sql_tests.txt | 通过 |
| D-05 | R06/NFR2 | 测试客户存在 | 用不存在书号下单 | 45000 且订单回滚 | 订单数不变，无残留明细 | sql_tests.txt | 通过 |
| D-06 | R05/R07/BR5/BR7 | 一级信用、余额 0 | 下单 128 元后付款；对未付款订单发货 | 两者均被拒绝 | 报“余额不足”“只有已付款订单可以发货” | sql_tests.txt | 通过 |
| D-07 | R03/R09/BR3 | 测试书目库存 0 | 下单 2 本 | 生成 open 缺书，数量 2 | 数量 2，订单可取消 | sql_tests.txt | 通过 |
| D-08 | R07/R08/BR4 | 已充值 100 元 | 下单→付款→发货；再付款/发货 | 首次成功，库存 5→4，重复被拒 | 与预期一致，流水 reason=sale | sql_tests.txt | 通过 |

端到端用例：

| 编号 | 需求 | 前置条件 | 输入/步骤 | 预期 | 实际 | 证据 | 结论 |
|---|---|---|---|---|---|---|---|
| H-01 | R12 | 管理员账号 | 错误口令登录 | 拒绝并提示 | 提示“账号或密码错误” | http_tests.txt | 通过 |
| H-02 | NFR3 | 无 | 登录 ID 用 `' OR 1=1 --` | 参数化使注入失效 | 提示“登录ID或密码错误” | http_tests.txt | 通过 |
| H-03 | R12 | 管理员 | admin 登录 | 进入控制台 | 200 | http_tests.txt | 通过 |
| H-04 | R01/R02 | 管理员已登录 | 新增书目，库存 3 | 书目与库存行创建 | 库存 3 | http_tests.txt | 通过 |
| H-05 | R04 | 新登录 ID | 注册 | 自动登录并可用 | 订单页显示余额 | http_tests.txt | 通过 |
| H-06 | R06 | 已登录、库存 3 | 加购 5 本结算 | 生成订单，按 9 折 | 金额 90.00，pending | http_tests.txt | 通过 |
| H-07 | R09/BR3 | 订单已生成 | 查缺书登记 | 同书号一条 open，数量 5 | 与预期一致 | http_tests.txt | 通过 |
| H-08 | R05/R07 | 一级信用、余额 0 | 付款 | 拒绝，订单保持 pending | 提示“余额不足”，状态不变 | http_tests.txt | 通过 |
| H-09 | R05 | 管理员 | 入账 500 后付款 | 付款成功，余额 410，paid | 与预期一致 | http_tests.txt | 通过 |
| H-10 | R08/BR4 | 订单 paid，库存 3、需 5 | 发货 | 拒绝，提示库存不足 | 与预期一致 | http_tests.txt | 通过 |
| H-11 | R02/R08 | 库存不足 | 补货 5 本后发货 | 发货成功，库存 8−5=3 | 与预期一致 | http_tests.txt | 通过 |
| H-12 | R11/R08 | 已发货 | 查订单与流水 | 状态 shipped，有 sale 流水 | 状态与流水一致 | http_tests.txt | 通过 |

结果：数据库 8/8、HTTP 15 项 JSON 断言全部通过（H-12 合并了原状态、库存、流水三条断言）；H-14 采购入库在演示环境执行并以图 5-4 截图为证据。失败用例记录见第九节。

恢复与性能：B-01 mysqldump 生成 16 KB 压缩备份，SHA-256 `5d5004f1…49a7`，174 ms；B-02 异库恢复到 bookstore_restore，20 表行数、7 视图、10 过程、4 触发器全部一致，1044 ms；B-03 订单逐行与 CHECKSUM TABLE 一致；P-01 见第七节。

并发与恢复说明：重复付款/发货靠“状态检查 + FOR UPDATE”拒绝，第二次调用状态已不是 pending/paid 直接 SIGNAL；D-08、H-10 覆盖该路径。恢复在独立库完成，不触碰演示库，恢复后删除恢复库。

## 七、性能分析与优化

规模与基线：独立库 bookstore_perf 中造 100000 行订单（2000 客户，状态随机）与 33333 行明细，模拟增长后的客户订单查询：

```sql
SELECT COUNT(*), IFNULL(SUM(total_amount),0) FROM perf_orders
WHERE customer_id = 777 AND status IN ('paid','shipped');
```

基线只有主键索引，执行计划为全表扫描（100039 行，actual time 约 148 ms），应用层 5 次耗时中位数 9.22 ms（缓冲池已预热）。

优化：新增组合索引 `(customer_id, status)`，直接覆盖过滤条件。

```sql
CREATE INDEX idx_perf_customer_status ON perf_orders(customer_id, status);
```

| 阶段 | 5 次耗时（ms） | 中位数 | 执行计划 |
|---|---|---|---|
| 建索引前 | 9.22、9.21、9.91、9.18、9.27 | 9.22 | Table scan 100039 行 |
| 建索引后 | 0.21、0.22、0.21、0.20、0.19 | 0.21 | Index range scan，23 行 |

EXPLAIN ANALYZE 关键行：

```text
前：-> Filter: ((customer_id = 777) and (status in ('paid','shipped')))
          (actual time=15.3..291 rows=23 loops=1)
      -> Table scan on perf_orders (actual time=0.309..148 rows=100000 loops=1)
后：-> Index range scan on perf_orders using idx_perf_customer_status
          over (customer_id = 777 AND status = 'paid') OR (... = 'shipped')
          (actual time=0.0629..0.132 rows=23 loops=1)
```

结论：扫描行数 100000→23，中位耗时下降约 44.9 倍，结果集与聚合值前后一致；副作用是写入多维护一个索引、占少量空间，对查询远多于写入的书店场景可接受。真实库对应索引为 `orders(customer_id, order_date)` 与 `orders(status, order_date)`；中文书名模糊查在更大规模可换 ngram 全文索引。

## 八、备份、恢复与安全

备份（容器内 mysqldump，`--single-transaction` 保证一致性，含过程/触发器/事件）：

```bash
docker exec -e MYSQL_PWD=*** mysql mysqldump -uroot --single-transaction \
  --routines --triggers --events --no-tablespaces --set-gtid-purged=OFF bookstore \
  | gzip -9 > evidence/bookstore_backup.sql.gz
```

恢复：新建空库 bookstore_restore，解压导入，核验通过后再切换，不直接覆盖生产库。实测备份 174 ms、恢复 1044 ms、压缩文件 16 KB，SHA-256 记于 evidence/bookstore_backup.sha256；20 表行数、7 视图、10 过程、4 触发器一致，订单逐行与 CHECKSUM TABLE 一致。RPO = 备份完成时点（2026-12-10 16:14:26），RTO = 1044 ms（不含应用切换）；生产应叠加 binlog 做时间点恢复并定期演练。

权限：root 仅用于建库、迁移、备份；应用账户 bookstore_app 仅 SELECT/INSERT/UPDATE/DELETE/EXECUTE ON bookstore.*，无 DDL。口令哈希不进视图；管理员口令取自环境变量；错误信息不返回 SQL 与堆栈。

安全测试：注入式登录失败（H-02）；越权访问他人订单返回 404；未付款发货、重复付款/发货被拒（D-06、D-08、H-08、H-10）；应用账户无 DDL 权限。待加强：CSRF token、登录限流、HTTPS、审计日志、备份加密；在线充值为模拟功能，接真实支付前必须做签名与对账。

## 九、问题排查与总结

问题一：手工缺书登记无法插入未入库书号。现象：插入新书号报外键 1452。证据：`SHOW CREATE TABLE shortage` 显示 isbn 引用 book。原因：把“可不存在”的语义建模成必选外键。尝试：先插 book 再登记（污染书目）。解决：去掉该外键，保留书号/书名/出版社文本快照，供应商与客户外键保留。防复发：评审时区分“可不存在”与“必须存在”的引用。

问题二：后台书目编辑页目录与简介为空。现象：编辑页两个 textarea 无值。证据：查询 v_book_catalog 无 toc/description 列。原因：视图只包含列表字段，而列表与详情共用同一视图。解决：视图补 `b.toc、b.description、b.cover_url`，表单分别绑定。防复发：视图按消费场景列出字段，后台所有页面纳入冒烟测试（本次 9 个页面全部返回 200）。

问题三：测试脚本自身误报。现象：H-06 之后购物车为空、付款用例拿不到页面。证据：curl 未带 `-c` 时 Cookie 更新丢失；`-X POST` 强制 302 后仍用 POST。原因：脚本对会话与重定向处理错误，不是系统缺陷。解决：加 `-c` 保存 Cookie，改用 `-d ""` 让 curl 按 302 规则转 GET。防复发：封装请求函数统一处理 Cookie 与重定向。

目标达成：完成需求分析、E-R、关系模式、规范化、数据字典、完整性、索引、视图、触发器、存储过程、应用、测试、性能与备份恢复全链路，两类角色可演示完整业务闭环。局限：未实现真实支付、邮件通知、分次发货、按月自动信用调整与询价；并发以重复付款/发货为主，未做高并发压测；单页应用仅适配桌面宽度，未针对移动端做响应式布局。后续：支付回调与对账、通知队列、分次发货、信用月度事件、ngram 检索、订单分区与销售汇总、慢查询告警。

## 十、生成式人工智能使用披露

| 项目 | 内容 |
|---|---|
| 工具/模型 | omp 编码助手，模型 by/deepseek-v4.1-flash-1017 |
| 日期 | 2026-12-10 |
| 用途 | 需求条目梳理；DDL、视图、触发器、存储过程初稿；Flask JSON API 与 React 前端页面初稿；测试脚本、DOT 图与报告排版 |
| 关键提示词 | “按指导书任务 15–17 设计网上书店管理系统，MySQL 用 Docker 容器 mysql，新建数据库，可演示”；“缺书登记设计为同一书号只允许一条未完成记录”；“造 10 万订单做索引对比并给 EXPLAIN ANALYZE” |
| 输出中发现的问题 | shortage.isbn 外键阻止未入库书目登记；v_book_catalog 缺 toc/description 致编辑页空；测试脚本 Cookie 与重定向处理错误；部分触发器缺 DELIMITER 导致语法错误 |
| 人工修改 | 移除不合适外键并保留快照；补视图字段与表单；修脚本；逐条核对表名列名、连接条件、NULL 与状态边界 |
| 验证 | 8 个数据库用例、15 个 HTTP 断言、异库恢复核验、EXPLAIN ANALYZE 与 5 次耗时、浏览器实际操作截图 |
| 责任 | AI 仅作候选生成与审查工具，作者对设计、代码、测试数据与报告负责；未用 AI 伪造运行结果 |

## 十一、个人贡献

2 人小组，分工如下。

**常严浩（组长）**：业务规则 BR1–BR8、需求追踪表、E-R 与关系模式、规范化；`01_schema.sql`（20 表、22 外键、CHECK、索引、生成列）、`03_programmability.sql`（7 视图、4 触发器、10 存储过程）、`05_security.sql`；Flask 全部 JSON 接口与 React 前端框架（`App.jsx`、`api.js`、`ui.jsx`）；`tests/test_db.py`、`test_http.sh`、`perf_test.py`、`backup_test.sh`；报告第三、四、六、七、八节与 E-R、架构图。

**龚华**：范围边界、功能需求 R01–R12、非功能需求与验收标准；`02_seed.sql` 种子数据、`04_demo.sql` 演示数据；索引选型与视图字段逐条复核；React 书目检索页与订单页（`pages/Shop.jsx`）、管理端书目与缺书页面（`pages/Admin.jsx`）联调；`evidence/` 证据整理与复核；报告第一、二、五、九、十节与界面截图、附件清单。

Git 历史自 2026-12-11 起，两人均有提交。常严浩：`ff96fb7` 数据库设计与 Flask 演示应用、`4b315f4` 报告/图表/测试证据与运行脚本、`2dfe2c5` React SPA 前端迁移、`f955f75` Vite 路由修复。龚华：`d43a4cb` 种子与演示数据（`02_seed.sql`、`04_demo.sql`）、`9de2689`/`cd70f55`/`0631f5e` 报告精简、版式与二人分工、`cd07e5b` 功能与实现对照、`8fd23ea`/`e5296f5` 过期截图与锁文件清理。协作方式：需求与业务规则双人评审后定稿，数据库对象由常严浩实现、龚华逐条核对表名列名与连接条件；应用与测试交叉验证，任一方改动 DDL 需另一方重跑 `init_db.sh` 与测试脚本确认。两人均能解释数据模型、关键存储过程（`sp_place_order`、`sp_pay_order`、`sp_ship_order`）、事务边界与全部测试结果。

<!-- pagebreak -->

## 十二、附件清单

- √ 源代码：app/（Flask JSON API `app.py`、React 前端源码 `frontend/` 与构建产物 `static/dist/`、样式 `static/style.css`）
- √ DDL/迁移/回滚脚本：db/01_schema.sql ～ 05_security.sql
- √ 测试数据：db/02_seed.sql、db/04_demo.sql
- √ 测试证据：evidence/sql_tests.txt、http_tests.txt、backup.txt、perf.txt
- √ 执行计划：evidence/perf.txt
- √ 备份恢复证据：evidence/bookstore_backup.sql.gz、.sha256、backup.txt
- √ 运行部署说明：README.md、init_db.sh、run.sh
- √ AI 使用记录：本报告第十节
- √ 其他：docs/img 下 E-R 图、架构图、界面截图；docs/data_dictionary.md 字段级字典
<!-- pagebreak -->

教师评语及成绩：

过程与版本记录：____/20　　设计文档：____/25　　实现与测试：____/35　　报告与答辩：____/20

评语：

<!-- spacer -->
<!-- spacer -->
<!-- spacer -->

教师签名：____________　　　　　　　　日期：____年__月__日
