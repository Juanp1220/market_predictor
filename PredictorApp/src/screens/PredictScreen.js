import React, { useEffect, useState } from 'react';
import { Alert, ScrollView, Text, View } from 'react-native';
import { api, resolveSymbol } from '../api';
import SymbolInput from '../SymbolInput';
import NewsCard from '../NewsCard';
import {
  Button, C, Card, ErrorBox, Input, LineChart, Loading, Muted, ProbBar, Row, Stat, Title, money, pct, recColor, s,
} from '../ui';

export default function PredictScreen({ symbol: initial }) {
  const [symbol, setSymbol] = useState(initial || 'SPY');
  const [sig, setSig] = useState(null);
  const [bt, setBt] = useState(null);
  const [loading, setLoading] = useState(false);
  const [btLoading, setBtLoading] = useState(false);
  const [error, setError] = useState(null);

  const analyze = async (sym = symbol) => {
    if (!sym.trim()) return;
    setLoading(true);
    setError(null);
    setSig(null);
    setBt(null);
    try {
      const t = await resolveSymbol(sym);
      setSymbol(t);
      setSig(await api.signal(t));
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  };

  const runBacktest = async () => {
    setBtLoading(true);
    setError(null);
    try {
      setBt(await api.backtest(sig.symbol));
    } catch (e) {
      setError(e);
    } finally {
      setBtLoading(false);
    }
  };

  const addWatch = async () => {
    try {
      await api.addWatch(sig.symbol);
      Alert.alert('Added', `${sig.symbol} is on your watchlist.`);
    } catch (e) {
      Alert.alert('Error', e.message);
    }
  };

  useEffect(() => {
    if (initial) analyze(initial);
  }, [initial]);

  return (
    <ScrollView contentContainerStyle={s.screen} keyboardShouldPersistTaps="handled">
      <Text style={s.h1}>Predict</Text>
      <Muted style={{ marginBottom: 12 }}>Type a company or ticker: Apple, NVDA, Bitcoin, S&P 500</Muted>
      <Row style={{ marginBottom: 12, alignItems: 'flex-start' }}>
        <SymbolInput
          value={symbol}
          onChangeText={setSymbol}
          onPick={(t) => analyze(t)}
          onSubmitEditing={() => analyze()}
          style={{ flex: 1, marginRight: 8 }}
        />
        <Button title="Analyze" onPress={() => analyze()} disabled={loading} />
      </Row>

      <ErrorBox error={error} />
      {loading && <Loading label="Training the model on price history…" />}

      {sig && (
        <Card>
          <Row style={{ justifyContent: 'space-between' }}>
            <View>
              <Text style={{ color: C.text, fontSize: 22, fontWeight: '800' }}>{sig.symbol}</Text>
              <Muted>
                {money(sig.price)}{'  '}
                <Text style={{ color: sig.change_1d >= 0 ? C.up : C.down }}>{pct(sig.change_1d)} today</Text>
              </Muted>
            </View>
            <View style={{ backgroundColor: recColor(sig.recommendation), borderRadius: 10, paddingHorizontal: 16, paddingVertical: 8 }}>
              <Text style={{ color: 'white', fontWeight: '900', fontSize: 20 }}>{sig.recommendation}</Text>
            </View>
          </Row>
          <ProbBar
            p={sig.prob_up}
            leftLabel={`Up tomorrow ${(sig.prob_up * 100).toFixed(1)}%`}
            rightLabel={`Down ${((1 - sig.prob_up) * 100).toFixed(1)}%`}
          />
          <Muted style={{ marginBottom: 10 }}>{sig.explanation}</Muted>
          <LineChart series={[{ points: sig.history, color: C.accent }]} height={120} />
          <Muted style={{ fontSize: 12, marginTop: 4 }}>Last 6 months · data through {sig.date}</Muted>
          <View style={{ marginTop: 12 }}>
            <Button title="+ Add to watchlist" kind="secondary" onPress={addWatch} small />
          </View>
        </Card>
      )}

      {sig && <NewsCard symbol={sig.symbol} />}

      {sig && !bt && (
        <Card>
          <Title>How would this have done?</Title>
          <Muted style={{ marginBottom: 10 }}>
            Replays the strategy on ~10 years of history. The model only sees past data at each step, and fees are included.
          </Muted>
          {btLoading ? <Loading label="Running backtest (up to a minute)…" /> : <Button title="Run backtest" onPress={runBacktest} />}
        </Card>
      )}

      {bt && <BacktestCard bt={bt} />}

      <Muted style={{ fontSize: 12, textAlign: 'center', marginTop: 8 }}>
        Educational project, not financial advice. Daily price moves are very hard to predict.
      </Muted>
    </ScrollView>
  );
}

export function BacktestCard({ bt }) {
  const st = bt.strategy;
  const bh = bt.buy_and_hold;
  const rows = [
    ['Total return', pct(st.total_return, 0), pct(bh.total_return, 0)],
    ['Yearly (CAGR)', pct(st.cagr), pct(bh.cagr)],
    ['Worst drop', pct(st.max_drawdown, 0), pct(bh.max_drawdown, 0)],
    ['Sharpe', st.sharpe.toFixed(2), bh.sharpe.toFixed(2)],
  ];
  return (
    <Card>
      <Title>Backtest {bt.start} → {bt.end}</Title>
      <LineChart
        log
        series={[
          { points: bt.benchmark, color: C.muted, width: 1.5 },
          { points: bt.equity, color: C.accent },
        ]}
      />
      <Row style={{ marginVertical: 8, gap: 16 }}>
        <Text style={{ color: C.accent, fontWeight: '700' }}>━ Strategy</Text>
        <Text style={{ color: C.muted, fontWeight: '700' }}>━ Buy & hold</Text>
      </Row>
      <Row style={{ borderBottomWidth: 1, borderColor: C.border, paddingVertical: 6 }}>
        <Muted style={{ flex: 1.3 }}> </Muted>
        <Muted style={{ flex: 1, textAlign: 'right' }}>Strategy</Muted>
        <Muted style={{ flex: 1, textAlign: 'right' }}>Buy & hold</Muted>
      </Row>
      {rows.map(([label, a, b]) => (
        <Row key={label} style={{ paddingVertical: 6 }}>
          <Text style={{ flex: 1.3, color: C.text }}>{label}</Text>
          <Text style={{ flex: 1, color: C.text, textAlign: 'right', fontWeight: '700' }}>{a}</Text>
          <Text style={{ flex: 1, color: C.text, textAlign: 'right' }}>{b}</Text>
        </Row>
      ))}
      <Row style={{ flexWrap: 'wrap', marginTop: 8 }}>
        <Stat label="Trades" value={st.trades} />
        <Stat label="Win rate" value={pct(st.win_rate, 0).replace('+', '')} />
        <Stat label="Time in market" value={pct(st.exposure, 0).replace('+', '')} />
        <Stat label="Direction accuracy" value={pct(bt.classification.accuracy).replace('+', '')} />
      </Row>
    </Card>
  );
}
