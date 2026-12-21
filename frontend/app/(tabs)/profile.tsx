import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Animated,
  Easing,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../src/context/AuthContext';
import { useAppSettings } from '../../src/context/AppSettingsContext';
import { CircularRepository } from '../../src/services/circularRepository';
import { AppLang, ApplicationStatus, CircularDTO, PersonalTrackingDTO, ThemeMode } from '../../src/types/circular';

const STATUS_ORDER: ApplicationStatus[] = ['Not Applied', 'Applied', 'Admit Downloaded', 'Exam Done'];

export default function ProfileScreen() {
  const { width } = useWindowDimensions();
  const { user, profile, isAdmin, loginEmail, registerEmail, loginWithGoogle, saveProfile, logout } = useAuth();
  const { themeMode, setThemeMode, isDark, lang, setLang, t } = useAppSettings();
  const [isRegister, setIsRegister] = useState(false);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [reminderDays, setReminderDays] = useState('1');
  const [saving, setSaving] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [statsLoading, setStatsLoading] = useState(false);
  const [tracking, setTracking] = useState<Record<string, PersonalTrackingDTO>>({});
  const [circulars, setCirculars] = useState<CircularDTO[]>([]);
  const [expanded, setExpanded] = useState<'appearance' | 'language' | 'reminders' | null>('appearance');

  const entrance = useRef(new Animated.Value(0)).current;
  const heroScale = useRef(new Animated.Value(0.97)).current;

  useEffect(() => {
    Animated.parallel([
      Animated.timing(entrance, { toValue: 1, duration: 520, easing: Easing.out(Easing.cubic), useNativeDriver: true }),
      Animated.spring(heroScale, { toValue: 1, speed: 14, bounciness: 5, useNativeDriver: true }),
    ]).start();
  }, [entrance, heroScale]);

  useEffect(() => {
    setDisplayName(profile?.displayName || user?.displayName || '');
    setReminderDays(String(profile?.reminderDaysBefore ?? 1));
  }, [profile, user]);

  useEffect(() => {
    let active = true;
    if (!user) {
      setTracking({});
      setCirculars([]);
      return () => { active = false; };
    }
    setStatsLoading(true);
    Promise.all([
      CircularRepository.getAllPersonalTracking(user.uid),
      CircularRepository.getAllCirculars(),
    ]).then(([nextTracking, nextCirculars]) => {
      if (active) {
        setTracking(nextTracking);
        setCirculars(nextCirculars);
      }
    }).catch((error) => {
      console.warn('Profile summary could not be loaded:', error);
    }).finally(() => {
      if (active) setStatsLoading(false);
    });
    return () => { active = false; };
  }, [user]);

  const palette = useMemo(() => ({
    page: isDark ? '#08111F' : '#F4F7FB',
    card: isDark ? '#111E30' : '#FFFFFF',
    raised: isDark ? '#17263A' : '#F7F9FC',
    border: isDark ? '#26384F' : '#E5EAF2',
    text: isDark ? '#F3F7FC' : '#142238',
    muted: isDark ? '#9AAAC0' : '#718096',
    green: '#0D9B72',
    greenSoft: isDark ? '#123A34' : '#E8F7F1',
    blue: '#4567D8',
    blueSoft: isDark ? '#202F54' : '#EEF2FF',
    amber: '#C18427',
    amberSoft: isDark ? '#40331F' : '#FFF7E8',
    red: '#D94A61',
    redSoft: isDark ? '#432431' : '#FFF0F2',
  }), [isDark]);

  const counts = useMemo(() => {
    const values = Object.values(tracking);
    return {
      tracked: values.length,
      applied: values.filter((x) => x.status === 'Applied' || x.status === 'Admit Downloaded').length,
      admit: values.filter((x) => x.status === 'Admit Downloaded').length,
      completed: values.filter((x) => x.status === 'Exam Done').length,
      upcoming: circulars.filter((item) => {
        const examDate = item.examDate ? new Date(item.examDate) : null;
        return !!examDate && !Number.isNaN(examDate.getTime()) && examDate >= new Date() &&
          tracking[item.id]?.status !== 'Exam Done';
      }).length,
    };
  }, [tracking, circulars]);

  const handleAuthSubmit = async () => {
    if (!email.trim() || !password) {
      Alert.alert('Missing information', 'Email and password are required.');
      return;
    }
    setSaving(true);
    try {
      if (isRegister) await registerEmail(name, email, password);
      else await loginEmail(email, password);
    } catch (error: any) {
      Alert.alert('Authentication failed', error?.message || 'Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const handleProfileSave = async () => {
    setSaving(true);
    try {
      const parsed = Number.parseInt(reminderDays, 10);
      const days = Number.isFinite(parsed) ? Math.min(30, Math.max(0, parsed)) : 1;
      await saveProfile({
        displayName: displayName.trim() || user?.displayName || 'Job Aspirant',
        reminderDaysBefore: days,
      });
      Alert.alert('Profile updated', 'Your profile preferences have been saved.');
    } catch (error: any) {
      Alert.alert('Could not save', error?.message || 'Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = () => {
    Alert.alert('Sign out?', 'You can sign in again at any time.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Sign out', style: 'destructive', onPress: async () => {
        setLoggingOut(true);
        try { await logout(); }
        catch (error: any) { Alert.alert('Sign out failed', error?.message || 'Please try again.'); }
        finally { setLoggingOut(false); }
      }},
    ]);
  };

  const panelWidth = width >= 900 ? 760 : '100%';
  const statusColor = (status: ApplicationStatus) => {
    if (status === 'Applied') return palette.blue;
    if (status === 'Admit Downloaded') return palette.amber;
    if (status === 'Exam Done') return palette.green;
    return palette.muted;
  };

  const sectionToggle = (id: 'appearance' | 'language' | 'reminders', title: string, subtitle: string, icon: keyof typeof Ionicons.glyphMap, children: React.ReactNode) => {
    const open = expanded === id;
    return (
      <View style={[styles.sectionCard, { backgroundColor: palette.card, borderColor: palette.border }]}>
        <Pressable onPress={() => setExpanded(open ? null : id)} style={styles.sectionHeader}>
          <View style={[styles.sectionIcon, { backgroundColor: palette.greenSoft }]}>
            <Ionicons name={icon} size={19} color={palette.green} />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={[styles.sectionTitle, { color: palette.text }]}>{title}</Text>
            <Text style={[styles.sectionSubtitle, { color: palette.muted }]}>{subtitle}</Text>
          </View>
          <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={18} color={palette.muted} />
        </Pressable>
        {open ? <View style={[styles.sectionBody, { borderTopColor: palette.border }]}>{children}</View> : null}
      </View>
    );
  };

  const optionPill = (label: string, active: boolean, onPress: () => void) => (
    <Pressable key={label} onPress={onPress} style={[styles.optionPill, {
      backgroundColor: active ? palette.greenSoft : palette.raised,
      borderColor: active ? palette.green : palette.border,
    }]}>
      <Text style={{ color: active ? palette.green : palette.text, fontSize: 12, fontWeight: '700' }}>{label}</Text>
      {active ? <Ionicons name="checkmark-circle" size={15} color={palette.green} /> : null}
    </Pressable>
  );

  return (
    <View style={[styles.screen, { backgroundColor: palette.page }]}>
      <ScrollView contentContainerStyle={styles.scrollContent} showsVerticalScrollIndicator={false} keyboardShouldPersistTaps="handled">
        <Animated.View style={{ width: '100%', maxWidth: panelWidth as any, alignSelf: 'center', opacity: entrance, transform: [{ translateY: entrance.interpolate({ inputRange: [0, 1], outputRange: [16, 0] }) }] }}>
          <View style={styles.pageHeading}>
            <View>
              <Text style={[styles.eyebrow, { color: palette.green }]}>YOUR SPACE</Text>
              <Text style={[styles.pageTitle, { color: palette.text }]}>Profile & Settings</Text>
              <Text style={[styles.pageSubtitle, { color: palette.muted }]}>Manage your account and job-search preferences.</Text>
            </View>
            <View style={[styles.headingIcon, { backgroundColor: palette.greenSoft }]}>
              <Ionicons name="person-circle-outline" size={26} color={palette.green} />
            </View>
          </View>

          {!user ? (
            <View style={[styles.authCard, { backgroundColor: palette.card, borderColor: palette.border }]}>
              <View style={[styles.avatar, { backgroundColor: palette.greenSoft }]}>
                <Ionicons name="person-outline" size={30} color={palette.green} />
              </View>
              <Text style={[styles.authTitle, { color: palette.text }]}>{isRegister ? 'Create your account' : 'Welcome back'}</Text>
              <Text style={[styles.authSubtitle, { color: palette.muted }]}>Sign in to track applications, save notes and manage your preferences.</Text>
              {isRegister ? <TextInput value={name} onChangeText={setName} placeholder="Full name" placeholderTextColor={palette.muted} style={[styles.input, { color: palette.text, borderColor: palette.border, backgroundColor: palette.raised }]} /> : null}
              <TextInput value={email} onChangeText={setEmail} placeholder="Email address" placeholderTextColor={palette.muted} autoCapitalize="none" keyboardType="email-address" style={[styles.input, { color: palette.text, borderColor: palette.border, backgroundColor: palette.raised }]} />
              <TextInput value={password} onChangeText={setPassword} placeholder="Password (minimum 6 characters)" placeholderTextColor={palette.muted} secureTextEntry style={[styles.input, { color: palette.text, borderColor: palette.border, backgroundColor: palette.raised }]} />
              <Pressable disabled={saving} onPress={handleAuthSubmit} style={[styles.primaryButton, { backgroundColor: palette.green, opacity: saving ? 0.7 : 1 }]}>
                {saving ? <ActivityIndicator color="#FFF" /> : <Text style={styles.primaryButtonText}>{isRegister ? 'Create account' : 'Sign in with email'}</Text>}
              </Pressable>
              <Pressable onPress={() => loginWithGoogle().catch((error) => Alert.alert('Google sign in failed', error?.message || 'Please try again.'))} style={[styles.secondaryButton, { borderColor: palette.border }]}>
                <Ionicons name="logo-google" size={17} color={palette.text} /><Text style={[styles.secondaryButtonText, { color: palette.text }]}>Continue with Google</Text>
              </Pressable>
              <Pressable onPress={() => setIsRegister((value) => !value)} style={{ padding: 12 }}>
                <Text style={{ color: palette.blue, textAlign: 'center', fontWeight: '700', fontSize: 13 }}>{isRegister ? 'Already registered? Sign in' : 'New here? Create an account'}</Text>
              </Pressable>
            </View>
          ) : (
            <>
              <Animated.View style={[styles.heroCard, { backgroundColor: isDark ? '#123A35' : '#0E6B57', transform: [{ scale: heroScale }] }]}>
                <View style={styles.heroDecorOne} />
                <View style={styles.heroDecorTwo} />
                <View style={styles.heroTopRow}>
                  <View style={styles.heroAvatar}>
                    <Text style={styles.heroAvatarText}>{(displayName || user.email || 'J').trim().charAt(0).toUpperCase()}</Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.heroEyebrow}>PERSONAL ACCOUNT</Text>
                    <Text numberOfLines={1} style={styles.heroName}>{displayName || user.displayName || 'Job Aspirant'}</Text>
                    <Text numberOfLines={1} style={styles.heroEmail}>{user.email || 'Signed in with Google'}</Text>
                  </View>
                  {isAdmin ? <View style={styles.adminPill}><Ionicons name="shield-checkmark" size={12} color="#D7FFF0" /><Text style={styles.adminPillText}>ADMIN</Text></View> : null}
                </View>
                <View style={styles.heroDivider} />
                <View style={styles.heroMetaRow}>
                  <View style={styles.heroMetaItem}><Ionicons name="shield-checkmark-outline" size={15} color="#B9E8D9" /><Text style={styles.heroMetaText}>Account secured</Text></View>
                  <View style={styles.heroMetaItem}><Ionicons name="calendar-outline" size={15} color="#B9E8D9" /><Text style={styles.heroMetaText}>Job seeker</Text></View>
                </View>
              </Animated.View>

              <View style={styles.statsHeading}>
                <Text style={[styles.blockTitle, { color: palette.text }]}>Your activity</Text>
                <Text style={[styles.blockHint, { color: palette.muted }]}>A quick overview of your tracker</Text>
              </View>
              <View style={styles.statsGrid}>
                {[
                  { label: 'Tracked', value: counts.tracked, icon: 'bookmark-outline' as const, color: palette.blue, bg: palette.blueSoft },
                  { label: 'Applied', value: counts.applied, icon: 'paper-plane-outline' as const, color: palette.green, bg: palette.greenSoft },
                  { label: 'Admit cards', value: counts.admit, icon: 'ticket-outline' as const, color: palette.amber, bg: palette.amberSoft },
                  { label: 'Upcoming exams', value: counts.upcoming, icon: 'calendar-outline' as const, color: palette.red, bg: palette.redSoft },
                ].map((item) => (
                  <View key={item.label} style={[styles.statCard, { backgroundColor: palette.card, borderColor: palette.border }]}>
                    <View style={[styles.statIcon, { backgroundColor: item.bg }]}><Ionicons name={item.icon} size={18} color={item.color} /></View>
                    <Text style={[styles.statValue, { color: palette.text }]}>{statsLoading ? '—' : item.value}</Text>
                    <Text style={[styles.statLabel, { color: palette.muted }]}>{item.label}</Text>
                  </View>
                ))}
              </View>

              <View style={[styles.sectionCard, { backgroundColor: palette.card, borderColor: palette.border }]}>
                <View style={styles.sectionHeader}>
                  <View style={[styles.sectionIcon, { backgroundColor: palette.blueSoft }]}><Ionicons name="person-outline" size={19} color={palette.blue} /></View>
                  <View style={{ flex: 1 }}>
                    <Text style={[styles.sectionTitle, { color: palette.text }]}>Personal information</Text>
                    <Text style={[styles.sectionSubtitle, { color: palette.muted }]}>Keep your profile details up to date.</Text>
                  </View>
                </View>
                <View style={styles.formBody}>
                  <Text style={[styles.fieldLabel, { color: palette.muted }]}>DISPLAY NAME</Text>
                  <TextInput value={displayName} onChangeText={setDisplayName} placeholder="Your name" placeholderTextColor={palette.muted} style={[styles.input, { color: palette.text, borderColor: palette.border, backgroundColor: palette.raised }]} />
                  <Text style={[styles.fieldLabel, { color: palette.muted }]}>EMAIL ADDRESS</Text>
                  <View style={[styles.readOnlyField, { backgroundColor: palette.raised, borderColor: palette.border }]}>
                    <Ionicons name="mail-outline" size={16} color={palette.muted} /><Text numberOfLines={1} style={{ flex: 1, color: palette.muted, fontSize: 13 }}>{user.email || 'Not available'}</Text><Ionicons name="lock-closed-outline" size={14} color={palette.muted} />
                  </View>
                  <Text style={[styles.helperText, { color: palette.muted }]}>Email is managed securely by your sign-in provider.</Text>
                  <Pressable disabled={saving} onPress={handleProfileSave} style={[styles.primaryButton, { backgroundColor: palette.green, opacity: saving ? 0.7 : 1 }]}>
                    {saving ? <ActivityIndicator color="#FFF" /> : <><Ionicons name="save-outline" size={16} color="#FFF" /><Text style={styles.primaryButtonText}>Save profile</Text></>}
                  </Pressable>
                </View>
              </View>

              <Text style={[styles.blockTitle, { color: palette.text, marginTop: 22, marginBottom: 10 }]}>Preferences</Text>
              {sectionToggle('appearance', 'Appearance', 'Choose how the app looks', 'contrast-outline', (
                <View style={styles.optionList}>
                  {([{ key: 'system', label: 'System default', icon: 'phone-portrait-outline' }, { key: 'light', label: 'Light mode', icon: 'sunny-outline' }, { key: 'dark', label: 'Dark mode', icon: 'moon-outline' }] as { key: ThemeMode; label: string; icon: keyof typeof Ionicons.glyphMap }[]).map((item) => (
                    <Pressable key={item.key} onPress={() => setThemeMode(item.key)} style={[styles.preferenceRow, { borderColor: palette.border }]}>
                      <Ionicons name={item.icon} size={18} color={palette.muted} /><Text style={[styles.preferenceText, { color: palette.text }]}>{item.label}</Text>
                      {themeMode === item.key ? <Ionicons name="checkmark-circle" size={18} color={palette.green} /> : <View style={[styles.radio, { borderColor: palette.border }]} />}
                    </Pressable>
                  ))}
                </View>
              ))}
              {sectionToggle('language', 'Language', 'Choose your preferred language', 'language-outline', (
                <View style={styles.optionList}>
                  {([{ key: 'mix', label: 'বাংলা + English' }, { key: 'bn', label: 'বাংলা' }, { key: 'en', label: 'English' }] as { key: AppLang; label: string }[]).map((item) => optionPill(item.label, lang === item.key, () => setLang(item.key)))}
                </View>
              ))}
              {sectionToggle('reminders', 'Reminder preferences', 'Set your preferred exam reminder lead time', 'notifications-outline', (
                <View style={styles.formBody}>
                  <Text style={[styles.fieldLabel, { color: palette.muted }]}>DAYS BEFORE EXAM / ADMIT CARD</Text>
                  <TextInput value={reminderDays} onChangeText={setReminderDays} keyboardType="number-pad" maxLength={2} placeholder="1" placeholderTextColor={palette.muted} style={[styles.input, { color: palette.text, borderColor: palette.border, backgroundColor: palette.raised, maxWidth: 160 }]} />
                  <Text style={[styles.helperText, { color: palette.muted }]}>Choose 0–30 days. This saves your preference; notification delivery can be added in a later update.</Text>
                  <Pressable disabled={saving} onPress={handleProfileSave} style={[styles.primaryButton, { backgroundColor: palette.green, alignSelf: 'flex-start', opacity: saving ? 0.7 : 1 }]}>
                    <Text style={styles.primaryButtonText}>Save preferences</Text>
                  </Pressable>
                </View>
              ))}

              <View style={[styles.accountCard, { backgroundColor: palette.card, borderColor: palette.border }]}>
                <View style={styles.sectionHeader}>
                  <View style={[styles.sectionIcon, { backgroundColor: palette.redSoft }]}><Ionicons name="log-out-outline" size={19} color={palette.red} /></View>
                  <View style={{ flex: 1 }}>
                    <Text style={[styles.sectionTitle, { color: palette.text }]}>Account</Text>
                    <Text style={[styles.sectionSubtitle, { color: palette.muted }]}>Signed in as {user.email || 'Google account'}</Text>
                  </View>
                </View>
                <Pressable disabled={loggingOut} onPress={handleLogout} style={[styles.logoutButton, { borderColor: palette.red }]}>
                  {loggingOut ? <ActivityIndicator color={palette.red} /> : <><Ionicons name="log-out-outline" size={17} color={palette.red} /><Text style={{ color: palette.red, fontWeight: '800', fontSize: 13 }}>Sign out</Text></>}
                </Pressable>
              </View>
            </>
          )}
          <Text style={[styles.footerText, { color: palette.muted }]}>BD Govt Job Tracker · Built to keep your career journey organized</Text>
        </Animated.View>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  scrollContent: { paddingHorizontal: 18, paddingTop: 28, paddingBottom: 52 },
  pageHeading: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 },
  eyebrow: { fontSize: 10, fontWeight: '900', letterSpacing: 1.8, marginBottom: 5 },
  pageTitle: { fontSize: 27, fontWeight: '900', letterSpacing: -0.8 },
  pageSubtitle: { fontSize: 12, marginTop: 5, lineHeight: 18 },
  headingIcon: { width: 48, height: 48, borderRadius: 16, alignItems: 'center', justifyContent: 'center' },
  heroCard: { borderRadius: 22, padding: 20, overflow: 'hidden', marginBottom: 22, elevation: 4 },
  heroDecorOne: { position: 'absolute', width: 180, height: 180, borderRadius: 90, backgroundColor: '#FFFFFF0D', right: -55, top: -90 },
  heroDecorTwo: { position: 'absolute', width: 120, height: 120, borderRadius: 60, backgroundColor: '#FFFFFF0A', right: 70, bottom: -88 },
  heroTopRow: { flexDirection: 'row', alignItems: 'center', gap: 13 },
  heroAvatar: { width: 58, height: 58, borderRadius: 20, backgroundColor: '#FFFFFF24', borderWidth: 1, borderColor: '#FFFFFF45', alignItems: 'center', justifyContent: 'center' },
  heroAvatarText: { color: '#FFFFFF', fontSize: 25, fontWeight: '900' },
  heroEyebrow: { color: '#B9E8D9', fontSize: 9, letterSpacing: 1.3, fontWeight: '900', marginBottom: 4 },
  heroName: { color: '#FFFFFF', fontSize: 19, fontWeight: '900' },
  heroEmail: { color: '#D5EEE6', fontSize: 11, marginTop: 4 },
  adminPill: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#FFFFFF20', borderRadius: 20, paddingHorizontal: 9, paddingVertical: 6 },
  adminPillText: { color: '#D7FFF0', fontSize: 9, fontWeight: '900', letterSpacing: 0.7 },
  heroDivider: { height: 1, backgroundColor: '#FFFFFF2B', marginVertical: 17 },
  heroMetaRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 18 },
  heroMetaItem: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  heroMetaText: { color: '#D5EEE6', fontSize: 11, fontWeight: '600' },
  statsHeading: { marginBottom: 10 },
  blockTitle: { fontSize: 17, fontWeight: '900', letterSpacing: -0.3 },
  blockHint: { fontSize: 11, marginTop: 3 },
  statsGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginBottom: 20 },
  statCard: { flexGrow: 1, flexBasis: 135, minWidth: 0, borderWidth: 1, borderRadius: 16, padding: 13 },
  statIcon: { width: 33, height: 33, borderRadius: 11, alignItems: 'center', justifyContent: 'center', marginBottom: 9 },
  statValue: { fontSize: 24, fontWeight: '900' },
  statLabel: { fontSize: 10, fontWeight: '700', marginTop: 2 },
  sectionCard: { borderWidth: 1, borderRadius: 17, marginBottom: 10, overflow: 'hidden' },
  sectionHeader: { flexDirection: 'row', alignItems: 'center', gap: 11, padding: 15 },
  sectionIcon: { width: 38, height: 38, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  sectionTitle: { fontSize: 13, fontWeight: '900' },
  sectionSubtitle: { fontSize: 10, marginTop: 3, lineHeight: 15 },
  sectionBody: { borderTopWidth: 1, paddingHorizontal: 15, paddingVertical: 13 },
  formBody: { paddingHorizontal: 15, paddingBottom: 15 },
  fieldLabel: { fontSize: 9, letterSpacing: 0.8, fontWeight: '900', marginBottom: 7, marginTop: 5 },
  input: { borderWidth: 1, borderRadius: 11, paddingHorizontal: 13, paddingVertical: 12, fontSize: 13, marginBottom: 12 },
  readOnlyField: { borderWidth: 1, borderRadius: 11, paddingHorizontal: 12, paddingVertical: 13, flexDirection: 'row', alignItems: 'center', gap: 9 },
  helperText: { fontSize: 10, lineHeight: 16, marginTop: 6, marginBottom: 10 },
  primaryButton: { minHeight: 44, borderRadius: 11, paddingHorizontal: 16, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, marginTop: 5 },
  primaryButtonText: { color: '#FFFFFF', fontSize: 12, fontWeight: '900' },
  secondaryButton: { minHeight: 44, borderWidth: 1, borderRadius: 11, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 9, marginTop: 9 },
  secondaryButtonText: { fontSize: 12, fontWeight: '800' },
  optionList: { gap: 8 },
  preferenceRow: { minHeight: 42, flexDirection: 'row', alignItems: 'center', gap: 10, borderBottomWidth: StyleSheet.hairlineWidth, paddingVertical: 8 },
  preferenceText: { flex: 1, fontSize: 12, fontWeight: '700' },
  radio: { width: 16, height: 16, borderRadius: 8, borderWidth: 1.5 },
  optionPill: { minHeight: 42, borderWidth: 1, borderRadius: 11, paddingHorizontal: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  accountCard: { borderWidth: 1, borderRadius: 17, marginTop: 8, overflow: 'hidden' },
  logoutButton: { marginHorizontal: 15, marginBottom: 15, borderWidth: 1, borderRadius: 11, minHeight: 43, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8 },
  authCard: { borderWidth: 1, borderRadius: 20, padding: 20, alignItems: 'stretch' },
  avatar: { width: 60, height: 60, borderRadius: 20, alignItems: 'center', justifyContent: 'center', alignSelf: 'center', marginBottom: 12 },
  authTitle: { textAlign: 'center', fontSize: 20, fontWeight: '900' },
  authSubtitle: { textAlign: 'center', fontSize: 11, lineHeight: 17, marginTop: 6, marginBottom: 18 },
  footerText: { textAlign: 'center', fontSize: 10, marginTop: 22, lineHeight: 16 },
});
