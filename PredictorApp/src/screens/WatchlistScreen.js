import React, { useCallback, useEffect, useState } from 'react';
import { Alert, Pressable, RefreshControl, ScrollView, Text, View } from 'react-native';
import { api, resolveSymbol } from '../api';
import SymbolInput from '../SymbolInput';
import AlertBell from '../AlertBell';
import RecentAlerts from '../RecentAlerts';
import { Button, C, Card, ErrorBox, Input, Loading, Muted, Row, money, pct, recColor, s } from '../ui';

export default function WatchlistScreen({ onOpen }) {
  const [items, setItems] = useState(null);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [newSym, setNewSym] = useState('');
  const [adding, setAdding] = useState(false);
  const [rules, setRules] = useState({});
  const [reloadKey, setReloadKey] = useState(0);

  const load = useCallback(async () => {
    setError(null);
    try {
      setItems((await api.watchlist()).items);
      setRules(await api.alertRules());
      setReloadKey((k) => k + 1);
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const refresh = async () => {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  };

  const add = async (text = newSym) => {
    if (!text.trim()) return;
    setAdding(true);
    try {
      const t = await resolveSymbol(text);
      await api.addWatch(t);
      setNewSym('');
      await load();
    } catch (e) {
      Alert.alert('Could not add', e.message);
    } finally {
      setAdding(false);
    }
  };

  const remove = (sym) =>
    Alert.alert('Remove', `Remove ${sym} from your watchlist?`, [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Remove',
        style: 'destructive',
        onPress: async () => {
          try {
            await api.removeWatch(sym);
            setItems((cur) => cur.filter((i) => i.symbol !== sym));
          } catch (e) {
            Alert.alert('Error', e.message);
          }
        },
      },
    ]);

  return (
    <ScrollView
      contentContainerStyle={s.screen}
      keyboardShouldPersistTaps="handled"
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={refresh} tintColor={C.accent} />}
    >
      <Text style={s.h1}>Watchlist</Text>
      <Muted style={{ marginBottom: 12 }}>Tap for details · bell for alerts · hold to remove</Muted>
      <Row style={{ marginBottom: 12, alignItems: 'flex-start' }}>
        <SymbolInput
          value={newSym}
          onChangeText={setNewSym}
          onPick={(t) => add(t)}
          placeholder="Add a company or ticker (e.g. Tesla)"
          onSubmitEditing={() => add()}
          style={{ flex: 1, marginRight: 8 }}
        />
        <Button title={adding ? '…' : 'Add'} onPress={() => add()} disabled={adding} />
      </Row>
      <ErrorBox error={error} />
      <RecentAlerts reloadKey={reloadKey} />
      {!items && !error && <Loading label="Getting signals (first load can take a minute)…" />}
      {items &&
        items.map((it) => (
          <Pressable key={it.symbol} onPress={() => onOpen(it.symbol)} onLongPress={() => remove(it.symbol)}>
            <Card style={{ paddingVertical: 12 }}>
              {it.error ? (
                <Row style={{ justifyContent: 'space-between' }}>
                  <Text style={{ color: C.text, fontWeight: '700', fontSize: 17 }}>{it.symbol}</Text>
                  <Muted style={{ flex: 1, textAlign: 'right', marginLeft: 12 }} numberOfLines={2}>{it.error}</Muted>
                </Row>
              ) : (
                <Row style={{ justifyContent: 'space-between' }}>
                  <View>
                    <Text style={{ color: C.text, fontWeight: '700', fontSize: 17 }}>{it.symbol}</Text>
                    <Muted>
                      {money(it.price)}{'  '}
                      <Text style={{ color: it.change_1d >= 0 ? C.up : C.down }}>{pct(it.change_1d)}</Text>
                    </Muted>
                  </View>
                  <Row>
                    <View style={{ alignItems: 'flex-end', marginRight: 14 }}>
                      <Text style={{ color: recColor(it.recommendation), fontWeight: '900', fontSize: 17 }}>
                        {it.recommendation}
                      </Text>
                      <Muted style={{ fontSize: 12 }}>{(it.prob_up * 100).toFixed(0)}% up</Muted>
                    </View>
                    <AlertBell symbol={it.symbol} rules={rules} onRules={setRules} />
                  </Row>
                </Row>
              )}
            </Card>
          </Pressable>
        ))}
    </ScrollView>
  );
}
