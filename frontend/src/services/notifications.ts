import { Platform } from 'react-native';

let handlerConfigured = false;

async function getNativeNotifications() {
  const Notifications = await import('expo-notifications');

  if (!handlerConfigured) {
    Notifications.setNotificationHandler({
      handleNotification: async () => ({
        shouldShowAlert: true,
        shouldShowBanner: true,
        shouldShowList: true,
        shouldPlaySound: true,
        shouldSetBadge: false,
      }),
    });
    handlerConfigured = true;
  }

  return Notifications;
}

export async function scheduleReminder(
  title: string,
  body: string,
  dateStr?: string,
  daysBefore = 1
): Promise<string | null> {
  // Expo push/local notification listeners are not supported by this app on web.
  // Return before loading expo-notifications so its web-only warning is avoided.
  if (Platform.OS === 'web' || !dateStr) return null;

  const Notifications = await getNativeNotifications();
  const { status } = await Notifications.requestPermissionsAsync();
  if (status !== 'granted') return null;

  const target = new Date(`${dateStr}T09:00:00`);
  if (Number.isNaN(target.getTime())) return null;

  target.setDate(target.getDate() - daysBefore);
  if (target.getTime() <= Date.now()) return null;

  return Notifications.scheduleNotificationAsync({
    content: { title, body, sound: true },
    trigger: {
      type: Notifications.SchedulableTriggerInputTypes.DATE,
      date: target,
    },
  });
}
