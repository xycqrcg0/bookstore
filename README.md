# 网上书店管理系统

数据库系统原理课程设计（任务 15–17）。MySQL 8 负责数据与业务规则，Flask JSON API + React 单页应用提供顾客端与书店管理端，可完整演示“书目检索 → 加购下单 → 付款 → 发货 → 缺书采购入库”的闭环。

## 目录

```
bookstore/
├── db/                      # 01 建库建表、02 种子、03 视图/触发器/过程、04 演示数据、05 应用账户
├── app/                     # Flask JSON API（app.py）、React 前端源码（frontend/）、构建产物（static/dist/）与样式
├── tests/                   # 数据库约束测试、HTTP 端到端测试、性能测试、备份恢复测试
├── docs/                    # 报告（md/docx/pdf）、数据字典、E-R 与架构图、界面截图
├── evidence/                # 测试输出、备份文件与校验和
├── init_db.sh               # 重置数据库到演示状态
├── run.sh                   # 启动应用
└── requirements.txt
```

## 环境

- Docker 容器 `mysql`，root 口令 `123456`，宿主端口 `10006`。
- Python 3.12 虚拟环境 `.venv`（依赖见 requirements.txt）。
- Node.js / npm（前端构建，本机验证版本 node 26.15.0、npm 12.2.3）。
- 数据库 `bookstore`，字符集 `utf8mb4`。

如果容器尚未运行：

```bash
docker start mysql
```

## 初始化数据库

```bash
./init_db.sh
```

脚本按顺序执行 `db/01_schema.sql` 到 `db/05_security.sql`，会**删除并重建** bookstore 库，恢复到固定演示数据（2 个订单、2 条缺书登记）。

## 构建前端

```bash
cd app/frontend
npm install
npm run build
```

产物输出到 `app/static/dist/`（已随仓库提交，可直接运行）。修改 `app/frontend/src/` 后须重新构建；未构建时访问 `/` 返回 503 与提示文本 `前端未构建：请先 cd app/frontend && npm install && npm run build`。

前端开发可在构建步骤后另开终端运行 `npm run dev`，Vite 在 5173 端口提供热更新并把 `/api` 与 `/static/style.css` 代理到 5000 端口（需先启动 Flask）。

## 启动

```bash
./run.sh
# 或
.venv/bin/python app/app.py
```

访问 <http://127.0.0.1:5000/>。Flask 提供 `/api/*` JSON 接口与 SPA 入口（其余路径返回 `app/static/dist/index.html`，由前端路由接管）。

## 演示账号

| 角色 | 入口 | 账号/口令 | 说明 |
|---|---|---|---|
| 顾客 | /login | zhangsan / 123456 | 三级信用，余额 200，有一笔待付款订单 |
| 顾客 | /login | wangwu / 123456 | 五级信用，可无限透支，有历史已发货订单 |
| 顾客 | /login | lisi / 123456 | 一级信用，不可透支 |
| 管理员 | /admin/login | admin / 123456 | 书目、采购、发货、客户信用 |

管理员账号不存数据库，可用 `ADMIN_USER`、`ADMIN_PASSWORD` 环境变量覆盖；应用使用 `bookstore_app` 最小权限账户连接，root 只用于迁移。

## 演示流程

1. 顾客 `zhangsan` 登录，搜索“机器学习”，加入购物车 3 本并结算 → 订单待付款，库存不足自动生成缺书登记。
2. 在“我的订单”充值 200 元后付款 → 余额扣减、写账户流水、订单变为已付款。
3. 管理员登录 → “订单发货”对已付款订单发货 → 库存扣减、写库存流水、生成发货记录。
4. 管理员“缺书采购”选择供应商生成采购单 → “确认到货入库” → 库存增加、缺书关闭。
5. 管理员“客户信用”可入账、调整信用等级；“书目库存”可新增书目、盘点调库存。

> 演示中的充值/付款为模拟流程，未接入真实支付网关。

## 测试

```bash
# 1) 数据库约束、触发器、存储过程、事务（独立测试数据，自动清理）
.venv/bin/python tests/test_db.py

# 2) HTTP 端到端（需先启动应用；JSON 断言，自动清理测试数据）
./tests/test_http.sh

# 3) 索引性能对比（创建 bookstore_perf 库，10 万订单）
.venv/bin/python tests/perf_test.py

# 4) 备份、异库恢复与一致性校验
./tests/backup_test.sh
```

测试输出已保存在 `evidence/`。数据库测试会临时写入测试书目/客户，结束后删除；HTTP 测试同样清理。若中断，可执行 `./init_db.sh` 重置。

## 数据库对象

- 20 张表：书目/作者/关键字/丛书/库存、供应商/供货、缺书/采购、客户/信用、订单/明细/发货/账户流水。
- 7 个视图：`v_book_catalog`、`v_customer_account`、`v_order_summary`、`v_open_shortage`、`v_stock_alert`、`v_sales_by_book`、`v_supplier_supply`。
- 10 个存储过程：注册、充值、下单、付款、发货、取消、生成采购、到货入库、库存调整、信用调整。
- 4 个触发器：新书建库存、作者上限、关键字上限、库存流水。

核心规则均落在数据库：订单折扣按信用等级计算、库存不足自动缺书、缺书同书号唯一、付款后才能发货、库存非负、重复付款/发货拒绝。

## 报告

- `docs/网上书店管理系统-课程设计报告.docx` / `.pdf`：24 页，严格按指导书末尾综合实验报告模板的 12 节，末尾附教师评语页。
- 字段级数据字典为附件 `docs/data_dictionary.md`，报告正文只保留表级概述表。
- 重新生成：`.venv/bin/python docs/build_report.py`（需要 python-docx，见 requirements-docs.txt），再 `cd docs && soffice --headless --convert-to pdf --outdir . "网上书店管理系统-课程设计报告.docx"`。字典改动后先跑 `gen_dictionary.py`。

## 已知边界

- 一个订单只发一次货（分次发货为可选项，未实现）。
- 未实现真实支付、邮件通知、按月自动信用调整、缺书询价。
- 演示应用未加 CSRF token 与登录限流，使用 Flask 开发服务器；生产部署需补充。
- 手工登记未入库书号可进入缺书队列；生成采购单要求该书写入 `supplier_book` 供货关系（新书先建档再采购）。