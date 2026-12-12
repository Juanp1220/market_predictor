import React, { useCallback, useEffect, useState } from 'react';
import { Alert, RefreshControl, ScrollView, Text, View } from 'react-native';
import { api, resolveSymbol } from '../api';
import SymbolInput from '../SymbolInput';
import { Button, C, Card, ErrorBox, Input, Loading, Muted, Row, Stat, Title, money, pct, s } from '../ui';

export default function PaperScreen() {
  const [pf, setPf] = useState(null);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sym, setSym] = useState('');
  const [amount, setAmount] = useState('1000');
  const [lastAuto, setLastAuto] = useState(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setPf(await api.portfolio());
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const act = async (fn) => {
    setBusy(true);
    try {
      await fn();
      await load();
    } catch (e) {
      Alert.alert('Error', e.message);
    } finally {
      setBusy(false);
    }
  };

  const buy = () =>
    act(async () => {
      const t = await resolveSymbol(sym);
      await api.buy(t, parseFloat(amount) || 0);
      setSym('');
    });

  const sell = (symbol) =>
    Alert.alert('Sell', `Sell all of your ${symbol}?`, [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Sell', style: 'destructive', onPress: () => act(() => api.sell(symbol)) },
    ]);

  const auto = () =>
    act(async () => {
      const r = await api.auto();
      setLastAuto(r.actions);
    });

  const reset = () =>
    Alert.alert('Reset account', 'Start over with $10,000 of fake money?', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Reset', style: 'destructive', onPress: () => act(() => api.reset(10000)) },
    ]);

  return (
    <ScrollView
      contentContainerStyle={s.screen}
      keyboardShouldPersistTaps="handled"
      refreshControl={
        <RefreshControl refreshing={refreshing} tintColor={C.accent}
          onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />
      }
    >
      <Text style={s.h1}>Paper trading</Text>
      <Muted style={{ marginBottom: 12 }}>Fake money, real prices. Practice without risk.</Muted>
      <ErrorBox error={error} />
      {!pf && !error && <Loading />}

      {pf && (
        <>
          <Card>
            <Muted>Account value</Muted>
            <Text style={{ color: C.text, fontSize: 32, fontWeight: '800' }}>{money(pf.equity)}</Text>
            <Text style={{ color: pf.total_return >= 0 ? C.up : C.down, fontWeight: '700' }}>
              {pct(pf.total_return, 2)} since start ({money(pf.starting_cash)})
            </Text>
            <Row style={{ marginTop: 8 }}>
              <Stat label="Cash" value={money(pf.cash)} />
              <Stat label="Invested" value={money(pf.invested)} />
            </Row>
          </Card>

          <Card>
            <Title>Auto-trader</Title>
            <Muted style={{ marginBottom: 10 }}>
              Runs the strategy on every watchlist ticker: buys on strong signals and sells on weak signals,
              stop-losses, or trailing stops. Run it once a day.
            </Muted>
            <Button title={busy ? 'Working…' : 'Run auto-trader now'} onPress={auto} disabled={busy} />
            {lastAuto && lastAuto.map((a) => (
              <Row key={a.symbol} style={{ justifyContent: 'space-between', paddingVertical: 4 }}>
                <Text style={{ color: C.text, fontWeight: '700' }}>{a.symbol}</Text>
                <Text style={{ color: a.action === 'buy' ? C.up : a.action === 'sell' ? C.down : C.muted }}>
                  {a.action.toUpperCase()} · {a.reason.replace(/_/g, ' ')}
                </Text>
              </Row>
            ))}
          </Card>

          <Card>
            <Title>Manual buy</Title>
            <Row style={{ alignItems: 'flex-start' }}>
              <SymbolInput value={sym} onChangeText={setSym} placeholder="Company or ticker"
                style={{ flex: 1, marginRight: 8 }} />
              <Input value={amount} onChangeText={setAmount} placeholder="$" keyboardType="numeric"
                style={{ width: 100, marginRight: 8 }} />
              <Button title="Buy" kind="success" onPress={buy} disabled={busy} />
            </Row>
          </Card>

          <Card>
            <Title>Positions</Title>
            {pf.positions.length === 0 && <Muted>No positions. You're all in cash.</Muted>}
            {pf.positions.map((p) => (
              <Row key={p.symbol} style={{ justifyContent: 'space-between', paddingVertical: 8, borderBottomWidth: 1, borderColor: C.border }}>
                <View style={{ flex: 1 }}>
                  <Text style={{ color: C.text, fontWeight: '700' }}>{p.symbol}</Text>
                  <Muted style={{ fontSize: 12 }}>{p.qty.toFixed(4)} @ {money(p.entry_price)}</Muted>
                </View>
                <View style={{ alignItems: 'flex-end', marginRight: 10 }}>
                  <Text style={{ color: C.text }}>{money(p.value)}</Text>
                  <Text style={{ color: p.pnl >= 0 ? C.up : C.down, fontSize: 12 }}>{pct(p.pnl_pct)}</Text>
                </View>
                <Button title="Sell" kind="danger" small onPress={() => sell(p.symbol)} disabled={busy} />
              </Row>
            ))}
          </Card>

          <Card>
            <Title>History</Title>
            {pf.history.length === 0 && <Muted>No trades yet.</Muted>}
            {pf.history.slice(0, 20).map((t, i) => (
              <Row key={i} style={{ justifyContent: 'space-between', paddingVertical: 5 }}>
                <Text style={{ color: t.side === 'buy' ? C.up : C.down, fontWeight: '700', width: 44 }}>
                  {t.side.toUpperCase()}
                </Text>
                <Text style={{ color: C.text, flex: 1 }}>{t.symbol}</Text>
                <Muted style={{ fontSize: 12 }}>{money(t.value)} · {t.reason.replace(/_/g, ' ')}</Muted>
              </Row>
            ))}
          </Card>

          <Button title="Reset account" kind="secondary" onPress={reset} />
        </>
      )}
    </ScrollView>
  );
}
