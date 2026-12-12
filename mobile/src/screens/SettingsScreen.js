import React, { useState } from 'react';
import { ScrollView, Text } from 'react-native';
import { api, getServerUrl, saveServerUrl } from '../api';
import { Button, C, Card, Input, Muted, Title, s } from '../ui';

export default function SettingsScreen({ onSaved }) {
  const [url, setUrl] = useState(getServerUrl());
  const [status, setStatus] = useState(null);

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
        <Title>About</Title>
        <Muted>
          Market Predictor: machine-learning signals for stocks, crypto, and NBA games, plus a paper-trading
          account with fake money. Built as a portfolio project. Not financial or betting advice.
        </Muted>
      </Card>
    </ScrollView>
  );
}
