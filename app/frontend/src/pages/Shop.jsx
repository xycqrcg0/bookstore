import { api } from '../api';
import { Link, useApp, useData, Loading, money, fixed2, pct, Badge, ORDER_STATUS, SHORTAGE_STATUS, TXN_TYPE } from '../ui';

export default function Home({ route }) {
  const { nav, user, tick } = useApp();
  const queryQ = route.query?.q || '';
  const field = route.query?.field || 'all';
  const { data } = useData(`/api/books?q=${encodeURIComponent(queryQ)}&field=${encodeURIComponent(field)}`, tick);
  if (!data) return <Loading />;

  return (
    <>
      <section className="hero">
        <div>
          <p className="eyebrow">ONLINE BOOKSTORE</p>
          <h1>找一本值得慢慢读的书</h1>
          <p className="muted">按书名、作者、出版社、关键字检索书目；登录后可下单、查看订单与缺书登记。</p>
        </div>
        <form
          className="search big"
          onSubmit={(e) => {
            e.preventDefault();
            const fd = new FormData(e.currentTarget);
            const qq = String(fd.get('q') || '').trim();
            const f = String(fd.get('field') || 'all');
            nav(qq ? `/?q=${encodeURIComponent(qq)}&field=${f}` : '/');
          }}
        >
          <select name="field" aria-label="检索字段" defaultValue={field} key={field}>
            <option value="all">全部字段</option>
            <option value="title">书名</option>
            <option value="author">作者</option>
            <option value="publisher">出版社</option>
            <option value="keyword">关键字</option>
            <option value="isbn">书号</option>
          </select>
          <input type="text" name="q" defaultValue={queryQ} key={queryQ} placeholder="例如：数据库、机器学习、9787115428028" />
          <button className="primary">检索</button>
        </form>
      </section>

      {queryQ && (
        <p className="result-line">
          关键字“{queryQ}”共找到 <b>{data.books.length}</b> 种书目。 <Link to="/">查看全部</Link>
        </p>
      )}

      <section className="grid books">
        {data.books.map((b) => (
          <article className="card book-card" key={b.isbn}>
            <Link className="cover" to={`/book/${encodeURIComponent(b.isbn)}`}>
              <span>{b.title.slice(0, 1)}</span>
            </Link>
            <div className="book-body">
              <Link className="title" to={`/book/${encodeURIComponent(b.isbn)}`}>{b.title}</Link>
              <p className="meta">{b.authors || '佚名'}</p>
              <p className="meta">{b.publisher}{b.pub_date ? ` · ${String(b.pub_date).slice(0, 4)}` : ''}</p>
              <div className="price-row">
                <span className="price">{money(b.price)}</span>
                {b.stock_qty === 0 ? (
                  <span className="badge out">缺货可订</span>
                ) : b.stock_qty <= b.min_qty ? (
                  <span className="badge warn">仅剩 {b.stock_qty} 本</span>
                ) : (
                  <span className="badge ok">现货 {b.stock_qty}</span>
                )}
              </div>
              <AddToCart isbn={b.isbn} disabled={b.stock_qty === 0 && !user} />
            </div>
          </article>
        ))}
        {!data.books.length && (
          <p className="empty">没有找到匹配的书目。可以到<Link to="/shortage">缺书登记</Link>告诉我们。</p>
        )}
      </section>
    </>
  );
}

function AddToCart({ isbn, disabled, qtyInput }) {
  const { notify, refresh } = useApp();
  return (
    <form
      className="add-row"
      onSubmit={async (e) => {
        e.preventDefault();
        const fd = new FormData(e.currentTarget);
        const r = await api('/api/cart/add', { isbn, qty: Number(fd.get('qty') || 1) });
        notify(r);
        if (r.ok) await refresh();
      }}
    >
      {qtyInput}
      <button className="primary small" disabled={disabled}>加入购物车</button>
    </form>
  );
}

export function BookDetail({ route }) {
  const { tick } = useApp();
  const { data } = useData(`/api/books/${encodeURIComponent(route.isbn)}`, tick);
  if (!data) return <Loading />;
  if (!data.ok) return <p className="empty">{data.message}</p>;
  const book = data.book;
  return (
    <>
      <div className="detail">
        <div className="cover large"><span>{book.title.slice(0, 1)}</span></div>
        <div>
          <p className="eyebrow">{book.publisher}{book.series_name ? ` · ${book.series_name}` : ''}</p>
          <h1>{book.title}</h1>
          <p className="meta">作者：{book.authors || '佚名'}</p>
          <p className="meta">书号：{book.isbn}　出版日期：{book.pub_date || '未知'}</p>
          <div className="price-row">
            <span className="price big">{money(book.price)}</span>
            {book.stock_qty === 0 ? (
              <span className="badge out">缺货，可先订货</span>
            ) : book.stock_qty <= book.min_qty ? (
              <span className="badge warn">库存紧张，仅剩 {book.stock_qty} 本</span>
            ) : (
              <span className="badge ok">现货 {book.stock_qty} 本</span>
            )}
          </div>
          {book.keywords && (
            <p className="chips">
              {String(book.keywords).split(',').map((k) => <span key={k}>{k}</span>)}
            </p>
          )}
          {book.description && <p className="intro">{book.description}</p>}
          <AddToCart
            isbn={book.isbn}
            qtyInput={
              <label>
                数量 <input type="number" name="qty" defaultValue="1" min="1" max="99" />
              </label>
            }
          />
          <p className="muted small">库存不足时仍可下单，系统会自动生成缺书登记并纳入采购流程。</p>
        </div>
      </div>
      {book.toc && (
        <section className="panel">
          <h2>目录</h2>
          <p className="toc">{book.toc}</p>
        </section>
      )}
    </>
  );
}

export function Cart() {
  const { tick, refresh, user } = useApp();
  const { data } = useData('/api/cart', tick);
  if (!data) return <Loading />;
  return (
    <>
      <h1>购物车</h1>
      {data.items.length ? (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>书目</th><th className="num">单价</th><th className="num">数量</th><th className="num">小计</th><th></th></tr>
              </thead>
              <tbody>
                {data.items.map((i) => (
                  <tr key={i.isbn}>
                    <td>
                      <Link to={`/book/${encodeURIComponent(i.isbn)}`}>{i.title}</Link>
                      {i.stock_qty < i.qty && <span className="badge warn">库存 {i.stock_qty}，需补货</span>}
                    </td>
                    <td className="num">{money(i.unit)}</td>
                    <td className="num">{i.qty}</td>
                    <td className="num">{money(i.subtotal)}</td>
                    <td className="num">
                      <form
                        onSubmit={async (e) => {
                          e.preventDefault();
                          await api('/api/cart/remove', { isbn: i.isbn });
                          await refresh();
                        }}
                      >
                        <button className="ghost small">移除</button>
                      </form>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="checkout-bar">
            <span>
              合计 <b className="price">{money(data.total)}</b>
              {user && <span className="muted">（已按{user.level_name}折扣 {pct(user.discount)}% 计价）</span>}
            </span>
            {user ? (
              <Link className="button primary" to="/checkout">去结算</Link>
            ) : (
              <Link className="button primary" to="/login?next=/checkout">登录后结算</Link>
            )}
          </div>
        </>
      ) : (
        <p className="empty">购物车还是空的。<Link to="/">去挑书</Link></p>
      )}
    </>
  );
}

export function Checkout() {
  const { nav, notify, tick, refresh } = useApp();
  const { data } = useData('/api/checkout', tick);
  if (!data) return <Loading />;
  if (!data.ok) return <p className="empty">{data.message}</p>;
  const user = data.user;
  return (
    <>
      <h1>确认订单</h1>
      <div className="two-col">
        <div className="panel">
          <h2>订单明细</h2>
          <div className="table-wrap">
            <table>
              <thead><tr><th>书目</th><th className="num">单价</th><th className="num">数量</th><th className="num">小计</th></tr></thead>
              <tbody>
                {data.items.map((i) => (
                  <tr key={i.isbn}>
                    <td>{i.title}</td><td className="num">{money(i.unit)}</td>
                    <td className="num">{i.qty}</td><td className="num">{money(i.subtotal)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="total-line">应付：<b className="price">{money(data.total)}</b></p>
          <p className="muted small">
            余额 {money(user.balance)}，{user.level_name}信用
            {user.allow_defer
              ? user.credit_limit == null ? '可无限透支' : `可透支至 -${money(user.credit_limit)}`
              : '不可透支'}
          </p>
        </div>
        <form
          className="panel stack"
          onSubmit={async (e) => {
            e.preventDefault();
            const address = String(new FormData(e.currentTarget).get('address') || '');
            const r = await api('/api/checkout', { address });
            notify(r);
            if (r.ok) {
              await refresh();
              nav(`/orders/${r.order_id}`);
            }
          }}
        >
          <h2>收货信息</h2>
          <label>收货地址<textarea name="address" rows="3" required defaultValue={data.address} key={data.address} /></label>
          <p className="muted small">提交订单后可在“我的订单”中付款；库存不足的书目会自动登记缺书。</p>
          <button className="primary">提交订单</button>
        </form>
      </div>
    </>
  );
}

export function Login({ route }) {
  const { nav, notify, refresh } = useApp();
  const next = route.query?.next || '';
  return (
    <div className="auth">
      <h1>客户登录</h1>
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const fd = new FormData(e.currentTarget);
          const r = await api('/api/login', {
            login_id: fd.get('login_id'), password: fd.get('password'), next,
          });
          notify(r);
          if (r.ok) {
            await refresh();
            nav(r.next || '/');
          }
        }}
      >
        <label>登录ID <input name="login_id" required autoFocus /></label>
        <label>密码 <input type="password" name="password" required /></label>
        <button className="primary">登录</button>
      </form>
      <p className="muted">还没有账号？<Link to="/register">立即注册</Link></p>
      <div className="demo-box">
        <b>演示账号</b>（密码均为 123456）
        <div>zhangsan：三级信用，余额 200 元</div>
        <div>wangwu：五级信用，可透支，有历史订单</div>
      </div>
    </div>
  );
}

export function Register() {
  const { nav, notify, refresh } = useApp();
  return (
    <div className="auth wide">
      <h1>注册客户</h1>
      <p className="muted">新客户默认一级信用：9折、不可透支；累计购书与余额达标后由书店调整信用等级。</p>
      <form
        className="grid-form"
        onSubmit={async (e) => {
          e.preventDefault();
          const fd = new FormData(e.currentTarget);
          const r = await api('/api/register', Object.fromEntries(fd.entries()));
          notify(r);
          if (r.ok) {
            await refresh();
            nav('/');
          }
        }}
      >
        <label>登录ID <input name="login_id" pattern="[A-Za-z0-9_]{3,30}" required /></label>
        <label>密码 <input type="password" name="password" minLength={6} required /></label>
        <label>姓名 <input name="name" required /></label>
        <label>电话 <input name="phone" /></label>
        <label>邮箱 <input type="email" name="email" /></label>
        <label className="span2">收货地址 <input name="address" /></label>
        <button className="primary span2">注册并登录</button>
      </form>
    </div>
  );
}

export function Orders() {
  const { tick, notify, refresh } = useApp();
  const { data } = useData('/api/orders', tick);
  if (!data) return <Loading />;
  if (!data.ok) return <p className="empty">{data.message}</p>;
  const { user, orders, txns } = data;
  return (
    <>
      <h1>我的订单</h1>
      <div className="account-bar">
        <div>账户余额 <b className="price">{money(user.balance)}</b></div>
        <div>
          {user.level_name}信用 · 折扣 {pct(user.discount)}%
          {user.allow_defer
            ? user.credit_limit == null ? ' · 可无限透支' : ` · 可透支 ${money(user.credit_limit)}`
            : ' · 不可透支'}
        </div>
        <form
          className="inline"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = e.currentTarget;
            const amount = String(new FormData(f).get('amount') || '');
            const r = await api('/api/topup', { amount });
            notify(r);
            if (r.ok) {
              f.reset();
              await refresh();
            }
          }}
        >
          <input type="number" name="amount" min="1" step="0.01" placeholder="充值金额" className="mini" />
          <button className="ghost small">充值</button>
        </form>
      </div>

      {orders.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>订单号</th><th>日期</th><th>书目</th><th className="num">数量</th><th className="num">金额</th><th>状态</th><th>发货</th></tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.order_id}>
                  <td><Link to={`/orders/${o.order_id}`}>#{o.order_id}</Link></td>
                  <td>{o.order_date}</td>
                  <td>{o.item_kinds} 种</td>
                  <td className="num">{o.total_qty}</td>
                  <td className="num">{money(o.total_amount)}</td>
                  <td><Badge map={ORDER_STATUS} status={o.status} /></td>
                  <td>{o.carrier || '—'}{o.tracking_no && <><br /><span className="muted small">{o.tracking_no}</span></>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="empty">还没有订单。<Link to="/">去选书</Link></p>
      )}

      <section className="panel">
        <h2>最近账户流水</h2>
        {txns.length ? (
          <div className="table-wrap">
            <table>
              <thead><tr><th>时间</th><th>类型</th><th className="num">金额</th><th className="num">余额</th><th>备注</th></tr></thead>
              <tbody>
                {txns.map((t) => (
                  <tr key={t.txn_id}>
                    <td>{t.txn_time}</td>
                    <td>{TXN_TYPE[t.txn_type] || t.txn_type}</td>
                    <td className={`num ${Number(t.amount) < 0 ? 'neg' : ''}`}>{fixed2(t.amount)}</td>
                    <td className="num">{fixed2(t.balance_after)}</td>
                    <td>{t.note || ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="muted">暂无流水。</p>
        )}
      </section>
    </>
  );
}

export function OrderDetail({ route }) {
  const { tick, notify, refresh } = useApp();
  const { data } = useData(`/api/orders/${route.id}`, tick);
  if (!data) return <Loading />;
  if (!data.ok) return <p className="empty">{data.message}</p>;
  const { order, items } = data;
  const act = async (action, okType) => {
    const r = await api(`/api/orders/${order.order_id}/${action}`, {});
    notify(r, okType);
    await refresh();
  };
  return (
    <>
      <p><Link to="/orders">← 返回我的订单</Link></p>
      <h1>订单 #{order.order_id}</h1>
      <div className="order-head">
        <Badge map={ORDER_STATUS} status={order.status} />
        <span className="muted">下单时间 {order.order_date}</span>
      </div>
      <div className="table-wrap">
        <table>
          <thead><tr><th>书目</th><th className="num">定价</th><th className="num">折扣</th><th className="num">数量</th><th className="num">小计</th></tr></thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.isbn}>
                <td>{i.title}<br /><span className="muted small">{i.isbn}</span></td>
                <td className="num">{money(i.unit_price)}</td>
                <td className="num">{pct(i.discount)}%</td>
                <td className="num">{i.qty}</td>
                <td className="num">{money(i.subtotal)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="two-col">
        <div className="panel">
          <h2>收货与发货</h2>
          <p>收货地址：{order.ship_address}</p>
          {order.carrier ? (
            <>
              <p>承运商：{order.carrier}　运单号：{order.tracking_no}</p>
              <p>发货日期：{order.ship_date}</p>
            </>
          ) : (
            <p className="muted">尚未发货。</p>
          )}
        </div>
        <div className="panel">
          <p className="total-line">订单金额：<b className="price">{money(order.total_amount)}</b></p>
          {order.status === 'pending' ? (
            <>
              <div className="actions">
                <button className="primary" onClick={() => act('pay')}>立即付款</button>
                <button className="ghost" onClick={() => act('cancel', 'info')}>取消订单</button>
              </div>
              <p className="muted small">付款时按信用等级校验余额与透支额度；付款成功后书店安排发货。</p>
            </>
          ) : order.paid_at ? (
            <p className="muted">付款时间：{order.paid_at}</p>
          ) : null}
        </div>
      </div>
    </>
  );
}

export function Shortage() {
  const { tick, notify, refresh, user } = useApp();
  const { data } = useData('/api/shortage', tick);
  if (!data) return <Loading />;
  return (
    <>
      <h1>缺书登记</h1>
      <div className="two-col">
        <form
          className="panel stack"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = e.currentTarget;
            const fd = new FormData(f);
            const r = await api('/api/shortage', {
              isbn: fd.get('isbn'), title: fd.get('title'),
              publisher: fd.get('publisher'), qty: fd.get('qty'),
            });
            notify(r);
            if (r.ok) {
              f.reset();
              await refresh();
            }
          }}
        >
          <p className="muted">书号可空；填写书号且该书已在书目中时，系统自动补全书名与出版社。</p>
          <label>书号 <input name="isbn" maxLength={13} placeholder="13位书号，可空" /></label>
          <label>书名 <input name="title" placeholder="必填，若书号已知可自动带出" /></label>
          <label>出版社 <input name="publisher" /></label>
          <label>需求数量 <input type="number" name="qty" defaultValue="1" min="1" /></label>
          <button className="primary">提交登记</button>
        </form>
        <div className="panel">
          <h2>处理流程</h2>
          <ol className="steps">
            <li>缺书登记进入待采购队列，同一书号只保留一条未完成记录。</li>
            <li>管理员按供应商汇总生成采购单。</li>
            <li>采购到货入库后，缺书记录自动关闭、库存增加。</li>
          </ol>
        </div>
      </div>
      {user && data.mine.length > 0 && (
        <section className="panel">
          <h2>我的缺书登记</h2>
          <div className="table-wrap">
            <table>
              <thead><tr><th>书号</th><th>书名</th><th className="num">数量</th><th>登记日期</th><th>状态</th></tr></thead>
              <tbody>
                {data.mine.map((s) => (
                  <tr key={s.shortage_id}>
                    <td>{s.isbn || '—'}</td><td>{s.title}</td><td className="num">{s.qty}</td>
                    <td>{s.reg_date}</td><td><Badge map={SHORTAGE_STATUS} status={s.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}
