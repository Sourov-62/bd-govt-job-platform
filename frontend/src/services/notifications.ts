import { Platform } from 'react-native';
import * as Notifications from 'expo-notifications';

if (Platform.OS !== 'web') {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowAlert: true,
      shouldPlaySound: true,
      shouldSetBadge: false,
    }),
  });
}

export async function scheduleReminder(
  title: string,
  body: string,
  dateStr?: string,
  daysBefore = 1
): Promise<string | null> {
  if (Platform.OS === 'web' || !dateStr) return null;

  const { status } = await Notifications.requestPermissionsAsync();
  if (status !== 'granted') return null;

  const target = new Date(`${dateStr}T09:00:00`);
  if (Number.isNaN(target.getTime())) return null;

  target.setDate(target.getDate() - daysBefore);
  if (target.getTime() <= Date.now()) return null;

  return Notifications.scheduleNotificationAsync({
    content: { title, body, sound: true },
    trigger: { date: target },
  });
}
