-- =============================================================
-- 网上书店管理系统  04 演示数据
-- 依赖 03_programmability.sql；使用存储过程走完整流程
-- =============================================================
USE bookstore;

-- 王五（五级信用）：购买《算法导论》《代码整洁之道》，付款并发货
SET @items = JSON_ARRAY(
  JSON_OBJECT('isbn', '9787115428028', 'qty', 1),
  JSON_OBJECT('isbn', '9787115488169', 'qty', 1));
CALL sp_place_order(3, '湖北省武汉市江汉区解放大道100号', @items, @o1);
CALL sp_pay_order(@o1);
CALL sp_ship_order(@o1, '顺丰速运', 'SF202612100001');

-- 张三（三级信用）：购买《机器学习》3本（库存2本），生成待付款订单和缺书登记
SET @items2 = JSON_ARRAY(JSON_OBJECT('isbn', '9787302423287', 'qty', 3));
CALL sp_place_order(1, '湖北省武汉市洪山区珞喻路1037号', @items2, @o2);

-- 手工缺书登记（未入库书目），由李四登记
INSERT INTO shortage(isbn, title, publisher, supplier_id, qty, status, customer_id)
VALUES ('9787111111111', '数据库系统概念（第7版）', '机械工业出版社', 1, 5, 'open', 2);