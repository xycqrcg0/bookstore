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

# 清理旧测试数据
mydb "DELETE FROM orders WHERE customer_id IN (SELECT customer_id FROM customer WHERE login_id='$LOGIN');
      DELETE FROM customer WHERE login_id='$LOGIN';
      DELETE FROM shortage WHERE isbn='$ISBN';
      DELETE FROM book WHERE isbn='$ISBN';" >/dev/null

# 1 错误管理员口令
curl -s -c "$ADMIN" -b "$ADMIN" -L -d 'username=admin&password=wrong' "$BASE/admin/login" | grep -q '管理员账号或密码错误' \
  && ok "错误管理员口令被拒绝" || bad "错误管理员口令被拒绝"

# 2 SQL 注入式登录
curl -s -c "$CUST" -b "$CUST" -L --data-urlencode "login_id=' OR 1=1 -- " --data-urlencode 'password=x' \
  "$BASE/login" | grep -q '登录ID或密码错误' && ok "SQL注入式登录失败（参数化查询）" || bad "SQL注入式登录失败"

# 3 管理员登录
curl -s -c "$ADMIN" -b "$ADMIN" -o /dev/null -d 'username=admin&password=123456' "$BASE/admin/login"
curl -s -b "$ADMIN" "$BASE/admin" | grep -q '管理控制台' && ok "管理员登录成功" || bad "管理员登录成功"

# 4 新增测试书目（库存3）
curl -s -b "$ADMIN" -o /dev/null --data-urlencode "isbn=$ISBN" --data-urlencode 'title=HTTP流程测试书' \
  --data-urlencode 'publisher_id=1' --data-urlencode 'price=20.00' --data-urlencode 'authors=测试作者' \
  --data-urlencode 'keywords=测试' --data-urlencode 'stock_qty=3' --data-urlencode 'min_qty=1' \
  --data-urlencode 'location=T-01' "$BASE/admin/books/add"
[ "$(mydb "SELECT qty FROM stock WHERE isbn='$ISBN'")" = "3" ] && ok "新增书目并初始化库存" || bad "新增书目并初始化库存"

# 5 注册并登录客户
curl -s -c "$CUST" -b "$CUST" -o /dev/null --data-urlencode "login_id=$LOGIN" --data-urlencode 'password=test123' \
  --data-urlencode 'name=HTTP测试客户' --data-urlencode 'phone=13900000099' --data-urlencode 'email=h@example.com' \
  --data-urlencode 'address=测试市测试路9号' "$BASE/register"
curl -s -b "$CUST" "$BASE/orders" | grep -q '账户余额' && ok "注册并自动登录" || bad "注册并自动登录"

# 6 加购 5 本（库存 3）并下单
curl -s -b "$CUST" -c "$CUST" -o /dev/null -d "isbn=$ISBN&qty=5" "$BASE/cart/add"
LOC=$(curl -s -b "$CUST" -o /dev/null -w '%{redirect_url}' --data-urlencode 'address=测试市测试路9号' "$BASE/checkout")
OID=$(echo "$LOC" | sed -E 's#.*/orders/([0-9]+)#\1#')
[ -n "$OID" ] && ok "下单成功（订单 #$OID）" || bad "下单成功"

# 7 库存不足自动缺书
[ "$(mydb "SELECT qty FROM shortage WHERE isbn='$ISBN' AND status='open'")" = "5" ] \
  && ok "库存不足自动生成缺书登记" || bad "库存不足自动生成缺书登记"

# 8 一级信用余额不足，付款失败
curl -s -b "$CUST" -L -d "" "$BASE/orders/$OID/pay" | grep -q '余额不足' \
  && ok "一级信用余额不足时拒绝付款" || bad "一级信用余额不足时拒绝付款"
[ "$(mydb "SELECT status FROM orders WHERE order_id=$OID")" = "pending" ] \
  && ok "失败付款不改变订单状态" || bad "失败付款不改变订单状态"

# 9 管理员入账后付款成功
CID=$(mydb "SELECT customer_id FROM customer WHERE login_id='$LOGIN'")
curl -s -b "$ADMIN" -o /dev/null -d 'amount=500' "$BASE/admin/customers/$CID/topup"
curl -s -b "$CUST" -L -d "" "$BASE/orders/$OID/pay" | grep -q '支付成功' \
  && ok "充值后付款成功" || bad "充值后付款成功"

# 10 库存不足时发货被拒绝
curl -s -b "$ADMIN" -L -d 'carrier=测试快递&tracking_no=T200' "$BASE/admin/orders/$OID/ship" | grep -q '库存不足' \
  && ok "库存不足时拒绝发货" || bad "库存不足时拒绝发货"

# 11 补货后发货成功
curl -s -b "$ADMIN" -o /dev/null -d 'delta=5&reason=manual' "$BASE/admin/books/$ISBN/stock"
curl -s -b "$ADMIN" -L -d 'carrier=测试快递&tracking_no=T200' "$BASE/admin/orders/$OID/ship" | grep -q '已发货' \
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