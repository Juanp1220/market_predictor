import React, { useCallback, useEffect, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../api';
import { Button, C, Card, ErrorBox, Input, Loading, Muted, ProbBar, Row, Stat, Title, odds, s } from '../ui';

const GAP = 12;

const styles = StyleSheet.create({
  tile: {
    height: 104, alignItems: 'center', justifyContent: 'center', backgroundColor: C.card,
    borderRadius: 14, borderWidth: 1, borderColor: C.border,
  },
  tileText: { color: C.text, fontWeight: '700', fontSize: 16, marginTop: 8 },
  listRow: {
    flexDirection: 'row', alignItems: 'center', backgroundColor: C.card, borderRadius: 14,
    borderWidth: 1, borderColor: C.border, paddingHorizontal: 16, height: 56,
  },
});

const pc = (v) => `${(v * 100).toFixed(1)}%`;

const when = (iso) => {
  if (!iso) return '';
  const d = new Date(iso);
  return d.toLocaleString([], { weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
};

/** The Sports tab: pick a sport, then a league, then see its games. */
export default function SportsScreen() {
  const [sports, setSports] = useState(null);
  const [error, setError] = useState(null);
  const [sport, setSport] = useState(null);
  const [league, setLeague] = useState(null);
  const { width } = useWindowDimensions();
  const tileW = Math.floor((width - 32 - GAP) / 2); // screen padding is 16 on each side

  const load = useCallback(async () => {
    setError(null);
    try {
      setSports((await api.sports()).sports);
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (league) {
    return (
      <LeagueView
        league={league}
        onBack={() => {
          setLeague(null);
          if (sport && sport.leagues.length === 1) setSport(null);
        }}
      />
    );
  }

  if (sport) {
    return (
      <ScrollView contentContainerStyle={s.screen}>
        <BackHeader title={sport.name} onBack={() => setSport(null)} />
        <View style={{ gap: GAP }}>
          {sport.leagues.map((lg) => (
            <Pressable key={lg.key} onPress={() => setLeague(lg)} style={({ pressed }) => ({ opacity: pressed ? 0.7 : 1 })}>
              <View style={styles.listRow}>
                <Text style={{ color: C.text, fontWeight: '700', fontSize: 17, flex: 1 }}>{lg.name}</Text>
                <Ionicons name="chevron-forward" size={20} color={C.muted} />
              </View>
            </Pressable>
          ))}
        </View>
      </ScrollView>
    );
  }

  return (
    <ScrollView contentContainerStyle={s.screen}>
      <Text style={s.h1}>Sports</Text>
      <Muted style={{ marginBottom: 12 }}>Pick a sport to see games, win chances, and rankings</Muted>
      <ErrorBox error={error} />
      {!sports && !error && <Loading />}
      {error && <Button title="Try again" onPress={load} />}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: GAP, marginBottom: 16 }}>
        {(sports || []).map((sp) => (
          <Pressable
            key={sp.key}
            style={({ pressed }) => ({ width: tileW, opacity: pressed ? 0.7 : 1 })}
            onPress={() => (sp.leagues.length === 1 ? (setSport(sp), setLeague(sp.leagues[0])) : setSport(sp))}
          >
            <View style={styles.tile}>
              <Ionicons name={sp.icon} size={30} color={C.accent} />
              <Text style={styles.tileText}>{sp.name}</Text>
            </View>
          </Pressable>
        ))}
      </View>
      <Muted style={{ fontSize: 12, textAlign: 'center', lineHeight: 17 }}>
        For analysis only. Sportsbooks build a margin into every line, so most bets lose money over time. If you bet,
        be 21+ where it's legal, and only risk what you can afford to lose.
      </Muted>
    </ScrollView>
  );
}

function BackHeader({ title, onBack }) {
  return (
    <Row style={{ marginBottom: 12 }}>
      <Pressable onPress={onBack} hitSlop={12} style={{ paddingRight: 10 }}>
        <Ionicons name="chevron-back" size={26} color={C.accent} />
      </Pressable>
      <Text style={[s.h1, { marginBottom: 0, flex: 1 }]} numberOfLines={1}>{title}</Text>
    </Row>
  );
}

function LeagueView({ league, onBack }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [open, setOpen] = useState(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await api.sportsLeague(league.key));
    } catch (e) {
      setError(e);
    }
  }, [league.key]);

  useEffect(() => {
    load();
  }, [load]);

  const duel = league.kind === 'duel';
  const word = duel ? 'player' : 'team';

  return (
    <ScrollView
      contentContainerStyle={s.screen}
      keyboardShouldPersistTaps="handled"
      refreshControl={
        <RefreshControl refreshing={refreshing} tintColor={C.accent}
          onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />
      }
    >
      <BackHeader title={league.name} onBack={onBack} />
      <ErrorBox error={error} />
      {error && <Button title="Try again" onPress={load} />}
      {!data && !error && (
        <Loading label={league.kind === 'field' ? 'Loading…' : 'Downloading past results (first time can take a minute)…'} />
      )}

      {data && data.kind === 'field' && <FieldEvents events={data.events} />}

      {data && data.kind !== 'field' && (
        <>
          <Muted style={{ marginBottom: 12 }}>
            Win chances from Elo ratings built on the last year or so of results
            {duel ? '' : ', with a home-field edge'}.
          </Muted>

          <Title>Upcoming {duel ? 'matches' : 'games'}</Title>
          {data.upcoming.length === 0 && <Card><Muted>Nothing scheduled in the next few days.</Muted></Card>}
          {data.upcoming.map((g) => (
            <Pressable key={g.id} onPress={() => setOpen(open === g.id ? null : g.id)}>
              <GameCard g={g} draws={data.draws} duel={duel} expanded={open === g.id} />
            </Pressable>
          ))}

          <MatchupPicker league={league} sides={data.sides} draws={data.draws} word={word} duel={duel} />

          {data.recent.length > 0 && (
            <Card>
              <Title>Recent results</Title>
              {data.recent.map((g) => (
                <Row key={g.id} style={{ paddingVertical: 4 }}>
                  <Text style={{ color: g.result === 'A' ? C.text : C.muted, flex: 1, fontWeight: g.result === 'A' ? '700' : '400' }}
                    numberOfLines={1}>{g.away_name}</Text>
                  <Text style={{ color: C.text, width: 70, textAlign: 'center' }}>
                    {g.home_score != null && g.away_score != null ? `${g.away_score} – ${g.home_score}` : duel ? 'def.' : '@'}
                  </Text>
                  <Text style={{ color: g.result === 'H' ? C.text : C.muted, flex: 1, textAlign: 'right', fontWeight: g.result === 'H' ? '700' : '400' }}
                    numberOfLines={1}>{g.home_name}</Text>
                </Row>
              ))}
              <Muted style={{ fontSize: 12, marginTop: 4 }}>Winner in bold</Muted>
            </Card>
          )}

          {data.evaluation && data.evaluation.accuracy != null && (
            <Card>
              <Title>How accurate is it?</Title>
              <Muted style={{ marginBottom: 6 }}>
                Each of the last {data.evaluation.test_games} {duel ? 'matches' : 'games'} was predicted before it was played.
              </Muted>
              <Row style={{ flexWrap: 'wrap' }}>
                <Stat label="Picked the winner" value={pc(data.evaluation.accuracy)} color={C.accent} />
                {!duel && <Stat label="Home team won" value={pc(data.evaluation.home_win_rate)} />}
                {data.draws && <Stat label="Draws" value={pc(data.evaluation.draw_rate)} />}
              </Row>
              <Muted style={{ fontSize: 12 }}>Results through {data.trained_through}</Muted>
            </Card>
          )}

          {data.rankings.length > 0 && (
            <Card>
              <Title>Power rankings</Title>
              {data.rankings.map((r, i) => (
                <Row key={r.team} style={{ paddingVertical: 3 }}>
                  <Muted style={{ width: 28 }}>{i + 1}</Muted>
                  <Text style={{ color: C.text, fontWeight: '700', flex: 1 }} numberOfLines={1}>{r.name}</Text>
                  <Muted style={{ width: 70, textAlign: 'right' }}>{r.record}</Muted>
                  <Text style={{ color: C.text, width: 54, textAlign: 'right' }}>{r.elo.toFixed(0)}</Text>
                </Row>
              ))}
              <Muted style={{ fontSize: 12, marginTop: 4 }}>
                Record this season ({data.draws ? 'W-L-D' : 'W-L'}) and Elo rating. 1500 is average.
              </Muted>
            </Card>
          )}
        </>
      )}
    </ScrollView>
  );
}

function Matchup({ g, draws }) {
  const ph = g.home_win_prob;
  const pd = g.draw_prob || 0;
  const pa = g.away_win_prob;
  return (
    <>
      <Row style={{ justifyContent: 'space-between' }}>
        <Text style={{ color: C.text, fontWeight: '800', fontSize: 16, flex: 1 }} numberOfLines={1}>{g.away_name}</Text>
        <Muted style={{ marginHorizontal: 6 }}>{g.neutral || g.duel ? 'vs' : '@'}</Muted>
        <Text style={{ color: C.text, fontWeight: '800', fontSize: 16, flex: 1, textAlign: 'right' }} numberOfLines={1}>
          {g.home_name}
        </Text>
      </Row>
      {draws ? (
        <View style={{ marginVertical: 8 }}>
          <View style={{ flexDirection: 'row', height: 10, borderRadius: 5, overflow: 'hidden' }}>
            <View style={{ flex: pa, backgroundColor: C.warn }} />
            <View style={{ flex: pd, backgroundColor: C.muted }} />
            <View style={{ flex: ph, backgroundColor: C.accent }} />
          </View>
          <Row style={{ justifyContent: 'space-between', marginTop: 4 }}>
            <Muted>{pc(pa)}</Muted>
            <Muted>Draw {pc(pd)}</Muted>
            <Muted>{pc(ph)}</Muted>
          </Row>
        </View>
      ) : (
        <ProbBar
          p={pa}
          leftColor={C.warn}
          rightColor={C.accent}
          leftLabel={`${pc(pa)} · fair ${odds(g.away_fair_odds)}`}
          rightLabel={`${pc(ph)} · fair ${odds(g.home_fair_odds)}`}
        />
      )}
    </>
  );
}

function GameCard({ g, draws, duel, expanded }) {
  const [line, setLine] = useState('');
  const [side, setSide] = useState('home');
  const [result, setResult] = useState(null);
  const [err, setErr] = useState(null);

  const header = (
    <Muted style={{ fontSize: 12, marginBottom: 4 }} numberOfLines={1}>
      {g.state === 'in' ? `LIVE · ${g.status}` : when(g.date)}{g.event && duel ? ` · ${g.event}` : ''}
    </Muted>
  );

  if (g.error) {
    return (
      <Card>
        {header}
        <Text style={{ color: C.text, fontWeight: '700' }}>{g.away_name} {duel ? 'vs' : '@'} {g.home_name}</Text>
        <Muted style={{ fontSize: 12 }}>{g.error}</Muted>
      </Card>
    );
  }

  const sides = draws ? ['away', 'draw', 'home'] : ['away', 'home'];
  const probOf = { home: g.home_win_prob, away: g.away_win_prob, draw: g.draw_prob };
  const label = { home: g.home_name, away: g.away_name, draw: 'Draw' };

  const check = async () => {
    setErr(null);
    setResult(null);
    try {
      setResult(await api.sportsLine(probOf[side], parseFloat(line)));
    } catch (e) {
      setErr(e);
    }
  };

  return (
    <Card>
      {header}
      <Matchup g={{ ...g, duel }} draws={draws} />
      {g.state === 'in' && <Muted style={{ fontSize: 12 }}>Chances shown are from before the start.</Muted>}
      {expanded ? (
        <View style={{ marginTop: 8 }}>
          <Muted style={{ marginBottom: 6 }}>Check a sportsbook line against the model:</Muted>
          <Row style={{ marginBottom: 8, gap: 8 }}>
            {sides.map((k) => (
              <View key={k} style={{ flex: 1 }}>
                <Button small kind={side === k ? 'primary' : 'secondary'} title={label[k]} onPress={() => setSide(k)} />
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
                Book implies {pc(result.implied_prob)}, model says {pc(result.model_prob)}.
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

function SidePicker({ label, sides, value, onChange }) {
  const [text, setText] = useState('');
  if (value) {
    return (
      <Pressable onPress={() => onChange(null)} style={{ marginBottom: 8 }}>
        <Row style={{ backgroundColor: C.bg, borderRadius: 10, borderWidth: 1, borderColor: C.accent, padding: 12 }}>
          <Muted style={{ width: 48 }}>{label}</Muted>
          <Text style={{ color: C.text, fontWeight: '700', flex: 1 }} numberOfLines={1}>{value.name}</Text>
          <Ionicons name="close-circle" size={18} color={C.muted} />
        </Row>
      </Pressable>
    );
  }
  const q = text.trim().toLowerCase();
  const matches = q
    ? sides.filter((x) => x.name.toLowerCase().includes(q) || x.key.toLowerCase().includes(q)).slice(0, 6)
    : [];
  return (
    <View style={{ marginBottom: 8 }}>
      <Input value={text} onChangeText={setText} placeholder={`${label}: type a name`} />
      {matches.map((x) => (
        <Pressable key={x.key} onPress={() => { onChange(x); setText(''); }}
          style={{ paddingVertical: 9, paddingHorizontal: 12, borderBottomWidth: 1, borderColor: C.border }}>
          <Text style={{ color: C.text }}>{x.name}</Text>
        </Pressable>
      ))}
      {q !== '' && matches.length === 0 && <Muted style={{ padding: 8 }}>No match</Muted>}
    </View>
  );
}

function MatchupPicker({ league, sides, draws, word, duel }) {
  const [a, setA] = useState(null);
  const [b, setB] = useState(null);
  const [neutral, setNeutral] = useState(false);
  const [res, setRes] = useState(null);
  const [err, setErr] = useState(null);

  const go = async () => {
    setErr(null);
    setRes(null);
    try {
      setRes(await api.sportsPredict(league.key, b.key, a.key, neutral));
    } catch (e) {
      setErr(e);
    }
  };

  return (
    <Card>
      <Title>Any matchup</Title>
      <SidePicker label={duel ? 'Player' : 'Away'} sides={sides} value={a} onChange={(x) => { setA(x); setRes(null); }} />
      <SidePicker label={duel ? 'Player' : 'Home'} sides={sides} value={b} onChange={(x) => { setB(x); setRes(null); }} />
      {!duel && (
        <Pressable onPress={() => setNeutral(!neutral)} style={{ marginBottom: 8 }}>
          <Row>
            <Ionicons name={neutral ? 'checkbox' : 'square-outline'} size={20} color={C.accent} />
            <Muted style={{ marginLeft: 8 }}>Neutral site (no home advantage)</Muted>
          </Row>
        </Pressable>
      )}
      <Button title="Predict" onPress={go} disabled={!a || !b} />
      <ErrorBox error={err} />
      {res && <View style={{ marginTop: 10 }}><Matchup g={{ ...res, duel }} draws={draws} /></View>}
      {sides.length === 0 && <Muted style={{ fontSize: 12 }}>No {word}s with results yet.</Muted>}
    </Card>
  );
}

function FieldEvents({ events }) {
  if (!events.length) return <Card><Muted>No events right now. Check back closer to the next one.</Muted></Card>;
  return events.map((ev) => (
    <Card key={ev.id}>
      <Title>{ev.name}</Title>
      <Muted style={{ marginBottom: 8 }}>
        {ev.state === 'pre' ? `Starts ${when(ev.date)}` : ev.status}{ev.session ? ` · ${ev.session}` : ''}
      </Muted>
      {ev.leaderboard.length === 0 && <Muted>Field not announced yet.</Muted>}
      {ev.leaderboard.map((r, i) => (
        <Row key={`${r.name}-${i}`} style={{ paddingVertical: 3 }}>
          <Muted style={{ width: 28 }}>{r.pos ?? i + 1}</Muted>
          <Text style={{ color: C.text, fontWeight: r.winner ? '800' : '600', flex: 1 }} numberOfLines={1}>{r.name}</Text>
          {r.score != null && <Text style={{ color: C.text }}>{String(r.score)}</Text>}
        </Row>
      ))}
      <Muted style={{ fontSize: 12, marginTop: 6 }}>
        {ev.state === 'pre' ? 'Leaderboard appears once it starts.' : 'Leaderboard from ESPN. No win chances for golf or racing yet.'}
      </Muted>
    </Card>
  ));
}
