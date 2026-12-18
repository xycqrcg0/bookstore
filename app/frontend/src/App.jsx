import { useCallback, useEffect, useState } from 'react';
import { api } from './api';
import { AppContext, NavContext } from './ui';
import Home from './pages/Shop';
import {
  BookDetail, Cart, Checkout, Login, Register, Orders, OrderDetail, Shortage,
} from './pages/Shop';
import {
  AdminLogin, AdminDashboard, AdminBooks, AdminBookEdit, AdminSuppliers,
  AdminShortages, AdminOrders, AdminCustomers,
} from './pages/Admin';


function NotFound() {
  return (
    <div className="auth">
      <h1>404</h1>
      <p className="muted">页面或资源不存在</p>
      <a className="button primary" href="/">返回首页</a>
    </div>
  );
}

function resolveRoute(rawPath, search) {
  const params = new URLSearchParams(search);
  const path = rawPath.replace(/\/+$/, '') || '/';
  const query = Object.fromEntries(params.entries());
  let m;
  if (path === '/') return { view: 'home', query };
  if ((m = path.match(/^\/book\/([^/]+)$/))) return { view: 'book', isbn: decodeURIComponent(m[1]) };
  if (path === '/cart') return { view: 'cart' };
  if (path === '/checkout') return { view: 'checkout' };
  if (path === '/login') return { view: 'login', query };
  if (path === '/register') return { view: 'register' };
  if (path === '/orders') return { view: 'orders' };
  if ((m = path.match(/^\/orders\/(\d+)$/))) return { view: 'order', id: m[1] };
  if (path === '/shortage') return { view: 'shortage' };
  if (path === '/admin/login') return { view: 'adminLogin', query };
  if (path === '/admin') return { view: 'adminDashboard' };
  if (path === '/admin/books') return { view: 'adminBooks' };
  if ((m = path.match(/^\/admin\/books\/([^/]+)$/))) return { view: 'adminBookEdit', isbn: decodeURIComponent(m[1]) };
  if (path === '/admin/suppliers') return { view: 'adminSuppliers' };
  if (path === '/admin/shortages') return { view: 'adminShortages' };
  if (path === '/admin/orders') return { view: 'adminOrders', query };
  if (path === '/admin/customers') return { view: 'adminCustomers' };
  return { view: 'notfound' };
}

const VIEWS = {
  home: Home, book: BookDetail, cart: Cart, checkout: Checkout, login: Login,
  register: Register, orders: Orders, order: OrderDetail, shortage: Shortage,
  adminLogin: AdminLogin, adminDashboard: AdminDashboard, adminBooks: AdminBooks,
  adminBookEdit: AdminBookEdit, adminSuppliers: AdminSuppliers,
  adminShortages: AdminShortages, adminOrders: AdminOrders,
  adminCustomers: AdminCustomers, notfound: NotFound,
};

export default function App() {
  const [loc, setLoc] = useState({ path: window.location.pathname, search: window.location.search });
  const [me, setMe] = useState(null);
  const [tick, setTick] = useState(0);
  const [flash, setFlash] = useState(null);

  const loadMe = useCallback(async () => {
    const r = await api('/api/me');
    if (r.ok) setMe(r);
  }, []);

  useEffect(() => {
    loadMe();
    const onPop = () => {
      setLoc({ path: window.location.pathname, search: window.location.search });
      setFlash(null);
    };
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, [loadMe]);

  const nav = useCallback((to) => {
    window.history.pushState({}, '', to);
    setLoc({ path: window.location.pathname, search: window.location.search });
    setFlash(null);
    window.scrollTo(0, 0);
  }, []);

  const notify = useCallback((r, successType = 'success') => {
    setFlash(r.ok ? { type: successType, message: r.message } : { type: r.type || 'error', message: r.message });
  }, []);

  const refresh = useCallback(async () => {
    await loadMe();
    setTick((t) => t + 1);
  }, [loadMe]);

  const route = resolveRoute(loc.path, loc.search);
  const View = VIEWS[route.view] || NotFound;
  const user = me?.user || null;
  const isAdmin = !!me?.is_admin;
  const cartCount = me?.cart_count || 0;

  const ctx = { nav, me, user, isAdmin, cartCount, tick, refresh, notify, flash, setFlash };

  const onSearch = (e) => {
    e.preventDefault();
    const q = new FormData(e.currentTarget).get('q') || '';
    nav(q ? `/?q=${encodeURIComponent(q)}` : '/');
  };

  const onLogout = async (e) => {
    e.preventDefault();
    await api('/api/logout', {});
    nav('/');
    await refresh();
  };

  const onAdminLogout = async (e) => {
    e.preventDefault();
    await api('/api/admin/logout', {});
    nav('/');
    await refresh();
  };

  const body = <View route={route} />;

  return (
    <NavContext.Provider value={nav}>
      <AppContext.Provider value={ctx}>
        <header className="topbar">
          <div className="wrap bar">
            <a className="brand" href={isAdmin ? '/admin' : '/'} onClick={(e) => { e.preventDefault(); nav(isAdmin ? '/admin' : '/'); }}>
              拾卷书店<span>网上书店管理系统</span>
            </a>
            {isAdmin ? (
              <>
                <nav className="nav">
                  <a href="/admin" onClick={(e) => { e.preventDefault(); nav('/admin'); }}>控制台</a>
                  <a href="/admin/books" onClick={(e) => { e.preventDefault(); nav('/admin/books'); }}>书目库存</a>
                  <a href="/admin/shortages" onClick={(e) => { e.preventDefault(); nav('/admin/shortages'); }}>缺书采购</a>
                  <a href="/admin/orders" onClick={(e) => { e.preventDefault(); nav('/admin/orders'); }}>订单发货</a>
                  <a href="/admin/suppliers" onClick={(e) => { e.preventDefault(); nav('/admin/suppliers'); }}>供应商</a>
                  <a href="/admin/customers" onClick={(e) => { e.preventDefault(); nav('/admin/customers'); }}>客户信用</a>
                </nav>
                <form className="inline" onSubmit={onAdminLogout}>
                  <button className="ghost small">退出管理</button>
                </form>
              </>
            ) : (
              <>
                <form className="search" onSubmit={onSearch} key={loc.path + loc.search}>
                  <input type="text" name="q" defaultValue={route.query?.q || ''} placeholder="书名 / 作者 / 出版社 / 关键字" />
                  <button className="primary small">搜索</button>
                </form>
                <nav className="nav">
                  <a href="/" onClick={(e) => { e.preventDefault(); nav('/'); }}>书目</a>
                  <a href="/shortage" onClick={(e) => { e.preventDefault(); nav('/shortage'); }}>缺书登记</a>
                  <a href="/cart" onClick={(e) => { e.preventDefault(); nav('/cart'); }}>
                    购物车{cartCount > 0 && <b className="pill">{cartCount}</b>}
                  </a>
                  {user ? (
                    <>
                      <a href="/orders" onClick={(e) => { e.preventDefault(); nav('/orders'); }}>我的订单</a>
                      <form className="inline" onSubmit={onLogout}>
                        <button className="ghost small">{user.name}，退出</button>
                      </form>
                    </>
                  ) : (
                    <>
                      <a href="/login" onClick={(e) => { e.preventDefault(); nav('/login'); }}>登录</a>
                      <a href="/register" onClick={(e) => { e.preventDefault(); nav('/register'); }}>注册</a>
                    </>
                  )}
                </nav>
              </>
            )}
          </div>
        </header>

        <main className="wrap">
          {flash?.message && (
            <div className="flashes">
              <div className={`flash ${flash.type}`}>{flash.message}</div>
            </div>
          )}
          {body}
        </main>

        <footer className="footer">
          <div className="wrap">数据库系统原理课程设计 · 网上书店管理系统 · MySQL 8 + Flask + React · 演示数据均为虚构</div>
        </footer>
      </AppContext.Provider>
    </NavContext.Provider>
  );
}
