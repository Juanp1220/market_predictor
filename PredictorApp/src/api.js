import AsyncStorage from '@react-native-async-storage/async-storage';

const KEY = 'serverUrl';
let baseUrl = '';

export async function loadServerUrl() {
  baseUrl = (await AsyncStorage.getItem(KEY)) || '';
  return baseUrl;
}

export async function saveServerUrl(url) {
  let u = url.trim().replace(/\/+$/, '');
  if (u && !/^https?:\/\//i.test(u)) u = 'http://' + u;
  baseUrl = u;
  await AsyncStorage.setItem(KEY, u);
  return u;
}

export function getServerUrl() {
  return baseUrl;
}

async function request(path, { method = 'GET', body, timeout = 120000 } = {}) {
  if (!baseUrl) throw new Error('Set the server address in Settings first.');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const res = await fetch(`${baseUrl}/api${path}`, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `Server error ${res.status}`);
    return data;
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('The server took too long to answer.');
    if (e.message === 'Network request failed') {
      throw new Error("Can't reach the server. Is it running, and is your phone on the same Wi-Fi?");
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

const enc = encodeURIComponent;

export const api = {
  health: () => request('/health', { timeout: 8000 }),
  search: (q) => request(`/search?q=${enc(q)}`, { timeout: 20000 }),
  signal: (s) => request(`/signal/${enc(s)}`),
  backtest: (s) => request(`/backtest/${enc(s)}`, { timeout: 300000 }),
  watchlist: () => request('/watchlist', { timeout: 300000 }),
  addWatch: (symbol) => request('/watchlist', { method: 'POST', body: { symbol } }),
  removeWatch: (s) => request(`/watchlist/${enc(s)}`, { method: 'DELETE' }),
  news: (s) => request(`/news/${enc(s)}`, { timeout: 30000 }),
  alerts: (since = 0) => request(`/alerts?since=${since}`),
  alertRules: async () => (await request('/alerts?since=999999999')).rules,
  setAlert: (symbol, move_pct) => request('/alerts', { method: 'POST', body: { symbol, move_pct }, timeout: 300000 }),
  removeAlert: (s) => request(`/alerts/${enc(s)}`, { method: 'DELETE' }),
  holdings: () => request('/holdings', { timeout: 300000 }),
  setHolding: (symbol, shares, avg_cost) =>
    request('/holdings', { method: 'POST', body: { symbol, shares, avg_cost }, timeout: 300000 }),
  removeHolding: (s) => request(`/holdings/${enc(s)}`, { method: 'DELETE', timeout: 300000 }),
  portfolio: () => request('/portfolio'),
  buy: (symbol, amount) => request('/portfolio/buy', { method: 'POST', body: { symbol, amount } }),
  sell: (symbol) => request('/portfolio/sell', { method: 'POST', body: { symbol } }),
  auto: () => request('/portfolio/auto', { method: 'POST', timeout: 300000 }),
  reset: (cash) => request('/portfolio/reset', { method: 'POST', body: { cash } }),
  nbaToday: () => request('/nba/today', { timeout: 300000 }),
  nbaPredict: (home, away) => request(`/nba/predict?home=${enc(home)}&away=${enc(away)}`, { timeout: 300000 }),
  nbaLine: (prob, odds) => request(`/nba/line?prob=${prob}&odds=${odds}`),
  nbaInfo: () => request('/nba/info', { timeout: 300000 }),
  sports: () => request('/sports'),
  sportsLeague: (key) => request(`/sports/${enc(key)}`, { timeout: 600000 }),
  sportsPredict: (key, home, away, neutral) =>
    request(`/sports/${enc(key)}/predict?home=${enc(home)}&away=${enc(away)}&neutral=${neutral ? 1 : 0}`,
      { timeout: 600000 }),
  sportsLine: (prob, odds) => request(`/sports/line?prob=${prob}&odds=${odds}`),
};

/** Turn whatever was typed ("apple", "aapl", "bitcoin") into a ticker. */
export async function resolveSymbol(text) {
  const t = text.trim();
  if (!t) throw new Error('Type a company name or ticker');
  let results = [];
  try {
    results = (await api.search(t)).results;
  } catch (e) {
    // search is down: fall back to treating the text as a ticker
  }
  const exact = results.find((r) => r.symbol.toUpperCase() === t.toUpperCase());
  if (exact) return exact.symbol;
  if (results.length) return results[0].symbol;
  if (/^[A-Za-z0-9.\-^=]{1,15}$/.test(t)) return t.toUpperCase();
  throw new Error(`Couldn't find "${t}". Try the ticker instead.`);
}
