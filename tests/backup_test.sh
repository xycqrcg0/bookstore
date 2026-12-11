#!/usr/bin/env bash
# 逻辑备份、异库恢复与一致性校验
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=evidence/bookstore_backup.sql.gz
RESTORE=bookstore_restore
mydb() { docker exec -e MYSQL_PWD=123456 mysql mysql -uroot -N -B "$@"; }

echo "== 备份 =="
T0=$(date +%s%N)
docker exec -e MYSQL_PWD=123456 mysql mysqldump -uroot \
  --single-transaction --routines --triggers --events --no-tablespaces \
  --set-gtid-purged=OFF bookstore | gzip -9 > "$OUT"
T1=$(date +%s%N)
BACKUP_MS=$(( (T1 - T0) / 1000000 ))
ls -lh "$OUT"
sha256sum "$OUT" | tee evidence/bookstore_backup.sha256
echo "备份耗时：${BACKUP_MS} ms"

echo
echo "== 异库恢复 =="
mydb -e "DROP DATABASE IF EXISTS $RESTORE; CREATE DATABASE $RESTORE CHARACTER SET utf8mb4;"
T2=$(date +%s%N)
gunzip -c "$OUT" | docker exec -i -e MYSQL_PWD=123456 mysql mysql -uroot --default-character-set=utf8mb4 "$RESTORE"
T3=$(date +%s%N)
RESTORE_MS=$(( (T3 - T2) / 1000000 ))
echo "恢复耗时：${RESTORE_MS} ms"

echo
echo "== 对象与数据核验 =="
TABLES="credit_level customer publisher author book_series book book_author keyword book_keyword stock stock_log supplier supplier_book shortage purchase_order purchase_item orders order_item shipment account_txn"
fail=0
for t in $TABLES; do
  a=$(mydb bookstore -e "SELECT COUNT(*) FROM $t")
  b=$(mydb "$RESTORE" -e "SELECT COUNT(*) FROM $t")
  if [ "$a" = "$b" ]; then printf 'PASS  %-16s %s 行\n' "$t" "$a"; else printf 'FAIL  %-16s 原库=%s 恢复库=%s\n' "$t" "$a" "$b"; fail=1; fi
done
v1=$(mydb bookstore -e "SELECT COUNT(*) FROM information_schema.views WHERE table_schema='bookstore'")
v2=$(mydb "$RESTORE" -e "SELECT COUNT(*) FROM information_schema.views WHERE table_schema='$RESTORE'")
p1=$(mydb bookstore -e "SELECT COUNT(*) FROM information_schema.routines WHERE routine_schema='bookstore' AND routine_type='PROCEDURE'")
p2=$(mydb "$RESTORE" -e "SELECT COUNT(*) FROM information_schema.routines WHERE routine_schema='$RESTORE' AND routine_type='PROCEDURE'")
t1=$(mydb bookstore -e "SELECT COUNT(*) FROM information_schema.triggers WHERE trigger_schema='bookstore'")
t2=$(mydb "$RESTORE" -e "SELECT COUNT(*) FROM information_schema.triggers WHERE trigger_schema='$RESTORE'")
printf '视图：原库 %s / 恢复库 %s\n存储过程：原库 %s / 恢复库 %s\n触发器：原库 %s / 恢复库 %s\n' "$v1" "$v2" "$p1" "$p2" "$t1" "$t2"
[ "$v1" = "$v2" ] && [ "$p1" = "$p2" ] && [ "$t1" = "$t2" ] || fail=1

echo
echo "== 关键业务数据校验 =="
mydb bookstore -e "SELECT order_id,status,total_amount FROM orders ORDER BY order_id" > /tmp/src_orders.tsv
mydb "$RESTORE" -e "SELECT order_id,status,total_amount FROM orders ORDER BY order_id" > /tmp/dst_orders.tsv
diff -q /tmp/src_orders.tsv /tmp/dst_orders.tsv && echo "PASS  订单数据逐行一致" || { echo "FAIL  订单数据不一致"; fail=1; }
mydb bookstore -e "CHECKSUM TABLE book, orders" | sed 's/bookstore/DB/' > /tmp/src_sum.tsv
mydb "$RESTORE" -e "CHECKSUM TABLE book, orders" | sed "s/$RESTORE/DB/" > /tmp/dst_sum.tsv
diff -q /tmp/src_sum.tsv /tmp/dst_sum.tsv && echo "PASS  表校验和一致" || { echo "FAIL  表校验和不一致"; fail=1; }

echo
echo "RPO（本次备份时点）：备份完成于 $(date '+%F %T')；RTO（异库恢复）：${RESTORE_MS} ms"
mydb -e "DROP DATABASE $RESTORE;"
echo "恢复库 $RESTORE 已清理，备份文件保留：$OUT"
exit $fail