// frontend/app/_layout.tsx
import { Stack } from 'expo-router';
import { useFonts } from 'expo-font';
import { Ionicons } from '@expo/vector-icons';
import { AuthProvider } from '../src/context/AuthContext';
import { AppSettingsProvider } from '../src/context/AppSettingsContext';

export default function RootLayout() {
  // Explicitly register the icon font so the web export emits its TTF asset.
  const [fontsLoaded, fontError] = useFonts(Ionicons.font);

  if (!fontsLoaded && !fontError) return null;
  if (fontError) {
    console.warn('Ionicons font failed to load:', fontError);
  }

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
