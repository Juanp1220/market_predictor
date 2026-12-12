import React from 'react';
import {
  ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View, useWindowDimensions,
} from 'react-native';
import Svg, { Line, Path } from 'react-native-svg';

export const C = {
  bg: '#0b0f17',
  card: '#151b26',
  border: '#232b3a',
  text: '#e8ecf3',
  muted: '#8b95a7',
  accent: '#4c8dff',
  up: '#22c55e',
  down: '#ef4444',
  warn: '#f59e0b',
};

export const pct = (v, digits = 1) =>
  v == null || Number.isNaN(v) ? '–' : `${v >= 0 ? '+' : ''}${(v * 100).toFixed(digits)}%`;

export const money = (v) =>
  v == null ? '–' : `$${Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const odds = (o) => (o > 0 ? `+${o}` : `${o}`);

export const recColor = (r) => (r === 'BUY' ? C.up : r === 'SELL' ? C.down : C.warn);

export function Card({ children, style }) {
  return <View style={[s.card, style]}>{children}</View>;
}

export function Title({ children }) {
  return <Text style={s.title}>{children}</Text>;
}

export function Muted({ children, style }) {
  return <Text style={[s.muted, style]}>{children}</Text>;
}

export function Button({ title, onPress, kind = 'primary', disabled, small }) {
  const bg = kind === 'primary' ? C.accent : kind === 'danger' ? C.down : kind === 'success' ? C.up : C.border;
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      style={({ pressed }) => [s.btn, small && s.btnSmall, { backgroundColor: bg, opacity: disabled ? 0.4 : pressed ? 0.75 : 1 }]}
    >
      <Text style={[s.btnText, small && { fontSize: 13 }]}>{title}</Text>
    </Pressable>
  );
}

export function Input(props) {
  return <TextInput placeholderTextColor={C.muted} autoCorrect={false} {...props} style={[s.input, props.style]} />;
}

export function Loading({ label = 'Loading…' }) {
  return (
    <View style={s.center}>
      <ActivityIndicator color={C.accent} />
      <Muted style={{ marginTop: 8 }}>{label}</Muted>
    </View>
  );
}

export function ErrorBox({ error }) {
  if (!error) return null;
  return (
    <View style={s.error}>
      <Text style={{ color: '#fecaca' }}>{String(error.message || error)}</Text>
    </View>
  );
}

export function Stat({ label, value, color }) {
  return (
    <View style={{ flex: 1, minWidth: 90, marginVertical: 6 }}>
      <Muted style={{ fontSize: 12 }}>{label}</Muted>
      <Text style={{ color: color || C.text, fontSize: 18, fontWeight: '700', marginTop: 2 }}>{value}</Text>
    </View>
  );
}

export function Row({ children, style }) {
  return <View style={[{ flexDirection: 'row', alignItems: 'center' }, style]}>{children}</View>;
}

/** Line chart. series = [{ points: [{value}], color }]. */
export function LineChart({ series, height = 160, log = false }) {
  const { width: screenW } = useWindowDimensions();
  const width = screenW - 64;
  const tf = (v) => (log ? Math.log(Math.max(v, 1e-9)) : v);
  const all = series.flatMap((sr) => sr.points.map((p) => tf(p.value)));
  if (all.length < 2) return null;
  const min = Math.min(...all);
  const max = Math.max(...all);
  const span = max - min || 1;
  const pad = 6;
  const path = (pts) =>
    pts
      .map((p, i) => {
        const x = pad + (i / (pts.length - 1)) * (width - 2 * pad);
        const y = pad + (1 - (tf(p.value) - min) / span) * (height - 2 * pad);
        return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  return (
    <Svg width={width} height={height}>
      <Line x1={0} y1={height - 1} x2={width} y2={height - 1} stroke={C.border} strokeWidth={1} />
      {series.map((sr, i) => (
        <Path key={i} d={path(sr.points)} stroke={sr.color} strokeWidth={sr.width || 2} fill="none" />
      ))}
    </Svg>
  );
}

/** Horizontal probability bar, e.g. 62% green / 38% red. */
export function ProbBar({ p, leftLabel, rightLabel, leftColor = C.up, rightColor = C.down }) {
  return (
    <View style={{ marginVertical: 8 }}>
      <View style={{ flexDirection: 'row', height: 10, borderRadius: 5, overflow: 'hidden' }}>
        <View style={{ flex: p, backgroundColor: leftColor }} />
        <View style={{ flex: 1 - p, backgroundColor: rightColor }} />
      </View>
      <Row style={{ justifyContent: 'space-between', marginTop: 4 }}>
        <Muted>{leftLabel}</Muted>
        <Muted>{rightLabel}</Muted>
      </Row>
    </View>
  );
}

export const s = StyleSheet.create({
  card: { backgroundColor: C.card, borderRadius: 14, padding: 16, marginBottom: 12, borderWidth: 1, borderColor: C.border },
  title: { color: C.text, fontSize: 17, fontWeight: '700', marginBottom: 8 },
  muted: { color: C.muted, fontSize: 14 },
  btn: { paddingVertical: 12, paddingHorizontal: 16, borderRadius: 10, alignItems: 'center', marginVertical: 4 },
  btnSmall: { paddingVertical: 7, paddingHorizontal: 12 },
  btnText: { color: 'white', fontWeight: '700', fontSize: 15 },
  input: { backgroundColor: C.bg, color: C.text, borderRadius: 10, borderWidth: 1, borderColor: C.border, paddingHorizontal: 12, paddingVertical: 10, fontSize: 16 },
  center: { alignItems: 'center', justifyContent: 'center', padding: 24 },
  error: { backgroundColor: '#3b1219', borderRadius: 10, padding: 12, marginBottom: 12, borderWidth: 1, borderColor: '#7f1d1d' },
  screen: { padding: 16, paddingBottom: 40 },
  h1: { color: C.text, fontSize: 26, fontWeight: '800', marginBottom: 4 },
});
