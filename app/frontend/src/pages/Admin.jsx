import { Fragment } from 'react';
import { api } from '../api';
import { Link, useApp, useData, Loading, money, pct, Badge, ORDER_STATUS, SHORTAGE_STATUS, PO_STATUS } from '../ui';

export function AdminLogin({ route }) {
  const { nav, notify, refresh } = useApp();
  const next = route.query?.next || '';
  return (
    <div className="auth">
      <h1>书店管理登录</h1>
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const fd = new FormData(e.currentTarget);
          const r = await api('/api/admin/login', {
            username: fd.get('username'), password: fd.get('password'), next,
          });
          notify(r);
          if (r.ok) {
            await refresh();
            nav(r.next || '/admin');
          }
        }}
      >
        <label>管理员账号 <input name="username" required autoFocus /></label>
        <label>密码 <input type="password" name="password" required /></label>
        <button className="primary">进入管理端</button>
      </form>
      <p className="muted small">演示账号 admin / 123456（可通过环境变量覆盖）。</p>
    </div>
  );
}

function NeedAdmin({ message }) {
  return (
    <div className="auth">
      <h1>需要管理员登录</h1>
      <p className="muted">{message || '请先管理员登录'}</p>
      <p><Link className="button primary" to="/admin/login">去登录</Link></p>
    </div>
  );
}

export function AdminDashboard() {
  const { tick } = useApp();
  const { data } = useData('/api/admin/dashboard', tick);
  if (!data) return <Loading />;
  if (!data.ok) return <NeedAdmin message={data.message} />;
  const { stats, recent, sales, alerts } = data;
  return (
    <>
      <h1>管理控制台</h1>
      <section className="stats">
        <div className="stat"><span>书目总数</span><b>{stats.books}</b></div>
        <div className="stat"><span>客户数</span><b>{stats.customers}</b></div>
        <div className="stat"><span>待付款订单</span><b>{stats.pending}</b></div>
        <div className="stat"><span>未完成缺书</span><b>{stats.shortages}</b></div>
        <div className="stat"><span>低库存书目</span><b>{stats.lowstock}</b></div>
        <div className="stat"><span>累计销售额</span><b>{money(stats.revenue)}</b></div>
      </section>
      <div className="two-col">
        <section className="panel">
          <h2>最近订单</h2>
          <div className="table-wrap">
            <table>
              <thead><tr><th>订单</th><th>客户</th><th className="num">金额</th><th>状态</th></tr></thead>
              <tbody>
                {recent.map((o) => (
                  <tr key={o.order_id}>
                    <td><Link to="/admin/orders">#{o.order_id}</Link></td>
                    <td>{o.customer_name}</td>
                    <td className="num">{money(o.total_amount)}</td>
                    <td><Badge map={ORDER_STATUS} status={o.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section className="panel">
          <h2>低库存预警</h2>
          {alerts.length ? (
            <div className="table-wrap">
              <table>
                <thead><tr><th>书目</th><th className="num">库存</th><th className="num">下限</th></tr></thead>
                <tbody>
                  {alerts.map((a) => (
                    <tr key={a.isbn}>
                      <td><Link to={`/admin/books/${encodeURIComponent(a.isbn)}`}>{a.title}</Link></td>
                      <td className="num">{a.qty}</td><td className="num">{a.min_qty}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted">库存均高于下限。</p>
          )}
        </section>
      </div>
      <section className="panel">
        <h2>畅销榜</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>书目</th><th className="num">销量</th><th className="num">销售额</th></tr></thead>
            <tbody>
              {sales.length ? sales.map((s) => (
                <tr key={s.isbn}>
                  <td>{s.title}</td><td className="num">{s.sold_qty}</td><td className="num">{money(s.revenue)}</td>
                </tr>
              )) : (
                <tr><td colSpan="3" className="muted">暂无已付款订单。</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

export function AdminBooks({ route }) {
  const { nav, tick, notify, refresh } = useApp();
  const q = route.query?.q || '';
  const { data } = useData(`/api/admin/books?q=${encodeURIComponent(q)}`, tick);
  if (!data) return <Loading />;
  if (!data.ok) return <NeedAdmin message={data.message} />;
  return (
    <>
      <h1>书目与库存</h1>
      <form
        className="search"
        onSubmit={(e) => {
          e.preventDefault();
          const qq = String(new FormData(e.currentTarget).get('q') || '').trim();
          nav(qq ? `/admin/books?q=${encodeURIComponent(qq)}` : '/admin/books');
        }}
      >
        <input name="q" defaultValue={q} key={q} placeholder="书名或书号" />
        <button className="primary small">查找</button>
      </form>

      <details className="panel">
        <summary><b>新增书目</b>（保存后自动建立库存记录）</summary>
        <form
          className="grid-form"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = e.currentTarget;
            const fd = new FormData(f);
            const body = Object.fromEntries(fd.entries());
            const r = await api('/api/admin/books/add', body);
            notify(r);
            if (r.ok) {
              f.reset();
              await refresh();
            }
          }}
        >
          <label>书号（13位） <input name="isbn" pattern="\d{13}" required /></label>
          <label>书名 <input name="title" required /></label>
          <label>出版社
            <select name="publisher_id" required>
              {data.publishers.map((p) => <option key={p.publisher_id} value={p.publisher_id}>{p.name}</option>)}
            </select>
          </label>
          <label>出版日期 <input type="date" name="pub_date" /></label>
          <label>定价 <input type="number" name="price" step="0.01" min="0.01" required /></label>
          <label>丛书（可空） <input name="series_name" list="series-list" placeholder="如：计算机科学丛书" />
            <datalist id="series-list">
              {data.series.map((s) => <option key={s.series_id} value={s.series_name} />)}
            </datalist>
          </label>
          <label className="span2">作者（最多4位，逗号分隔） <input name="authors" placeholder="王珊, 萨师煊" /></label>
          <label className="span2">关键字（最多10个，逗号分隔） <input name="keywords" placeholder="数据库, 计算机" /></label>
          <label>初始库存 <input type="number" name="stock_qty" defaultValue="0" min="0" /></label>
          <label>最低库存 <input type="number" name="min_qty" defaultValue="5" min="0" /></label>
          <label>存放位置 <input name="location" placeholder="A-01-01" /></label>
          <label className="span2">简介 <textarea name="description" rows="2" /></label>
          <button className="primary span2">保存书目</button>
        </form>
      </details>

      <div className="table-wrap">
        <table>
          <thead><tr><th>书号</th><th>书名</th><th>作者</th><th>出版社</th><th className="num">定价</th><th className="num">库存</th><th>位置</th><th></th></tr></thead>
          <tbody>
            {data.books.map((b) => (
              <tr key={b.isbn}>
                <td>{b.isbn}</td>
                <td>{b.title}{b.series_name && <><br /><span className="muted small">{b.series_name}</span></>}</td>
                <td>{b.authors}</td>
                <td>{b.publisher}</td>
                <td className="num">{money(b.price)}</td>
                <td className={`num ${b.stock_qty < b.min_qty ? 'neg' : ''}`}>{b.stock_qty}</td>
                <td>{b.location || '—'}</td>
                <td><Link className="button small" to={`/admin/books/${encodeURIComponent(b.isbn)}`}>编辑</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function AdminBookEdit({ route }) {
  const { tick, notify, refresh } = useApp();
  const { data } = useData(`/api/admin/books/${encodeURIComponent(route.isbn)}`, tick);
  if (!data) return <Loading />;
  if (!data.ok) return <NeedAdmin message={data.message} />;
  const { book, publishers, logs } = data;
  return (
    <>
      <p><Link to="/admin/books">← 返回书目列表</Link></p>
      <h1>{book.title}</h1>
      <p className="muted">书号 {book.isbn} · 作者 {book.authors} · 关键字 {book.keywords || '—'}</p>
      <div className="two-col">
        <form
          className="panel stack"
          key={book.isbn}
          onSubmit={async (e) => {
            e.preventDefault();
            const fd = new FormData(e.currentTarget);
            const r = await api(`/api/admin/books/${encodeURIComponent(book.isbn)}`, Object.fromEntries(fd.entries()));
            notify(r);
            if (r.ok) await refresh();
          }}
        >
          <h2>书目信息</h2>
          <label>书名 <input name="title" defaultValue={book.title} required /></label>
          <label>出版社
            <select name="publisher_id" defaultValue={String(book.publisher_id)}>
              {publishers.map((p) => <option key={p.publisher_id} value={p.publisher_id}>{p.name}</option>)}
            </select>
          </label>
          <label>出版日期 <input type="date" name="pub_date" defaultValue={book.pub_date || ''} /></label>
          <label>定价 <input type="number" name="price" step="0.01" min="0.01" defaultValue={book.price} /></label>
          <label>最低库存 <input type="number" name="min_qty" min="0" defaultValue={book.min_qty} /></label>
          <label>存放位置 <input name="location" defaultValue={book.location || ''} /></label>
          <label>目录 <textarea name="toc" rows="2" defaultValue={book.toc || ''} /></label>
          <label>简介 <textarea name="description" rows="3" defaultValue={book.description || ''} /></label>
          <button className="primary">保存修改</button>
        </form>

        <div className="panel">
          <h2>库存操作</h2>
          <p>当前库存 <b className="price">{book.stock_qty}</b> 本（下限 {book.min_qty}）</p>
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              const r = await api(`/api/admin/books/${encodeURIComponent(book.isbn)}/stock`, {
                delta: fd.get('delta'), reason: fd.get('reason'),
              });
              notify(r);
              if (r.ok) await refresh();
            }}
          >
            <label>变动数量（正数入库，负数出库） <input type="number" name="delta" defaultValue="10" required /></label>
            <label>原因
              <select name="reason">
                <option value="purchase">采购补货</option>
                <option value="manual">盘点调整</option>
                <option value="return">退货入库</option>
                <option value="damage">破损出库</option>
              </select>
            </label>
            <button className="primary">提交库存变动</button>
          </form>
          <h3>最近库存流水</h3>
          <div className="table-wrap">
            <table>
              <thead><tr><th>时间</th><th className="num">变动</th><th className="num">结存</th><th>原因</th></tr></thead>
              <tbody>
                {logs.length ? logs.map((l) => (
                  <tr key={l.log_id}>
                    <td>{l.log_time}</td>
                    <td className={`num ${l.change_qty < 0 ? 'neg' : ''}`}>{l.change_qty > 0 ? `+${l.change_qty}` : l.change_qty}</td>
                    <td className="num">{l.qty_after}</td>
                    <td>{l.reason}</td>
                  </tr>
                )) : (
                  <tr><td colSpan="4" className="muted">暂无流水。</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </>
  );
}

export function AdminSuppliers() {
  const { tick, notify, refresh } = useApp();
  const { data } = useData('/api/admin/suppliers', tick);
  if (!data) return <Loading />;
  if (!data.ok) return <NeedAdmin message={data.message} />;
  const { suppliers, supplies, books } = data;
  return (
    <>
      <h1>供应商管理</h1>
      <details className="panel">
        <summary><b>新增供应商</b></summary>
        <form
          className="grid-form"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = e.currentTarget;
            const r = await api('/api/admin/suppliers', Object.fromEntries(new FormData(f).entries()));
            notify(r);
            if (r.ok) {
              f.reset();
              await refresh();
            }
          }}
        >
          <label>名称 <input name="name" required /></label>
          <label>联系人 <input name="contact" /></label>
          <label>电话 <input name="phone" /></label>
          <label>邮箱 <input type="email" name="email" /></label>
          <label className="span2">地址 <input name="address" /></label>
          <button className="primary span2">保存</button>
        </form>
      </details>

      <section className="panel">
        <h2>供应商列表</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>编号</th><th>名称</th><th>联系人</th><th>电话</th><th>邮箱</th></tr></thead>
            <tbody>
              {suppliers.map((s) => (
                <tr key={s.supplier_id}>
                  <td>{s.supplier_id}</td><td>{s.name}</td><td>{s.contact || '—'}</td>
                  <td>{s.phone || '—'}</td><td>{s.email || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <h2>供货信息</h2>
        <form
          className="inline-form"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = e.currentTarget;
            const r = await api('/api/admin/suppliers/supply', Object.fromEntries(new FormData(f).entries()));
            notify(r);
            if (r.ok) {
              f.reset();
              await refresh();
            }
          }}
        >
          <select name="supplier_id" required defaultValue="">
            <option value="">选择供应商</option>
            {suppliers.map((s) => <option key={s.supplier_id} value={s.supplier_id}>{s.name}</option>)}
          </select>
          <select name="isbn" required defaultValue="">
            <option value="">选择书目</option>
            {books.map((b) => <option key={b.isbn} value={b.isbn}>{b.title}</option>)}
          </select>
          <input type="number" name="supply_price" step="0.01" min="0.01" placeholder="供货价" required />
          <input type="number" name="lead_days" min="0" defaultValue="5" placeholder="供货周期" />
          <button className="primary small">保存供货关系</button>
        </form>
        <div className="table-wrap">
          <table>
            <thead><tr><th>供应商</th><th>书目</th><th>书号</th><th className="num">供货价</th><th className="num">周期(天)</th></tr></thead>
            <tbody>
              {supplies.map((s) => (
                <tr key={`${s.supplier_id}-${s.isbn}`}>
                  <td>{s.supplier_name}</td><td>{s.title}</td><td>{s.isbn}</td>
                  <td className="num">{money(s.supply_price)}</td><td className="num">{s.lead_days}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

export function AdminShortages() {
  const { tick, notify, refresh } = useApp();
  const { data } = useData('/api/admin/shortages', tick);
  if (!data) return <Loading />;
  if (!data.ok) return <NeedAdmin message={data.message} />;
  const { shortages, suppliers, pos, items } = data;
  return (
    <>
      <h1>缺书登记与采购</h1>
      <section className="panel">
        <h2>按供应商生成采购单</h2>
        <form
          className="inline-form"
          onSubmit={async (e) => {
            e.preventDefault();
            const supplier_id = new FormData(e.currentTarget).get('supplier_id');
            const r = await api('/api/admin/shortages/purchase', { supplier_id });
            notify(r);
            await refresh();
          }}
        >
          <select name="supplier_id" required defaultValue="">
            <option value="">选择供应商</option>
            {suppliers.map((s) => <option key={s.supplier_id} value={s.supplier_id}>{s.name}</option>)}
          </select>
          <button className="primary">汇总待采购缺书并生成</button>
        </form>
        <p className="muted small">只汇总该供应商有报价且状态为“待采购”的记录；生成后缺书状态变为“已下采购单”。</p>
      </section>

      <section className="panel">
        <h2>缺书登记</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>书号</th><th>书名</th><th>出版社</th><th className="num">数量</th><th>登记日期</th><th>客户</th><th>建议供应商</th><th>状态</th></tr></thead>
            <tbody>
              {shortages.length ? shortages.map((s) => (
                <tr key={s.shortage_id}>
                  <td>{s.isbn || '—'}</td><td>{s.title}</td><td>{s.publisher || '—'}</td>
                  <td className="num">{s.qty}</td><td>{s.reg_date}</td><td>{s.customer_name || '—'}</td>
                  <td>{s.supplier_name || '未指定'}</td>
                  <td><Badge map={SHORTAGE_STATUS} status={s.status} /></td>
                </tr>
              )) : (
                <tr><td colSpan="8" className="muted">暂无缺书登记。</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <h2>采购单</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>采购单</th><th>供应商</th><th>日期</th><th className="num">品种</th><th className="num">数量</th><th className="num">金额</th><th>状态</th><th></th></tr></thead>
            <tbody>
              {pos.length ? pos.map((po) => (
                <Fragment key={po.po_id}>
                  <tr>
                    <td>#{po.po_id}</td><td>{po.supplier_name}</td><td>{po.order_date}</td>
                    <td className="num">{po.item_kinds}</td><td className="num">{po.total_qty}</td>
                    <td className="num">{money(po.total_amount)}</td>
                    <td><Badge map={PO_STATUS} status={po.status} /></td>
                    <td>
                      {po.status === 'created' && (
                        <form
                          onSubmit={async (e) => {
                            e.preventDefault();
                            const r = await api(`/api/admin/purchases/${po.po_id}/receive`, {});
                            notify(r);
                            await refresh();
                          }}
                        >
                          <button className="primary small">确认到货入库</button>
                        </form>
                      )}
                    </td>
                  </tr>
                  <tr className="sub-row">
                    <td colSpan="8">
                      明细：
                      {items.filter((it) => it.po_id === po.po_id).length
                        ? items.filter((it) => it.po_id === po.po_id)
                          .map((it) => `${it.title} × ${it.qty}（${money(it.unit_price)}）`).join('；')
                        : '—'}
                    </td>
                  </tr>
                </Fragment>
              )) : (
                <tr><td colSpan="8" className="muted">暂无采购单。</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

const TABS = [
  ['', '全部'], ['pending', '待付款'], ['paid', '已付款'], ['shipped', '已发货'], ['cancelled', '已取消'],
];

export function AdminOrders({ route }) {
  const { tick, notify, refresh } = useApp();
  const status = route.query?.status || '';
  const { data } = useData(`/api/admin/orders?status=${encodeURIComponent(status)}`, tick);
  if (!data) return <Loading />;
  if (!data.ok) return <NeedAdmin message={data.message} />;
  const orders = data.orders;
  return (
    <>
      <h1>订单与发货</h1>
      <div className="tabs">
        {TABS.map(([value, label]) => (
          <Link
            key={value}
            to={value ? `/admin/orders?status=${value}` : '/admin/orders'}
            className={status === value ? 'active' : ''}
          >
            {label}
          </Link>
        ))}
      </div>

      <div className="table-wrap">
        <table>
          <thead><tr><th>订单</th><th>客户</th><th>日期</th><th className="num">金额</th><th>状态</th><th>收货信息</th><th>发货操作</th></tr></thead>
          <tbody>
            {orders.length ? orders.map((o) => (
              <tr key={o.order_id}>
                <td>#{o.order_id}<br /><span className="muted small">{o.item_kinds} 种 / {o.total_qty} 本</span></td>
                <td>{o.customer_name}</td>
                <td>{o.order_date}</td>
                <td className="num">{money(o.total_amount)}</td>
                <td><Badge map={ORDER_STATUS} status={o.status} /></td>
                <td>{o.ship_address}{o.carrier && <><br /><span className="muted small">{o.carrier} {o.tracking_no}</span></>}</td>
                <td>
                  {o.status === 'paid' ? (
                    <form
                      className="stack tight"
                      onSubmit={async (e) => {
                        e.preventDefault();
                        const fd = new FormData(e.currentTarget);
                        const r = await api(`/api/admin/orders/${o.order_id}/ship`, {
                          carrier: fd.get('carrier'), tracking_no: fd.get('tracking_no'),
                        });
                        notify(r);
                        await refresh();
                      }}
                    >
                      <input name="carrier" defaultValue="顺丰速运" placeholder="承运商" />
                      <input name="tracking_no" placeholder="运单号" />
                      <button className="primary small">发货并扣库存</button>
                    </form>
                  ) : o.status === 'pending' ? (
                    <span className="muted small">等待客户付款</span>
                  ) : '—'}
                </td>
              </tr>
            )) : (
              <tr><td colSpan="7" className="muted">暂无订单。</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function AdminCustomers() {
  const { tick, notify, refresh } = useApp();
  const { data } = useData('/api/admin/customers', tick);
  if (!data) return <Loading />;
  if (!data.ok) return <NeedAdmin message={data.message} />;
  const { customers, levels } = data;
  return (
    <>
      <h1>客户与信用管理</h1>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th><th>登录ID</th><th>姓名</th><th className="num">余额</th><th>等级</th>
              <th className="num">折扣</th><th>透支</th><th className="num">累计消费</th><th>充值</th><th>调整等级</th>
            </tr>
          </thead>
          <tbody>
            {customers.map((c) => (
              <tr key={c.customer_id}>
                <td>{c.customer_id}</td><td>{c.login_id}</td><td>{c.name}</td>
                <td className={`num ${Number(c.balance) < 0 ? 'neg' : ''}`}>{money(c.balance)}</td>
                <td>{c.level_name}</td><td className="num">{pct(c.discount)}%</td>
                <td>
                  {c.allow_defer
                    ? c.credit_limit == null ? '无限' : money(c.credit_limit)
                    : '不可'}
                </td>
                <td className="num">{money(c.total_spent)}</td>
                <td>
                  <form
                    className="inline"
                    onSubmit={async (e) => {
                      e.preventDefault();
                      const f = e.currentTarget;
                      const amount = String(new FormData(f).get('amount') || '');
                      const r = await api(`/api/admin/customers/${c.customer_id}/topup`, { amount });
                      notify(r);
                      if (r.ok) {
                        f.reset();
                        await refresh();
                      }
                    }}
                  >
                    <input type="number" name="amount" step="0.01" min="0.01" placeholder="金额" className="mini" />
                    <button className="ghost small">入账</button>
                  </form>
                </td>
                <td>
                  <form
                    className="inline"
                    onSubmit={async (e) => {
                      e.preventDefault();
                      const level = String(new FormData(e.currentTarget).get('level') || '');
                      const r = await api(`/api/admin/customers/${c.customer_id}/credit`, { level });
                      notify(r);
                      if (r.ok) await refresh();
                    }}
                  >
                    <select name="level" className="mini" defaultValue={String(c.credit_level)} key={c.credit_level}>
                      {levels.map((l) => <option key={l.level} value={l.level}>{l.level}级</option>)}
                    </select>
                    <button className="ghost small">应用</button>
                  </form>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <section className="panel">
        <h2>信用等级规则</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>等级</th><th className="num">折扣</th><th>先发书后付款</th><th className="num">透支额度</th></tr></thead>
            <tbody>
              {levels.map((l) => (
                <tr key={l.level}>
                  <td>{l.level} 级</td><td className="num">{pct(l.discount)}%</td>
                  <td>{l.allow_defer ? '是' : '否'}</td>
                  <td className="num">
                    {!l.allow_defer ? '—' : l.credit_limit == null ? '无限制' : money(l.credit_limit)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
