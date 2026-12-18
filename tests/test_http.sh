#!/usr/bin/env bash
# 端到端 HTTP 流程测试：注册→下单→充值→付款→库存不足发货失败→补货→发货
set -u
BASE="http://127.0.0.1:5000"
ISBN="9990000000003"
LOGIN="http_test_user"
CUST=/tmp/http_cust.txt
ADMIN=/tmp/http_admin.txt
rm -f "$CUST" "$ADMIN"
pass=0; fail=0
ok()   { echo "PASS  $1"; pass=$((pass+1)); }
bad()  { echo "FAIL  $1"; fail=$((fail+1)); }
mydb() { docker exec -e MYSQL_PWD=123456 mysql mysql -uroot -N -B bookstore -e "$1"; }
post() { curl -s -c "$1" -b "$1" -H 'Content-Type: application/json' -X POST -d "$3" "$BASE$2"; }

# 清理旧测试数据
mydb "DELETE FROM orders WHERE customer_id IN (SELECT customer_id FROM customer WHERE login_id='$LOGIN');
      DELETE FROM customer WHERE login_id='$LOGIN';
      DELETE FROM shortage WHERE isbn='$ISBN';
      DELETE FROM book WHERE isbn='$ISBN';" >/dev/null

# 1 错误管理员口令
post "$ADMIN" /api/admin/login '{"username":"admin","password":"wrong"}' \
  | jq -e '.ok==false and (.message|contains("管理员账号或密码错误"))' >/dev/null \
  && ok "错误管理员口令被拒绝" || bad "错误管理员口令被拒绝"

# 2 SQL 注入式登录
post "$CUST" /api/login '{"login_id":"'"'"' OR 1=1 -- ","password":"x"}' \
  | jq -e '.ok==false and (.message|contains("登录ID或密码错误"))' >/dev/null \
  && ok "SQL注入式登录失败（参数化查询）" || bad "SQL注入式登录失败"

# 3 管理员登录
post "$ADMIN" /api/admin/login '{"username":"admin","password":"123456"}' | jq -e '.ok==true' >/dev/null
curl -s -b "$ADMIN" "$BASE/api/admin/dashboard" \
  | jq -e '.ok==true and (.stats|has("books") and has("customers") and has("pending") and has("shortages") and has("lowstock") and has("revenue"))' >/dev/null \
  && ok "管理员登录成功" || bad "管理员登录成功"

# 4 新增测试书目（库存3）
post "$ADMIN" /api/admin/books/add "{\"isbn\":\"$ISBN\",\"title\":\"HTTP流程测试书\",\"publisher_id\":1,\"price\":\"20.00\",\"authors\":\"测试作者\",\"keywords\":\"测试\",\"stock_qty\":3,\"min_qty\":1,\"location\":\"T-01\",\"series_name\":\"\"}" \
  | jq -e '.ok==true' >/dev/null
[ "$(mydb "SELECT qty FROM stock WHERE isbn='$ISBN'")" = "3" ] && ok "新增书目并初始化库存" || bad "新增书目并初始化库存"

# 5 注册并登录客户
post "$CUST" /api/register "{\"login_id\":\"$LOGIN\",\"password\":\"test123\",\"name\":\"HTTP测试客户\",\"phone\":\"13900000099\",\"email\":\"h@example.com\",\"address\":\"测试市测试路9号\"}" \
  | jq -e '.ok==true' >/dev/null
curl -s -b "$CUST" "$BASE/api/orders" | jq -e '.ok==true and (.user.balance != null)' >/dev/null \
  && ok "注册并自动登录" || bad "注册并自动登录"

# 6 加购 5 本（库存 3）并下单
post "$CUST" /api/cart/add "{\"isbn\":\"$ISBN\",\"qty\":5}" | jq -e '.ok==true' >/dev/null
OID=$(post "$CUST" /api/checkout '{"address":"测试市测试路9号"}' | jq -r '.order_id // empty')
[ -n "$OID" ] && ok "下单成功（订单 #$OID）" || bad "下单成功"

# 7 库存不足自动缺书
[ "$(mydb "SELECT qty FROM shortage WHERE isbn='$ISBN' AND status='open'")" = "5" ] \
  && ok "库存不足自动生成缺书登记" || bad "库存不足自动生成缺书登记"

# 8 一级信用余额不足，付款失败
post "$CUST" "/api/orders/$OID/pay" '{}' | jq -e '.ok==false and (.message|contains("余额不足"))' >/dev/null \
  && ok "一级信用余额不足时拒绝付款" || bad "一级信用余额不足时拒绝付款"
[ "$(mydb "SELECT status FROM orders WHERE order_id=$OID")" = "pending" ] \
  && ok "失败付款不改变订单状态" || bad "失败付款不改变订单状态"

# 9 管理员入账后付款成功
CID=$(mydb "SELECT customer_id FROM customer WHERE login_id='$LOGIN'")
post "$ADMIN" "/api/admin/customers/$CID/topup" '{"amount":500}' | jq -e '.ok==true' >/dev/null
post "$CUST" "/api/orders/$OID/pay" '{}' | jq -e '.ok==true and (.message|contains("支付成功"))' >/dev/null \
  && ok "充值后付款成功" || bad "充值后付款成功"

# 10 库存不足时发货被拒绝
post "$ADMIN" "/api/admin/orders/$OID/ship" '{"carrier":"测试快递","tracking_no":"T200"}' \
  | jq -e '.ok==false and (.message|contains("库存不足"))' >/dev/null \
  && ok "库存不足时拒绝发货" || bad "库存不足时拒绝发货"

# 11 补货后发货成功
post "$ADMIN" "/api/admin/books/$ISBN/stock" '{"delta":5,"reason":"manual"}' | jq -e '.ok==true' >/dev/null
post "$ADMIN" "/api/admin/orders/$OID/ship" '{"carrier":"测试快递","tracking_no":"T200"}' \
  | jq -e '.ok==true and (.message|contains("已发货"))' >/dev/null \
  && ok "补货后发货成功" || bad "补货后发货成功"
[ "$(mydb "SELECT status FROM orders WHERE order_id=$OID")" = "shipped" ] \
  && ok "订单状态更新为已发货" || bad "订单状态更新为已发货"
[ "$(mydb "SELECT qty FROM stock WHERE isbn='$ISBN'")" = "3" ] \
  && ok "发货后库存扣减（8-5=3）" || bad "发货后库存扣减"
[ "$(mydb "SELECT COUNT(*) FROM stock_log WHERE isbn='$ISBN' AND reason='sale'")" -ge 1 ] \
  && ok "库存触发器记录销售流水" || bad "库存触发器记录销售流水"

# 清理
mydb "DELETE FROM orders WHERE customer_id=$CID; DELETE FROM customer WHERE customer_id=$CID;
      DELETE FROM shortage WHERE isbn='$ISBN'; DELETE FROM book WHERE isbn='$ISBN';" >/dev/null

echo
echo "结果：$pass 通过，$fail 失败"
[ "$fail" -eq 0 ]
