import React, { useState } from 'react';
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  ScrollView,
  StyleSheet,
  Alert,
} from 'react-native';
import { useAuth } from '../../src/context/AuthContext';
import { useAppSettings } from '../../src/context/AppSettingsContext';
import { AppLang, ThemeMode } from '../../src/types/circular';

export default function ProfileScreen() {
  const {
    user,
    profile,
    loginEmail,
    registerEmail,
    loginWithGoogle,
    saveProfile,
    logout,
  } = useAuth();
  const { themeMode, setThemeMode, isDark, lang, setLang, t } = useAppSettings();

  const [isRegister, setIsRegister] = useState(false);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState(profile?.displayName || '');
  const [reminderDays, setReminderDays] = useState(
    String(profile?.reminderDaysBefore ?? 1)
  );

  const handleAuthSubmit = async () => {
    try {
      if (isRegister) {
        await registerEmail(name, email, password);
      } else {
        await loginEmail(email, password);
      }
    } catch (e: any) {
      Alert.alert('Auth Error', e?.message || 'Authentication failed');
    }
  };

  const handleProfileSave = async () => {
    try {
      const days = Math.max(0, Number.parseInt(reminderDays, 10) || 1);
      await saveProfile({
        displayName: displayName.trim() || profile?.displayName || 'Job Aspirant',
        reminderDaysBefore: days,
      });
      Alert.alert('Profile Updated', 'প্রোফাইল সেটিংস সেভ হয়েছে।');
    } catch (e: any) {
      Alert.alert('Error', e?.message || 'Could not save profile');
    }
  };

  const bg = isDark ? '#0F172A' : '#F8FAFC';
  const cardBg = isDark ? '#1E293B' : '#FFFFFF';
  const textPrimary = isDark ? '#F8FAFC' : '#0F172A';
  const textMuted = isDark ? '#94A3B8' : '#64748B';
  const borderCol = isDark ? '#334155' : '#CBD5E1';

  const themes: { key: ThemeMode; label: string }[] = [
    { key: 'system', label: 'System Auto' },
    { key: 'light', label: 'Light Mode' },
    { key: 'dark', label: 'Dark Mode' },
  ];

  const langs: { key: AppLang; label: string }[] = [
    { key: 'mix', label: 'Bangla + English Mix' },
    { key: 'bn', label: 'বাংলা (Bangla)' },
    { key: 'en', label: 'English' },
  ];

  return (
    <ScrollView
      style={[styles.container, { backgroundColor: bg }]}
      contentContainerStyle={{ paddingBottom: 48 }}
    >
      <Text style={[styles.header, { color: textPrimary }]}>Profile & Preferences</Text>

      {!user ? (
        <View style={[styles.card, { backgroundColor: cardBg, borderColor: borderCol }]}>
          <Text style={[styles.section, { color: textPrimary }]}>
            {isRegister ? 'Create Account' : 'Sign In to Personal Tracker'}
          </Text>

          {isRegister && (
            <TextInput
              value={name}
              onChangeText={setName}
              placeholder="Full Name"
              placeholderTextColor={textMuted}
              style={[styles.input, { color: textPrimary, borderColor: borderCol }]}
            />
          )}

          <TextInput
            value={email}
            onChangeText={setEmail}
            placeholder="Email Address"
            placeholderTextColor={textMuted}
            autoCapitalize="none"
            keyboardType="email-address"
            style={[styles.input, { color: textPrimary, borderColor: borderCol }]}
          />

          <TextInput
            value={password}
            onChangeText={setPassword}
            placeholder="Password (min 6 chars)"
            placeholderTextColor={textMuted}
            secureTextEntry
            style={[styles.input, { color: textPrimary, borderColor: borderCol }]}
          />

          <TouchableOpacity style={styles.primaryBtn} onPress={handleAuthSubmit}>
            <Text style={styles.btnText}>
              {isRegister ? 'Register with Email' : 'Sign In with Email'}
            </Text>
          </TouchableOpacity>

          <TouchableOpacity style={styles.googleBtn} onPress={loginWithGoogle}>
            <Text style={styles.btnText}>Continue with Google</Text>
          </TouchableOpacity>

          <TouchableOpacity onPress={() => setIsRegister((prev) => !prev)}>
            <Text style={{ color: '#3B82F6', textAlign: 'center', marginTop: 12, fontSize: 13 }}>
              {isRegister
                ? 'Already have an account? Sign In'
                : 'New here? Create an Email Account'}
            </Text>
          </TouchableOpacity>
        </View>
      ) : (
        <View style={[styles.card, { backgroundColor: cardBg, borderColor: borderCol }]}>
          <Text style={[styles.section, { color: textPrimary }]}>Signed In Profile</Text>
          <Text style={{ color: textMuted, fontSize: 13, marginBottom: 10 }}>
            {user.email || 'Google Account'}
          </Text>

          <Text style={[styles.smallLabel, { color: textPrimary }]}>Display Name</Text>
          <TextInput
            value={displayName}
            onChangeText={setDisplayName}
            placeholder={profile?.displayName || 'Your Name'}
            placeholderTextColor={textMuted}
            style={[styles.input, { color: textPrimary, borderColor: borderCol }]}
          />

          <Text style={[styles.smallLabel, { color: textPrimary }]}>
            Reminder Days Before Exam / Admit Card
          </Text>
          <TextInput
            value={reminderDays}
            onChangeText={setReminderDays}
            keyboardType="numeric"
            placeholder="1"
            placeholderTextColor={textMuted}
            style={[styles.input, { color: textPrimary, borderColor: borderCol }]}
          />

          <TouchableOpacity style={styles.primaryBtn} onPress={handleProfileSave}>
            <Text style={styles.btnText}>Save Profile</Text>
          </TouchableOpacity>

          <TouchableOpacity style={styles.dangerBtn} onPress={logout}>
            <Text style={styles.btnText}>Sign Out</Text>
          </TouchableOpacity>
        </View>
      )}

      <Text style={[styles.section, { color: textPrimary, marginTop: 14 }]}>{t.theme}</Text>
      {themes.map((item) => {
        const active = themeMode === item.key;
        return (
          <TouchableOpacity
            key={item.key}
            onPress={() => setThemeMode(item.key)}
            style={[
              styles.option,
              {
                backgroundColor: active ? '#2563EB' : cardBg,
                borderColor: active ? '#2563EB' : borderCol,
              },
            ]}
          >
            <Text style={{ color: active ? '#FFFFFF' : textPrimary, fontWeight: '600' }}>
              {item.label}
            </Text>
          </TouchableOpacity>
        );
      })}

      <Text style={[styles.section, { color: textPrimary, marginTop: 14 }]}>{t.language}</Text>
      {langs.map((item) => {
        const active = lang === item.key;
        return (
          <TouchableOpacity
            key={item.key}
            onPress={() => setLang(item.key)}
            style={[
              styles.option,
              {
                backgroundColor: active ? '#2563EB' : cardBg,
                borderColor: active ? '#2563EB' : borderCol,
              },
            ]}
          >
            <Text style={{ color: active ? '#FFFFFF' : textPrimary, fontWeight: '600' }}>
              {item.label}
            </Text>
          </TouchableOpacity>
        );
      })}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, paddingTop: 48, paddingHorizontal: 16 },
  header: { fontSize: 22, fontWeight: '700', marginBottom: 14 },
  card: { borderWidth: 1, borderRadius: 14, padding: 14, marginBottom: 12 },
  section: { fontSize: 15, fontWeight: '700', marginBottom: 8 },
  smallLabel: { fontSize: 12, fontWeight: '600', marginBottom: 4 },
  input: {
    borderWidth: 1,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    marginBottom: 10,
    fontSize: 14,
  },
  primaryBtn: {
    backgroundColor: '#2563EB',
    padding: 13,
    borderRadius: 10,
    alignItems: 'center',
    marginTop: 4,
  },
  googleBtn: {
    backgroundColor: '#0F766E',
    padding: 13,
    borderRadius: 10,
    alignItems: 'center',
    marginTop: 8,
  },
  dangerBtn: {
    backgroundColor: '#DC2626',
    padding: 12,
    borderRadius: 10,
    alignItems: 'center',
    marginTop: 10,
  },
  option: {
    padding: 13,
    borderRadius: 12,
    borderWidth: 1,
    marginBottom: 8,
  },
  btnText: { color: '#FFFFFF', fontWeight: '700', fontSize: 14 },
});
