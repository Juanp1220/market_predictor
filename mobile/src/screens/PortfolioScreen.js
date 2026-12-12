import React, { useCallback, useEffect, useState } from 'react';
import { Alert, Pressable, RefreshControl, ScrollView, Text, View } from 'react-native';
import { api, resolveSymbol } from '../api';
import SymbolInput from '../SymbolInput';
import AlertBell from '../AlertBell';
import { Button, C, Card, ErrorBox, Input, Loading, Muted, Row, Title, money, pct, recColor, s } from '../ui';

const SLICE_COLORS = ['#4c8dff', '#22c55e', '#f59e0b', '#a855f7', '#ec4899', '#14b8a6', '#f97316', '#64748b'];
const up = (v) => (v >= 0 ? C.up : C.down);
const signed = (v) => (v >= 0 ? `+${money(v)}` : `-${money(-v)}`);

/** Track what you really own. No trading happens here. */
export default function PortfolioScreen({ onOpen }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [open, setOpen] = useState(null);
  const [editing, setEditing] = useState(null); // null = closed, {} = new, {symbol,...} = edit
  const [rules, setRules] = useState({});

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await api.holdings());
      setRules(await api.alertRules());
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const remove = (sym) =>
    Alert.alert('Remove', `Stop tracking ${sym}?`, [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Remove',
        style: 'destructive',
        onPress: async () => {
          try {
            setData(await api.removeHolding(sym));
            setOpen(null);
          } catch (e) {
            Alert.alert('Error', e.message);
          }
        },
      },
    ]);

  const holdings = data ? data.holdings : [];
  const ok = holdings.filter((h) => h.value != null);

  return (
    <ScrollView
      contentContainerStyle={s.screen}
      keyboardShouldPersistTaps="handled"
      refreshControl={
        <RefreshControl refreshing={refreshing} tintColor={C.accent}
          onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />
      }
    >
      <Text style={s.h1}>Portfolio</Text>
      <Muted style={{ marginBottom: 12 }}>Track what you own · tap a holding for options · pull to refresh</Muted>
      <ErrorBox error={error} />
      {!data && !error && <Loading label="Getting prices (first load can take a minute)…" />}

      {data && ok.length > 0 && (
        <Card>
          <Muted>Total value</Muted>
          <Text style={{ color: C.text, fontSize: 32, fontWeight: '800', marginVertical: 2 }}>{money(data.total_value)}</Text>
          <Text style={{ color: up(data.day_change), fontWeight: '700' }}>
            {signed(data.day_change)} ({pct(data.day_change_pct)}) today
          </Text>
          {data.total_gain != null && (
            <Text style={{ color: up(data.total_gain), fontWeight: '700', marginTop: 2 }}>
              {signed(data.total_gain)} ({pct(data.total_gain_pct)}) all time
            </Text>
          )}
          <View style={{ flexDirection: 'row', height: 10, borderRadius: 5, overflow: 'hidden', marginTop: 14 }}>
            {ok.map((h, i) => (
              <View key={h.symbol} style={{ flex: h.weight, backgroundColor: SLICE_COLORS[i % SLICE_COLORS.length] }} />
            ))}
          </View>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', marginTop: 8, columnGap: 14, rowGap: 4 }}>
            {ok.map((h, i) => (
              <Row key={h.symbol}>
                <View style={{ width: 8, height: 8, borderRadius: 4, marginRight: 5,
                  backgroundColor: SLICE_COLORS[i % SLICE_COLORS.length] }} />
                <Muted style={{ fontSize: 12 }}>{h.symbol} {(h.weight * 100).toFixed(0)}%</Muted>
              </Row>
            ))}
          </View>
        </Card>
      )}

      {data && holdings.length === 0 && !editing && (
        <Card>
          <Title>Nothing tracked yet</Title>
          <Muted style={{ marginBottom: 10 }}>
            Add the stocks and crypto you own to see their total value, daily change, gains, and what the model thinks of each.
          </Muted>
        </Card>
      )}

      {holdings.map((h) => (
        <Pressable key={h.symbol} onPress={() => setOpen(open === h.symbol ? null : h.symbol)}>
          <Card>
            {h.error ? (
              <>
                <Text style={{ color: C.text, fontWeight: '700', fontSize: 17 }}>{h.symbol}</Text>
                <Muted>{h.error}</Muted>
              </>
            ) : (
              <>
                <Row style={{ justifyContent: 'space-between' }}>
                  <View style={{ flex: 1 }}>
                    <Text style={{ color: C.text, fontWeight: '700', fontSize: 17 }}>{h.symbol}</Text>
                    <Muted style={{ fontSize: 13 }}>{fmtShares(h.shares)} × {money(h.price)}</Muted>
                  </View>
                  <View style={{ alignItems: 'flex-end', marginRight: 14 }}>
                    <Text style={{ color: C.text, fontWeight: '700', fontSize: 17 }}>{money(h.value)}</Text>
                    <Text style={{ color: up(h.change_1d), fontSize: 13 }}>{pct(h.change_1d)} today</Text>
                  </View>
                  <AlertBell symbol={h.symbol} rules={rules} onRules={setRules} />
                </Row>
                <Row style={{ justifyContent: 'space-between', marginTop: 8 }}>
                  <Muted style={{ fontSize: 13 }}>
                    {h.gain != null
                      ? <Text style={{ color: up(h.gain) }}>{signed(h.gain)} ({pct(h.gain_pct)})</Text>
                      : 'Add your cost to see gains'}
                  </Muted>
                  <View style={{ backgroundColor: recColor(h.recommendation), borderRadius: 6, paddingHorizontal: 8, paddingVertical: 2 }}>
                    <Text style={{ color: 'white', fontWeight: '800', fontSize: 12 }}>{h.recommendation}</Text>
                  </View>
                </Row>
              </>
            )}
            {open === h.symbol && (
              <Row style={{ marginTop: 12, gap: 8 }}>
                {!h.error && (
                  <View style={{ flex: 1 }}><Button small kind="secondary" title="Analyze" onPress={() => onOpen(h.symbol)} /></View>
                )}
                <View style={{ flex: 1 }}><Button small kind="secondary" title="Edit" onPress={() => setEditing(h)} /></View>
                <View style={{ flex: 1 }}><Button small kind="danger" title="Remove" onPress={() => remove(h.symbol)} /></View>
              </Row>
            )}
          </Card>
        </Pressable>
      ))}

      {data && (editing
        ? <HoldingForm initial={editing} onDone={(d) => { if (d) setData(d); setEditing(null); }} />
        : <Button title="+ Add a holding" onPress={() => setEditing({})} />)}

      <Muted style={{ fontSize: 12, textAlign: 'center', marginTop: 16, lineHeight: 17 }}>
        Prices from Yahoo Finance, updated about every 15 minutes. The model's signal is for learning, not financial advice.
      </Muted>
    </ScrollView>
  );
}

function fmtShares(n) {
  return Number.isInteger(n) ? String(n) : n.toFixed(n < 1 ? 6 : 4).replace(/0+$/, '');
}

function HoldingForm({ initial, onDone }) {
  const editing = !!initial.symbol;
  const [sym, setSym] = useState(initial.symbol || '');
  const [shares, setShares] = useState(initial.shares != null ? String(initial.shares) : '');
  const [cost, setCost] = useState(initial.avg_cost != null ? String(initial.avg_cost) : '');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);

  const save = async () => {
    setErr(null);
    const n = parseFloat(shares);
    if (!(n > 0)) return setErr(new Error('Enter how many shares (or coins) you own'));
    const c = cost.trim() === '' ? null : parseFloat(cost.replace(/[$,]/g, ''));
    if (c != null && !(c >= 0)) return setErr(new Error('Average cost should be a number, like 182.50'));
    setBusy(true);
    try {
      const t = editing ? initial.symbol : await resolveSymbol(sym);
      onDone(await api.setHolding(t, n, c));
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <Title>{editing ? `Edit ${initial.symbol}` : 'Add a holding'}</Title>
      {!editing && <SymbolInput value={sym} onChangeText={setSym} style={{ marginBottom: 10 }} />}
      <Muted style={{ fontSize: 13, marginBottom: 4 }}>Shares or coins you own</Muted>
      <Input value={shares} onChangeText={setShares} placeholder="e.g. 10 or 0.25" keyboardType="decimal-pad"
        style={{ marginBottom: 10 }} />
      <Muted style={{ fontSize: 13, marginBottom: 4 }}>Average price you paid (optional)</Muted>
      <Input value={cost} onChangeText={setCost} placeholder="e.g. 182.50" keyboardType="decimal-pad"
        style={{ marginBottom: 12 }} />
      <ErrorBox error={err} />
      <Row style={{ gap: 8 }}>
        <View style={{ flex: 1 }}><Button kind="secondary" title="Cancel" onPress={() => onDone(null)} /></View>
        <View style={{ flex: 1 }}><Button title={busy ? 'Saving…' : 'Save'} onPress={save} disabled={busy} /></View>
      </Row>
    </Card>
  );
}
