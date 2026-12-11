#!/usr/bin/env bash
# 重置 bookstore 数据库到演示状态（会删除现有数据）
set -euo pipefail
cd "$(dirname "$0")"
docker start mysql >/dev/null 2>&1 || true
for f in db/01_schema.sql db/02_seed.sql db/03_programmability.sql \
         db/04_demo.sql db/05_security.sql; do
  echo ">> $f"
  docker exec -i -e MYSQL_PWD=123456 mysql \
    mysql -uroot --default-character-set=utf8mb4 < "$f"
done
echo "bookstore 已重置：http://127.0.0.1:5000/"