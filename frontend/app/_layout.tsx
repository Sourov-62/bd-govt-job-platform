// frontend/app/_layout.tsx
import { Stack } from 'expo-router';
import { AuthProvider } from '../src/context/AuthContext';
import { AppSettingsProvider } from '../src/context/AppSettingsContext';

export default function RootLayout() {
  return (
    <AuthProvider>
      <AppSettingsProvider>
        <Stack screenOptions={{ headerShown: false }}>
          <Stack.Screen name="(tabs)" />
          <Stack.Screen
            name="circular/[id]"
            options={{ headerShown: true, title: 'Circular & Personal Tracker' }}
          />
        </Stack>
      </AppSettingsProvider>
    </AuthProvider>
  );
}
