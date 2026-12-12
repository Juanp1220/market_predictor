import React, { useEffect, useState } from 'react';
import { AppState, Pressable, Text, View } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { loadServerUrl } from './src/api';
import { pollAlerts } from './src/notify';
import { C, Loading } from './src/ui';
import PredictScreen from './src/screens/PredictScreen';
import WatchlistScreen from './src/screens/WatchlistScreen';
import PortfolioScreen from './src/screens/PortfolioScreen';
import SportsScreen from './src/screens/SportsScreen';
import SettingsScreen from './src/screens/SettingsScreen';

const TABS = [
  { key: 'predict', label: 'Predict', icon: 'analytics' },
  { key: 'watch', label: 'Watchlist', icon: 'list' },
  { key: 'portfolio', label: 'Portfolio', icon: 'pie-chart' },
  { key: 'sports', label: 'Sports', icon: 'trophy' },
  { key: 'settings', label: 'Settings', icon: 'settings' },
];

export default function App() {
  const [ready, setReady] = useState(false);
  const [tab, setTab] = useState('predict');
  const [symbol, setSymbol] = useState(null);

  useEffect(() => {
    loadServerUrl().then((url) => {
      if (!url) setTab('settings'); // first launch: ask for the server address
      setReady(true);
    });
  }, []);

  // Check for new alerts every minute while the app is open, and when it comes back to the front.
  useEffect(() => {
    if (!ready) return undefined;
    const check = () => pollAlerts().catch(() => {});
    check();
    const timer = setInterval(() => AppState.currentState === 'active' && check(), 60000);
    const sub = AppState.addEventListener('change', (st) => st === 'active' && check());
    return () => { clearInterval(timer); sub.remove(); };
  }, [ready]);

  const openSymbol = (sym) => {
    setSymbol(sym);
    setTab('predict');
  };

  let screen;
  if (!ready) screen = <Loading />;
  else if (tab === 'predict') screen = <PredictScreen key={symbol || 'blank'} symbol={symbol} />;
  else if (tab === 'watch') screen = <WatchlistScreen onOpen={openSymbol} />;
  else if (tab === 'portfolio') screen = <PortfolioScreen onOpen={openSymbol} />;
  else if (tab === 'sports') screen = <SportsScreen />;
  else screen = <SettingsScreen onSaved={() => setTab('watch')} />;

  return (
    <SafeAreaProvider>
      <SafeAreaView style={{ flex: 1, backgroundColor: C.bg }} edges={['top', 'bottom']}>
        <StatusBar style="light" />
        <View style={{ flex: 1 }}>{screen}</View>
        <View style={{ flexDirection: 'row', borderTopWidth: 1, borderColor: C.border, backgroundColor: C.card }}>
          {TABS.map((t) => {
            const active = tab === t.key;
            return (
              <Pressable key={t.key} onPress={() => setTab(t.key)} style={{ flex: 1, alignItems: 'center', paddingVertical: 8 }}>
                <Ionicons name={active ? t.icon : `${t.icon}-outline`} size={22} color={active ? C.accent : C.muted} />
                <Text style={{ color: active ? C.accent : C.muted, fontSize: 11, marginTop: 2 }}>{t.label}</Text>
              </Pressable>
            );
          })}
        </View>
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
