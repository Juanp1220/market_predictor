import { Platform } from 'react-native';
import * as Notifications from 'expo-notifications';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { api } from './api';

// Show alerts as banners even while the app is open.
Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldShowAlert: true,
    shouldPlaySound: true,
    shouldSetBadge: false,
  }),
});

const SEEN_KEY = 'alertsSeenId';
const MOVE_KEY = 'alertMovePct';

export async function getMovePct() {
  const v = parseFloat(await AsyncStorage.getItem(MOVE_KEY));
  return v > 0 ? v : 3;
}

export async function setMovePct(v) {
  await AsyncStorage.setItem(MOVE_KEY, String(v));
}

/** Ask for permission to show notifications (only asks the phone once). */
export async function ensurePermission() {
  if (Platform.OS === 'android') {
    await Notifications.setNotificationChannelAsync('alerts', {
      name: 'Price and signal alerts',
      importance: Notifications.AndroidImportance.HIGH,
    });
  }
  const cur = await Notifications.getPermissionsAsync();
  if (cur.granted) return true;
  if (!cur.canAskAgain) return false;
  return (await Notifications.requestPermissionsAsync()).granted;
}

/**
 * Fetch alerts the server recorded since we last looked, and show each as a
 * phone notification. Returns the new alerts.
 */
export async function pollAlerts() {
  const raw = await AsyncStorage.getItem(SEEN_KEY);
  const seen = raw == null ? null : parseInt(raw, 10);
  const data = await api.alerts(seen || 0);
  if (seen == null) {
    // First run: start from now instead of replaying old alerts.
    await AsyncStorage.setItem(SEEN_KEY, String(data.latest_id));
    return [];
  }
  const fresh = data.events.filter((e) => e.id > seen);
  if (!fresh.length) return [];
  await AsyncStorage.setItem(SEEN_KEY, String(Math.max(...fresh.map((e) => e.id))));
  const perm = await Notifications.getPermissionsAsync();
  if (perm.granted) {
    for (const e of fresh.slice(0, 5)) {
      await Notifications.scheduleNotificationAsync({
        content: { title: e.title, body: e.body },
        trigger: Platform.OS === 'android' ? { channelId: 'alerts' } : null,
      });
    }
  }
  return fresh;
}
