-- =============================================================
-- 网上书店管理系统  05 安全：最小权限应用账户
-- 应用默认使用 bookstore_app，仅能对 bookstore 库做 DML + 调用存储过程
-- 演示口令仅用于本地课程环境
-- =============================================================
CREATE USER IF NOT EXISTS 'bookstore_app'@'%' IDENTIFIED BY 'App@123456';
ALTER USER 'bookstore_app'@'%' IDENTIFIED BY 'App@123456';
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON bookstore.* TO 'bookstore_app'@'%';
FLUSH PRIVILEGES;