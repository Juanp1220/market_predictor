import React, { useEffect, useState } from 'react';
import { Linking, Pressable, Text, View } from 'react-native';
import { api } from './api';
import { C, Card, Loading, Muted, Row, Title } from './ui';

const TONE = {
  positive: { color: C.up, label: 'Positive' },
  negative: { color: C.down, label: 'Negative' },
  neutral: { color: C.muted, label: 'Neutral' },
};

const MOOD = {
  positive: 'Mostly positive',
  negative: 'Mostly negative',
  mixed: 'Mixed',
};

export function timeAgo(iso) {
  if (!iso) return '';
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (Number.isNaN(mins)) return '';
  if (mins < 60) return `${Math.max(mins, 1)}m ago`;
  if (mins < 60 * 24) return `${Math.round(mins / 60)}h ago`;
  return `${Math.round(mins / 1440)}d ago`;
}

/** Latest headlines for one ticker, each tagged positive / negative / neutral. */
export default function NewsCard({ symbol }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let live = true;
    setData(null);
    setError(null);
    api.news(symbol).then((d) => live && setData(d)).catch((e) => live && setError(e));
    return () => { live = false; };
  }, [symbol]);

  if (error) return null; // news is a bonus; don't clutter the screen with an error
  return (
    <Card>
      <Row style={{ justifyContent: 'space-between', marginBottom: 8 }}>
        <Text style={{ color: C.text, fontSize: 17, fontWeight: '700' }}>Latest news</Text>
        {data && MOOD[data.mood] && (
          <Muted style={{ fontSize: 12 }}>
            {MOOD[data.mood]} · {data.counts.positive} up, {data.counts.negative} down
          </Muted>
        )}
      </Row>
      {!data && <Loading label="Loading headlines…" />}
      {data && data.items.length === 0 && <Muted>No recent headlines.</Muted>}
      {data && data.items.slice(0, 5).map((n, i) => (
        <Pressable
          key={n.title}
          disabled={!n.url}
          onPress={() => Linking.openURL(n.url)}
          style={({ pressed }) => ({
            flexDirection: 'row', paddingVertical: 10, opacity: pressed ? 0.6 : 1,
            borderTopWidth: i ? 1 : 0, borderColor: C.border,
          })}
        >
          <View style={{ width: 8, height: 8, borderRadius: 4, marginTop: 6, marginRight: 10,
            backgroundColor: TONE[n.sentiment].color }} />
          <View style={{ flex: 1 }}>
            <Text style={{ color: C.text, fontSize: 15, lineHeight: 20 }} numberOfLines={2}>{n.title}</Text>
            <Muted style={{ fontSize: 12, marginTop: 2 }}>
              {[n.publisher, timeAgo(n.published), TONE[n.sentiment].label].filter(Boolean).join(' · ')}
            </Muted>
          </View>
        </Pressable>
      ))}
      {data && data.items.length > 0 && (
        <Muted style={{ fontSize: 11, marginTop: 6 }}>Tone is from a simple word scan of each headline. Tap to read.</Muted>
      )}
    </Card>
  );
}
