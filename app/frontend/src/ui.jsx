import { createContext, useContext, useEffect, useState } from 'react';
import { api } from './api';

export const NavContext = createContext(() => {});
export const AppContext = createContext(null);
export const useApp = () => useContext(AppContext);

export function Link({ to, children, onClick, ...rest }) {
  const nav = useContext(NavContext);
  const handle = (e) => {
    if (onClick) onClick(e);
    if (e.defaultPrevented) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    nav(to);
  };
  return (
    <a href={to} {...rest} onClick={handle}>
      {children}
    </a>
  );
}

export function useData(url, tick) {
  const [state, setState] = useState({ data: null });
  useEffect(() => {
    let alive = true;
    api(url).then((r) => {
      if (alive) setState({ data: r });
    });
    return () => {
      alive = false;
    };
  }, [url, tick]);
  return state;
}

export function Loading() {
  return <p className="empty">加载中…</p>;
}

export const money = (v) => `¥${Number(v ?? 0).toFixed(2)}`;
export const fixed2 = (v) => Number(v ?? 0).toFixed(2);
export const pct = (d) => Math.round(Number(d ?? 0) * 100);

export const ORDER_STATUS = {
  pending: '待付款',
  paid: '已付款',
  shipped: '已发货',
  completed: '已完成',
  cancelled: '已取消',
};
export const SHORTAGE_STATUS = {
  open: '待采购',
  ordered: '已下采购单',
  closed: '已到货',
  cancelled: '已取消',
};
export const PO_STATUS = { created: '待入库', received: '已入库', cancelled: '已取消' };
export const TXN_TYPE = { topup: '充值', pay: '订单付款', refund: '退款' };

export function Badge({ map, status }) {
  return <span className={`badge ${status}`}>{map[status] ?? status}</span>;
}
