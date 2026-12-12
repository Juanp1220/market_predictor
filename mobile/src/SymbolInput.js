import React, { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, Text, View } from 'react-native';
import { api } from './api';
import { C, Input, Muted } from './ui';

/**
 * A text box that takes a company name or a ticker and suggests matches as you type.
 * onPick(symbol) runs when a suggestion is tapped.
 */
export default function SymbolInput({ value, onChangeText, onPick, onSubmitEditing, placeholder, style }) {
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [open, setOpen] = useState(false);
  const latest = useRef('');

  useEffect(() => {
    const q = value.trim();
    latest.current = q;
    if (!open || q.length < 2) {
      setResults([]);
      return undefined;
    }
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const r = (await api.search(q)).results;
        if (latest.current === q) setResults(r);
      } catch (e) {
        if (latest.current === q) setResults([]);
      } finally {
        if (latest.current === q) setSearching(false);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [value, open]);

  const pick = (r) => {
    setOpen(false);
    setResults([]);
    onChangeText(r.symbol);
    onPick && onPick(r.symbol);
  };

  return (
    <View style={style}>
      <View>
        <Input
          value={value}
          onChangeText={(t) => { setOpen(true); onChangeText(t); }}
          placeholder={placeholder || 'Company or ticker'}
          autoCapitalize="none"
          returnKeyType="search"
          onSubmitEditing={() => { setOpen(false); onSubmitEditing && onSubmitEditing(); }}
          onBlur={() => setTimeout(() => setOpen(false), 200)}
        />
        {searching && (
          <ActivityIndicator color={C.accent} size="small" style={{ position: 'absolute', right: 10, top: 13 }} />
        )}
      </View>
      {open && results.length > 0 && (
        <View style={{ backgroundColor: C.bg, borderWidth: 1, borderColor: C.border, borderRadius: 10, marginTop: 4 }}>
          {results.map((r, i) => (
            <Pressable
              key={r.symbol}
              onPress={() => pick(r)}
              style={({ pressed }) => ({
                paddingVertical: 9, paddingHorizontal: 12, opacity: pressed ? 0.6 : 1,
                borderTopWidth: i ? 1 : 0, borderColor: C.border,
              })}
            >
              <Text style={{ color: C.text, fontWeight: '700' }} numberOfLines={1}>
                {r.symbol}  <Text style={{ fontWeight: '400' }}>{r.name}</Text>
              </Text>
              <Muted style={{ fontSize: 12 }}>{[r.type, r.exchange].filter(Boolean).join(' · ')}</Muted>
            </Pressable>
          ))}
        </View>
      )}
    </View>
  );
}
