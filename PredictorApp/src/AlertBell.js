import React, { useState } from 'react';
import { Alert, Pressable } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from './api';
import { ensurePermission, getMovePct } from './notify';
import { C } from './ui';

/** Bell next to a ticker: tap to turn alerts on or off for it. */
export default function AlertBell({ symbol, rules, onRules }) {
  const [busy, setBusy] = useState(false);
  const on = !!(rules && rules[symbol]);

  const toggle = async () => {
    setBusy(true);
    try {
      if (on) {
        onRules((await api.removeAlert(symbol)).rules);
      } else {
        const allowed = await ensurePermission();
        const move = await getMovePct();
        onRules((await api.setAlert(symbol, move)).rules);
        Alert.alert(
          `Alerts on for ${symbol}`,
          `You'll be alerted when it moves ${move}% or more in a day, or the model's signal changes.` +
            (allowed ? '' : '\n\nNotifications are turned off for Expo Go on your phone, so alerts will only show inside the app. ' +
              'You can turn them on in your phone\'s Settings.'),
        );
      }
    } catch (e) {
      Alert.alert('Error', e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Pressable onPress={toggle} disabled={busy} hitSlop={12} style={{ padding: 4, opacity: busy ? 0.4 : 1 }}>
      <Ionicons name={on ? 'notifications' : 'notifications-outline'} size={20} color={on ? C.accent : C.muted} />
    </Pressable>
  );
}
