export async function api(path, body) {
  const opt = { credentials: 'same-origin', headers: {} };
  if (body !== undefined) {
    opt.method = 'POST';
    opt.headers['Content-Type'] = 'application/json';
    opt.body = JSON.stringify(body);
  }
  try {
    const res = await fetch(path, opt);
    const ct = res.headers.get('content-type') || '';
    if (!ct.includes('application/json')) {
      return { ok: false, message: `请求失败（HTTP ${res.status}）` };
    }
    return await res.json();
  } catch {
    return { ok: false, message: '网络异常，请稍后重试' };
  }
}
