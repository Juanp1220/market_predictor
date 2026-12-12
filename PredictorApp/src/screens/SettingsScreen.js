import React, { useEffect, useState } from 'react';
import { ScrollView, Text } from 'react-native';
import { api, getServerUrl, saveServerUrl } from '../api';
import { ensurePermission, getMovePct, setMovePct } from '../notify';
import { Button, C, Card, Input, Muted, Row, Title, s } from '../ui';

export default function SettingsScreen({ onSaved }) {
  const [url, setUrl] = useState(getServerUrl());
  const [status, setStatus] = useState(null);
  const [move, setMove] = useState('3');
  const [alertMsg, setAlertMsg] = useState(null);

  useEffect(() => {
    getMovePct().then((v) => setMove(String(v)));
  }, []);

  const test = async () => {
    setStatus({ msg: 'Connecting…', color: C.muted });
    try {
      await saveServerUrl(url);
      setUrl(getServerUrl());
      await api.health();
      setStatus({ msg: 'Connected!', color: C.up });
      onSaved && onSaved();
    } catch (e) {
      setStatus({ msg: e.message, color: C.down });
    }
  };

  const saveAlerts = async () => {
    const v = parseFloat(move);
    if (!(v >= 0.5 && v <= 50)) {
      setAlertMsg({ msg: 'Pick a number between 0.5 and 50', color: C.down });
      return;
    }
    await setMovePct(v);
    try {
      // Apply the new size to every stock that already has alerts on.
      const rules = await api.alertRules();
      for (const sym of Object.keys(rules)) await api.setAlert(sym, v);
      const allowed = await ensurePermission();
      setAlertMsg({
        msg: allowed ? 'Saved.' : 'Saved. Notifications are off for Expo Go in your phone settings, so alerts only show in the app.',
        color: allowed ? C.up : C.warn,
      });
    } catch (e) {
      setAlertMsg({ msg: e.message, color: C.down });
    }
  };

  return (
    <ScrollView contentContainerStyle={s.screen} keyboardShouldPersistTaps="handled">
      <Text style={s.h1}>Settings</Text>
      <Card>
        <Title>Server address</Title>
        <Muted style={{ marginBottom: 10 }}>
          Start the server on your computer with "python -m server" and type the address it prints,
          e.g. http://192.168.1.25:8000. Your phone must be on the same Wi-Fi.
        </Muted>
        <Input value={url} onChangeText={setUrl} placeholder="http://192.168.x.x:8000"
          autoCapitalize="none" keyboardType="url" />
        <Button title="Save & test connection" onPress={test} />
        {status && <Text style={{ color: status.color, marginTop: 8 }}>{status.msg}</Text>}
      </Card>
      <Card>
        <Title>Alerts</Title>
        <Muted style={{ marginBottom: 10 }}>
          Tap the bell next to any stock on your Watchlist or Portfolio. You'll get an alert when it moves this much
          in a day, or when the model's signal changes.
        </Muted>
        <Row>
          <Input value={move} onChangeText={setMove} keyboardType="decimal-pad" style={{ width: 80, marginRight: 8 }} />
          <Muted style={{ flex: 1 }}>% move in a day</Muted>
          <Button title="Save" onPress={saveAlerts} small />
        </Row>
        {alertMsg && <Text style={{ color: alertMsg.color, marginTop: 8 }}>{alertMsg.msg}</Text>}
        <Muted style={{ fontSize: 12, marginTop: 8 }}>
          The server checks every 10 minutes while it's running. Notifications show while the app is open; anything
          you missed appears on the Watchlist when you come back.
        </Muted>
      </Card>
      <Card>
        <Title>About</Title>
        <Muted>
          Market Predictor: machine-learning signals for stocks and crypto, news, alerts, a portfolio tracker, and win
          chances for 25+ sports leagues. Built as a portfolio project. Not financial or betting advice.
        </Muted>
      </Card>
    </ScrollView>
  );
}
