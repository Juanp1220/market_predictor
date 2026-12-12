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
  signal: (s) => request(`/signal/${enc(s)}`),
  backtest: (s) => request(`/backtest/${enc(s)}`, { timeout: 300000 }),
  watchlist: () => request('/watchlist', { timeout: 300000 }),
  addWatch: (symbol) => request('/watchlist', { method: 'POST', body: { symbol } }),
  removeWatch: (s) => request(`/watchlist/${enc(s)}`, { method: 'DELETE' }),
  portfolio: () => request('/portfolio'),
  buy: (symbol, amount) => request('/portfolio/buy', { method: 'POST', body: { symbol, amount } }),
  sell: (symbol) => request('/portfolio/sell', { method: 'POST', body: { symbol } }),
  auto: () => request('/portfolio/auto', { method: 'POST', timeout: 300000 }),
  reset: (cash) => request('/portfolio/reset', { method: 'POST', body: { cash } }),
  nbaToday: () => request('/nba/today', { timeout: 300000 }),
  nbaPredict: (home, away) => request(`/nba/predict?home=${enc(home)}&away=${enc(away)}`, { timeout: 300000 }),
  nbaLine: (prob, odds) => request(`/nba/line?prob=${prob}&odds=${odds}`),
  nbaInfo: () => request('/nba/info', { timeout: 300000 }),
};
