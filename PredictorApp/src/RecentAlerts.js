import React, { useEffect, useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { api } from './api';
import { timeAgo } from './NewsCard';
import { C, Card, Muted, Row } from './ui';

const KEY = 'alertsDismissedId';

/** Alerts you haven't dismissed yet. Shows nothing when there are none. */
export default function RecentAlerts({ reloadKey }) {
  const [events, setEvents] = useState([]);

  useEffect(() => {
    (async () => {
      try {
        const since = parseInt((await AsyncStorage.getItem(KEY)) || '0', 10);
        setEvents((await api.alerts(since)).events.slice(0, 3));
      } catch (e) {
        setEvents([]);
      }
    })();
  }, [reloadKey]);

  if (!events.length) return null;

  const dismiss = async () => {
    await AsyncStorage.setItem(KEY, String(Math.max(...events.map((e) => e.id))));
    setEvents([]);
  };

  return (
    <Card style={{ borderColor: C.accent }}>
      <Row style={{ justifyContent: 'space-between', marginBottom: 4 }}>
        <Row>
          <Ionicons name="notifications" size={16} color={C.accent} />
          <Text style={{ color: C.text, fontWeight: '700', fontSize: 16, marginLeft: 6 }}>Recent alerts</Text>
        </Row>
        <Pressable onPress={dismiss} hitSlop={10}>
          <Text style={{ color: C.accent, fontWeight: '600' }}>Dismiss</Text>
        </Pressable>
      </Row>
      {events.map((e) => (
        <View key={e.id} style={{ paddingTop: 8 }}>
          <Text style={{ color: C.text, fontWeight: '600' }}>{e.title}</Text>
          <Muted style={{ fontSize: 12 }}>{timeAgo(e.time)}</Muted>
        </View>
      ))}
    </Card>
  );
}
