import React, { useCallback, useEffect, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, Text, View } from 'react-native';
import { api } from '../api';
import { Button, C, Card, ErrorBox, Input, Loading, Muted, ProbBar, Row, Stat, Title, odds, pct, s } from '../ui';

export default function NBAScreen() {
  const [today, setToday] = useState(null);
  const [info, setInfo] = useState(null);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [open, setOpen] = useState(null);
  const [home, setHome] = useState('');
  const [away, setAway] = useState('');
  const [custom, setCustom] = useState(null);
  const [customErr, setCustomErr] = useState(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setToday(await api.nbaToday());
      setInfo(await api.nbaInfo());
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const predict = async () => {
    setCustomErr(null);
    setCustom(null);
    try {
      setCustom(await api.nbaPredict(home.trim(), away.trim()));
    } catch (e) {
      setCustomErr(e);
    }
  };

  const ev = info && info.evaluation && info.evaluation.model;

  return (
    <ScrollView
      contentContainerStyle={s.screen}
      keyboardShouldPersistTaps="handled"
      refreshControl={
        <RefreshControl refreshing={refreshing} tintColor={C.accent}
          onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />
      }
    >
      <Text style={s.h1}>NBA</Text>
      <Muted style={{ marginBottom: 12 }}>Win probabilities from Elo ratings, rest days, and recent form</Muted>
      <ErrorBox error={error} />
      {!today && !error && <Loading label="Loading seasons of games (first time takes a few minutes)…" />}

      {today && (
        <>
          <Title>Today's games</Title>
          {today.games.length === 0 && <Card><Muted>No games today.</Muted></Card>}
          {today.games.map((g) => (
            <Pressable key={g.game_id} onPress={() => setOpen(open === g.game_id ? null : g.game_id)}>
              <GameCard g={g} expanded={open === g.game_id} />
            </Pressable>
          ))}
        </>
      )}

      <Card>
        <Title>Any matchup</Title>
        <Row>
          <Input value={away} onChangeText={setAway} placeholder="Away (BOS)" autoCapitalize="characters"
            maxLength={3} style={{ flex: 1, marginRight: 6 }} />
          <Text style={{ color: C.muted, marginHorizontal: 4 }}>@</Text>
          <Input value={home} onChangeText={setHome} placeholder="Home (LAL)" autoCapitalize="characters"
            maxLength={3} style={{ flex: 1, marginLeft: 6, marginRight: 8 }} />
          <Button title="Go" onPress={predict} />
        </Row>
        <ErrorBox error={customErr} />
        {custom && <View style={{ marginTop: 10 }}><Matchup g={custom} /></View>}
      </Card>

      {ev && (
        <Card>
          <Title>How accurate is it?</Title>
          <Muted style={{ marginBottom: 6 }}>
            Tested on the {info.evaluation.test_season} season, which the model never trained on ({info.evaluation.test_games} games).
          </Muted>
          <Row style={{ flexWrap: 'wrap' }}>
            <Stat label="Model accuracy" value={pct(ev.accuracy).replace('+', '')} color={C.accent} />
            <Stat label="Elo alone" value={pct(info.evaluation.elo_only.accuracy).replace('+', '')} />
            <Stat label="Always pick home" value={pct(info.evaluation.home_win_rate).replace('+', '')} />
          </Row>
          <Muted style={{ fontSize: 12 }}>Data through {info.trained_through}</Muted>
        </Card>
      )}

      {info && info.ratings && (
        <Card>
          <Title>Power rankings (Elo)</Title>
          {info.ratings.slice(0, 30).map((r, i) => (
            <Row key={r.team} style={{ paddingVertical: 3 }}>
              <Muted style={{ width: 28 }}>{i + 1}</Muted>
              <Text style={{ color: C.text, fontWeight: '700', flex: 1 }}>{r.team}</Text>
              <Text style={{ color: C.text, width: 64, textAlign: 'right' }}>{r.elo.toFixed(0)}</Text>
              <Text style={{ color: r.last10_margin >= 0 ? C.up : C.down, width: 64, textAlign: 'right' }}>
                {r.last10_margin >= 0 ? '+' : ''}{r.last10_margin}
              </Text>
            </Row>
          ))}
          <Muted style={{ fontSize: 12, marginTop: 4 }}>Right column: average point margin over the last 10 games</Muted>
        </Card>
      )}

      <Muted style={{ fontSize: 12, textAlign: 'center' }}>
        For analysis only. Sportsbooks build a margin into every line, so most bets lose money over time. If you bet,
        be 21+ where it's legal, and only risk what you can afford to lose.
      </Muted>
    </ScrollView>
  );
}

export function Matchup({ g }) {
  return (
    <>
      <Row style={{ justifyContent: 'space-between' }}>
        <Text style={{ color: C.text, fontWeight: '800', fontSize: 17 }}>{g.away}</Text>
        <Muted>@</Muted>
        <Text style={{ color: C.text, fontWeight: '800', fontSize: 17 }}>{g.home}</Text>
      </Row>
      <ProbBar
        p={g.away_win_prob}
        leftColor={C.warn}
        rightColor={C.accent}
        leftLabel={`${(g.away_win_prob * 100).toFixed(1)}% · fair ${odds(g.away_fair_odds)}`}
        rightLabel={`${(g.home_win_prob * 100).toFixed(1)}% · fair ${odds(g.home_fair_odds)}`}
      />
    </>
  );
}

export function GameCard({ g, expanded }) {
  const [line, setLine] = useState('');
  const [side, setSide] = useState('home');
  const [result, setResult] = useState(null);
  const [err, setErr] = useState(null);

  if (g.error) {
    return (
      <Card>
        <Text style={{ color: C.text, fontWeight: '700' }}>{g.away} @ {g.home}</Text>
        <Muted>{g.error}</Muted>
      </Card>
    );
  }

  const check = async () => {
    setErr(null);
    setResult(null);
    try {
      const p = side === 'home' ? g.home_win_prob : g.away_win_prob;
      setResult(await api.nbaLine(p, parseFloat(line)));
    } catch (e) {
      setErr(e);
    }
  };

  return (
    <Card>
      <Muted style={{ fontSize: 12, marginBottom: 4 }}>{g.status}</Muted>
      <Matchup g={g} />
      {expanded ? (
        <View style={{ marginTop: 8 }}>
          <Muted style={{ marginBottom: 6 }}>Check a sportsbook line against the model:</Muted>
          <Row style={{ marginBottom: 8, gap: 8 }}>
            {['away', 'home'].map((k) => (
              <View key={k} style={{ flex: 1 }}>
                <Button small kind={side === k ? 'primary' : 'secondary'} title={g[k]} onPress={() => setSide(k)} />
              </View>
            ))}
          </Row>
          <Row>
            <Input value={line} onChangeText={setLine} placeholder="Odds, e.g. -150 or +130"
              keyboardType="numbers-and-punctuation" style={{ flex: 1, marginRight: 8 }} />
            <Button title="Check" onPress={check} />
          </Row>
          <ErrorBox error={err} />
          {result && (
            <View style={{ marginTop: 8 }}>
              <Text style={{ color: result.value ? C.up : C.down, fontWeight: '800', fontSize: 16 }}>
                {result.value ? 'Model sees value' : 'No value'}
              </Text>
              <Muted>
                Book implies {(result.implied_prob * 100).toFixed(1)}%, model says {(result.model_prob * 100).toFixed(1)}%.
                {' '}Expected profit per $100: {result.ev_per_100 >= 0 ? '+' : ''}${result.ev_per_100.toFixed(2)}
              </Muted>
            </View>
          )}
        </View>
      ) : (
        <Muted style={{ fontSize: 12 }}>Tap to compare with a sportsbook line</Muted>
      )}
    </Card>
  );
}
