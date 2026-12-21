import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Animated, Easing, Pressable, ScrollView, StyleSheet, Text, TextInput, useWindowDimensions, View } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { CircularRepository } from '../../src/services/circularRepository';
import { ApplicationStatus, CircularCategory, CircularDTO, PersonalTrackingDTO } from '../../src/types/circular';
import { useAppSettings } from '../../src/context/AppSettingsContext';
import { useAuth } from '../../src/context/AuthContext';

type StatusFilter = 'ALL' | ApplicationStatus;
type SortMode = 'deadline' | 'exam' | 'newest';
type ExamFilter = 'ALL' | 'MCQ' | 'Written' | 'Viva';

const STATUSES: ApplicationStatus[] = ['Not Applied', 'Applied', 'Admit Downloaded', 'Exam Done'];
const CATEGORIES: { value: 'ALL' | CircularCategory; label: string }[] = [
  { value: 'ALL', label: 'All Circulars' }, { value: '9th-10th', label: '9th–10th' },
  { value: 'Bank', label: 'Bank' }, { value: 'Petrobangla', label: 'Petrobangla' },
  { value: 'BCS-NonCadre', label: 'BCS / Non-Cadre' }, { value: 'Other', label: 'Other' },
];

function daysLeft(value?: string): number | null {
  if (!value) return null;
  const date = new Date(`${value}T23:59:59`);
  return Number.isNaN(date.getTime()) ? null : Math.ceil((date.getTime() - Date.now()) / 86400000);
}
function dateLabel(value?: string): string {
  if (!value) return 'Not announced';
  const date = new Date(value.length === 10 ? `${value}T00:00:00` : value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
}
function statusLabel(value?: ApplicationStatus): string {
  if (value === 'Admit Downloaded') return 'Admit Card';
  return value || 'Not Applied';
}

export default function DashboardScreen() {
  const router = useRouter();
  const { width } = useWindowDimensions();
  const entrance = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    Animated.timing(entrance, { toValue: 1, duration: 420, easing: Easing.out(Easing.cubic), useNativeDriver: true }).start();
  }, [entrance]);
  const { user, isAdmin } = useAuth();
  const { isDark } = useAppSettings();
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState<'ALL' | CircularCategory>('ALL');
  const [status, setStatus] = useState<StatusFilter>('ALL');
  const [examFilter, setExamFilter] = useState<ExamFilter>('ALL');
  const [sortMode, setSortMode] = useState<SortMode>('deadline');
  const [items, setItems] = useState<CircularDTO[]>([]);
  const [tracking, setTracking] = useState<Record<string, PersonalTrackingDTO>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [statusTarget, setStatusTarget] = useState<CircularDTO | null>(null);
  const [saving, setSaving] = useState(false);

  const c = {
    page: isDark ? '#0B1220' : '#F8FAFC', card: isDark ? '#111C2E' : '#FFFFFF',
    surface: isDark ? '#1A2940' : '#F1F5F9', border: isDark ? '#29384F' : '#E2E8F0',
    text: isDark ? '#F8FAFC' : '#0F172A', muted: isDark ? '#9AAAC0' : '#64748B',
    green: '#059669', greenBg: isDark ? '#123B35' : '#ECFDF5',
    blue: '#4F46E5', blueBg: isDark ? '#24234D' : '#EEF2FF',
    red: '#E11D48', redBg: isDark ? '#451E32' : '#FFF1F2',
    amber: '#B45309', amberBg: isDark ? '#44351C' : '#FFFBEB',
  };

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const all = await CircularRepository.getAllCirculars();
      setItems(all);
      setTracking(user ? await CircularRepository.getAllPersonalTracking(user.uid) : {});
    } catch (e) {
      console.error(e);
      setError('সার্কুলার লোড করা যাচ্ছে না। ইন্টারনেট ও Firestore Rules পরীক্ষা করে আবার চেষ্টা করুন।');
    } finally { setLoading(false); }
  }, [user]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const result = items.filter((item) => {
      const words = [item.organization, item.postTitle, item.grade, item.category, item.syllabus, item.examType].filter(Boolean).join(' ').toLowerCase();
      const currentStatus = tracking[item.id]?.status || 'Not Applied';
      const type = (item.examType || '').toLowerCase();
      return (!q || words.includes(q)) &&
        (category === 'ALL' || item.category === category) &&
        (status === 'ALL' || currentStatus === status) &&
        (examFilter === 'ALL' || type.includes(examFilter.toLowerCase()));
    });
    result.sort((a, b) => {
      if (sortMode === 'newest') return (b.updatedAt || '').localeCompare(a.updatedAt || '');
      const field = sortMode === 'deadline' ? 'applyDeadline' : 'examDate';
      return (a[field] ? new Date(a[field]!).getTime() : Number.MAX_SAFE_INTEGER) -
        (b[field] ? new Date(b[field]!).getTime() : Number.MAX_SAFE_INTEGER);
    });
    return result;
  }, [items, tracking, search, category, status, examFilter, sortMode]);

  const urgent = items.filter((item) => {
    const d = daysLeft(item.applyDeadline);
    return d !== null && d >= 0 && d <= 5 && (tracking[item.id]?.status || 'Not Applied') === 'Not Applied';
  }).length;
  const applied = items.filter((item) => ['Applied', 'Admit Downloaded'].includes(tracking[item.id]?.status || '')).length;
  const upcoming = items.filter((item) => {
    const d = daysLeft(item.examDate);
    return d !== null && d >= 0 && tracking[item.id]?.status !== 'Exam Done';
  }).length;

  const updateStatus = async (next: ApplicationStatus) => {
    if (!statusTarget) return;
    if (!user) { setError('Application Status সংরক্ষণ করতে Profile থেকে লগইন করুন।'); setStatusTarget(null); return; }
    setSaving(true);
    const old = tracking[statusTarget.id];
    try {
      await CircularRepository.savePersonalTracking(user.uid, statusTarget.id, {
        status: next, notes: old?.notes || '', admitCardDate: old?.admitCardDate || '',
        examDate: old?.examDate || statusTarget.examDate || '',
      });
      setTracking((prev) => ({ ...prev, [statusTarget.id]: {
        circularId: statusTarget.id, status: next, notes: old?.notes || '',
        admitCardDate: old?.admitCardDate || '', examDate: old?.examDate || statusTarget.examDate || '',
        updatedAt: new Date().toISOString(),
      }}));
      setStatusTarget(null);
    } catch (e) { console.error(e); setError('Status update হয়নি। Firestore Rules পরীক্ষা করুন।'); }
    finally { setSaving(false); }
  };

  const chip = (label: string, active: boolean, action: () => void) => (
    <Pressable key={label} onPress={action} style={[s.chip, { backgroundColor: active ? c.green : c.card, borderColor: active ? c.green : c.border }]}>
      <Text style={{ color: active ? '#FFF' : c.text, fontSize: 11, fontWeight: '700' }}>{label}</Text>
    </Pressable>
  );

  const columns = width >= 1120 ? 3 : width >= 720 ? 2 : 1;
  const cardWidth = columns === 1 ? '100%' : columns === 2 ? '48.8%' : '32.2%';

  const card = (item: CircularDTO) => {
    const days = daysLeft(item.applyDeadline);
    const deadlineText = days === null ? 'Deadline not announced' : days < 0 ? 'Application closed' : days === 0 ? 'Ends today' : `${days} days left`;
    const deadlineColor = days !== null && days >= 0 && days <= 5 ? c.red : days !== null && days <= 10 && days >= 0 ? c.amber : days !== null && days >= 0 ? c.green : c.muted;
    const examDays = daysLeft(item.examDate);
    const examText = item.examDate ? `${dateLabel(item.examDate)}${examDays !== null && examDays >= 0 ? ` · ${examDays}d` : ''}` : 'Not announced';
    return (
      <View key={item.id} style={[s.card, { width: cardWidth as any, backgroundColor: c.card, borderColor: c.border }]}>
        <Pressable onPress={() => router.push(`/circular/${item.id}`)} style={s.cardBody}>
          <View style={s.rowBetween}>
            <Text numberOfLines={1} style={[s.grade, { color: c.text, backgroundColor: c.surface }]}>{item.grade || item.category}</Text>
            <Text numberOfLines={1} style={[s.deadlineBadge, { color: deadlineColor, backgroundColor: days !== null && days >= 0 && days <= 5 ? c.redBg : c.surface }]}>{deadlineText}</Text>
          </View>
          <Text numberOfLines={1} style={[s.org, { color: c.green }]}>{item.organization}</Text>
          <Text numberOfLines={2} style={[s.post, { color: c.text }]}>{item.postTitle}</Text>
          <View style={s.dateRow}>
            <View style={[s.dateBox, { backgroundColor: c.surface }]}>
              <Text style={[s.dateCaption, { color: c.muted }]}>Application Deadline</Text>
              <Text style={[s.dateValue, { color: c.red }]}>{dateLabel(item.applyDeadline)}</Text>
            </View>
            <View style={[s.dateBox, { backgroundColor: c.surface }]}>
              <Text style={[s.dateCaption, { color: c.muted }]}>Exam Date</Text>
              <Text style={[s.dateValue, { color: c.blue }]}>{examText}</Text>
            </View>
          </View>
          <View style={s.rowBetween}>
            <Text style={{ color: c.muted, fontSize: 11, fontWeight: '700' }}>Exam Pattern</Text>
            <Text numberOfLines={1} style={[s.examBadge, { color: c.blue, backgroundColor: c.blueBg }]}>{item.examType || 'Not announced'}</Text>
          </View>
          <Text numberOfLines={2} style={{ color: c.muted, fontSize: 11, lineHeight: 17 }}>
            <Text style={{ color: c.text, fontWeight: '800' }}>Syllabus: </Text>{item.syllabus || 'Syllabus not announced'}
          </Text>
        </Pressable>
        <View style={[s.footer, { backgroundColor: c.surface, borderTopColor: c.border }]}>
          <Pressable onPress={() => setStatusTarget(item)} style={[s.statusButton, { backgroundColor: c.card, borderColor: c.border }]}>
            <Text style={{ color: c.text, fontSize: 10, fontWeight: '800' }}>{statusLabel(tracking[item.id]?.status)} ▾</Text>
          </Pressable>
          <Pressable onPress={() => router.push(`/circular/${item.id}`)} style={{ flexDirection: 'row', alignItems: 'center', gap: 3 }}>
            <Text style={{ color: c.green, fontSize: 11, fontWeight: '800' }}>Details & Notes</Text>
            <Ionicons name="chevron-forward" size={13} color={c.green} />
          </Pressable>
        </View>
      </View>
    );
  };

  return (
    <View style={[s.screen, { backgroundColor: c.page }]}>
      <Animated.ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false} style={{ opacity: entrance, transform: [{ translateY: entrance.interpolate({ inputRange: [0, 1], outputRange: [10, 0] }) }] }}> 
        <View style={s.header}>
          <View style={s.brand}>
            <View style={s.logo}><Ionicons name="document-text-outline" size={24} color="#FFF" /></View>
            <View style={{ flex: 1 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 7 }}>
                <Text style={[s.title, { color: c.text }]}>BD Govt Job Tracker</Text>
                <Text style={s.tag}>TRACKER</Text>
              </View>
              <Text style={{ color: c.muted, fontSize: 11, marginTop: 3 }}>Circular, Grade, Deadline, Exam Date & Syllabus Monitor</Text>
            </View>
          </View>
          {isAdmin ? (
            <Pressable onPress={() => router.push('/(tabs)/add')} style={s.addButton}>
              <Ionicons name="add" size={18} color="#FFF" /><Text style={s.addText}>Manage Circulars</Text>
            </Pressable>
          ) : null}
        </View>

        <View style={[s.syncBar, { backgroundColor: c.card, borderColor: c.border }]}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
            <View style={[s.dot, { backgroundColor: loading ? '#F59E0B' : '#10B981' }]} />
            <Text style={{ color: c.muted, fontSize: 11 }}>{loading ? 'Loading circulars...' : user ? 'Connected to your tracker' : 'Public circulars · Login to track applications'}</Text>
          </View>
          <Pressable onPress={load}><Ionicons name="refresh" size={17} color={c.green} /></Pressable>
        </View>

        {error ? <Pressable onPress={() => setError('')} style={[s.error, { backgroundColor: c.redBg }]}><Text style={{ color: c.red, fontSize: 12 }}>{error}  ×</Text></Pressable> : null}

        <View style={s.kpis}>
          {[
            { label: 'TOTAL CIRCULARS', value: items.length, hint: 'All tracked posts', icon: 'briefcase-outline' as const, color: c.text, bg: c.surface },
            { label: 'URGENT DEADLINES', value: urgent, hint: 'Closing within 5 days', icon: 'time-outline' as const, color: c.red, bg: c.redBg },
            { label: 'APPLIED / ACTIVE', value: applied, hint: 'Your submitted applications', icon: 'checkmark-circle-outline' as const, color: c.green, bg: c.greenBg },
            { label: 'UPCOMING EXAMS', value: upcoming, hint: 'Announced exam dates', icon: 'calendar-outline' as const, color: c.blue, bg: c.blueBg },
          ].map((m) => (
            <View key={m.label} style={[s.kpi, { backgroundColor: c.card, borderColor: c.border }]}>
              <View style={{ flex: 1 }}>
                <Text style={[s.kpiLabel, { color: c.muted }]}>{m.label}</Text>
                <Text style={[s.kpiValue, { color: m.color }]}>{m.value}</Text>
                <Text style={{ color: c.muted, fontSize: 10 }}>{m.hint}</Text>
              </View>
              <View style={[s.kpiIcon, { backgroundColor: m.bg }]}><Ionicons name={m.icon} size={20} color={m.color} /></View>
            </View>
          ))}
        </View>

        <View style={[s.filters, { backgroundColor: c.card, borderColor: c.border }]}>
          <View style={[s.searchBox, { backgroundColor: c.surface }]}>
            <Ionicons name="search" size={17} color={c.muted} />
            <TextInput value={search} onChangeText={setSearch} placeholder="Search organization, post, grade or syllabus..." placeholderTextColor={c.muted} style={[s.searchInput, { color: c.text }]} />
            {search ? <Pressable onPress={() => setSearch('')}><Ionicons name="close-circle" size={17} color={c.muted} /></Pressable> : null}
          </View>
          <Text style={[s.filterTitle, { color: c.muted }]}>CATEGORY</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chips}>
            {CATEGORIES.map((x) => chip(x.label, category === x.value, () => setCategory(x.value)))}
          </ScrollView>
          <Text style={[s.filterTitle, { color: c.muted }]}>APPLICATION STATUS</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chips}>
            {([{ value: 'ALL' as const, label: 'All Statuses' }, ...STATUSES.map((x) => ({ value: x, label: statusLabel(x) }))]).map((x) => chip(x.label, status === x.value, () => setStatus(x.value)))}
          </ScrollView>
          <Text style={[s.filterTitle, { color: c.muted }]}>EXAM TYPE</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chips}>
            {(['ALL', 'MCQ', 'Written', 'Viva'] as ExamFilter[]).map((x) => chip(x === 'ALL' ? 'All Types' : x, examFilter === x, () => setExamFilter(x)))}
          </ScrollView>
          <View style={s.sortRow}>
            <Text style={[s.filterTitle, { color: c.muted, marginBottom: 0 }]}>SORT:</Text>
            {([{ value: 'deadline' as const, label: 'Closest Deadline' }, { value: 'exam' as const, label: 'Closest Exam' }, { value: 'newest' as const, label: 'Recently Updated' }]).map((x) => (
              <Pressable key={x.value} onPress={() => setSortMode(x.value)}><Text style={{ color: sortMode === x.value ? c.green : c.muted, fontSize: 10, fontWeight: '800' }}>{x.label}</Text></Pressable>
            ))}
          </View>
        </View>

        <View style={s.resultsHeader}>
          <View><Text style={[s.sectionTitle, { color: c.text }]}>Circular Tracker Board</Text><Text style={{ color: c.muted, fontSize: 11 }}>{filtered.length} circular(s) found</Text></View>
          {isAdmin ? <Pressable onPress={() => router.push('/(tabs)/add')} style={[s.newButton, { backgroundColor: c.greenBg }]}><Ionicons name="add" size={15} color={c.green} /><Text style={{ color: c.green, fontSize: 11, fontWeight: '800' }}>New</Text></Pressable> : null}
        </View>

        {loading ? <View style={s.loading}><ActivityIndicator size="large" color={c.green} /><Text style={{ color: c.muted, marginTop: 9 }}>Circulars are loading...</Text></View> :
          filtered.length === 0 ? (
            <View style={[s.empty, { backgroundColor: c.card, borderColor: c.border }]}>
              <Ionicons name="document-text-outline" size={30} color={c.green} />
              <Text style={[s.emptyTitle, { color: c.text }]}>No Circulars Found</Text>
              <Text style={{ color: c.muted, textAlign: 'center', fontSize: 12, lineHeight: 18 }}>{items.length === 0 ? 'এখনো কোনো যাচাইকৃত Circular যোগ করা হয়নি। Add Circular থেকে তথ্য যোগ করতে পারো।' : 'Search অথবা Filter পরিবর্তন করে আবার চেষ্টা করো।'}</Text>
              {isAdmin ? <Pressable onPress={() => router.push('/(tabs)/add')} style={s.emptyButton}><Text style={{ color: '#FFF', fontWeight: '800' }}>+ Add Circular</Text></Pressable> : null}
            </View>
          ) : <View style={s.cards}>{filtered.map(card)}</View>}
      </Animated.ScrollView>

      {statusTarget ? (
        <View style={s.backdrop}>
          <Pressable style={StyleSheet.absoluteFill} onPress={() => setStatusTarget(null)} />
          <View style={[s.modal, { backgroundColor: c.card, borderColor: c.border }]}>
            <Text style={[s.modalTitle, { color: c.text }]}>Update Application Status</Text>
            <Text numberOfLines={2} style={{ color: c.muted, fontSize: 12 }}>{statusTarget.postTitle}</Text>
            {STATUSES.map((x) => <Pressable key={x} disabled={saving} onPress={() => updateStatus(x)} style={[s.statusOption, { borderColor: c.border }]}>
              <Text style={{ color: c.text, fontWeight: '700' }}>{statusLabel(x)}</Text>
              {tracking[statusTarget.id]?.status === x ? <Ionicons name="checkmark-circle" size={18} color={c.green} /> : null}
            </Pressable>)}
            {saving ? <ActivityIndicator color={c.green} style={{ marginTop: 12 }} /> : null}
            <Pressable onPress={() => setStatusTarget(null)} style={{ padding: 12, alignItems: 'center' }}><Text style={{ color: c.muted, fontWeight: '700' }}>Cancel</Text></Pressable>
          </View>
        </View>
      ) : null}
    </View>
  );
}

const s = StyleSheet.create({
  screen: { flex: 1 },
  page: { width: '100%', maxWidth: 1440, alignSelf: 'center', paddingHorizontal: 20, paddingTop: 22, paddingBottom: 42 },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 14, marginBottom: 16 },
  brand: { flexDirection: 'row', alignItems: 'center', gap: 12, flex: 1, minWidth: 260 },
  logo: { width: 44, height: 44, borderRadius: 13, backgroundColor: '#059669', alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 21, fontWeight: '800', letterSpacing: -0.4 },
  tag: { color: '#047857', backgroundColor: '#ECFDF5', borderColor: '#A7F3D0', borderWidth: 1, borderRadius: 20, paddingHorizontal: 8, paddingVertical: 3, fontSize: 9, fontWeight: '800' },
  addButton: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 14, paddingVertical: 11, backgroundColor: '#059669', borderRadius: 11 },
  addText: { color: '#FFF', fontSize: 12, fontWeight: '800' },
  syncBar: { borderWidth: 1, borderRadius: 11, padding: 11, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 },
  dot: { width: 8, height: 8, borderRadius: 8 },
  error: { borderRadius: 10, padding: 11, marginBottom: 12 },
  kpis: { flexDirection: 'row', flexWrap: 'wrap', gap: 12, marginBottom: 16 },
  kpi: { flex: 1, flexBasis: 190, minHeight: 108, borderRadius: 15, borderWidth: 1, padding: 14, flexDirection: 'row', justifyContent: 'space-between' },
  kpiLabel: { fontSize: 9, fontWeight: '800', letterSpacing: 0.7 },
  kpiValue: { fontSize: 29, fontWeight: '800', marginTop: 5 },
  kpiIcon: { width: 36, height: 36, borderRadius: 11, alignItems: 'center', justifyContent: 'center' },
  filters: { borderRadius: 15, borderWidth: 1, padding: 14, marginBottom: 19, gap: 8 },
  searchBox: { minHeight: 42, flexDirection: 'row', alignItems: 'center', gap: 9, paddingHorizontal: 11, borderRadius: 10 },
  searchInput: { flex: 1, fontSize: 12, paddingVertical: 9 },
  filterTitle: { fontSize: 9, fontWeight: '800', letterSpacing: 0.8, marginTop: 3 },
  chips: { flexDirection: 'row', gap: 7, paddingVertical: 2 },
  chip: { borderWidth: 1, borderRadius: 9, paddingHorizontal: 10, paddingVertical: 7 },
  sortRow: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginTop: 4 },
  resultsHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 },
  sectionTitle: { fontSize: 18, fontWeight: '800' },
  newButton: { flexDirection: 'row', alignItems: 'center', gap: 3, paddingHorizontal: 10, paddingVertical: 7, borderRadius: 8 },
  cards: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', gap: 12 },
  card: { borderWidth: 1, borderRadius: 15, overflow: 'hidden' },
  cardBody: { padding: 14, gap: 9 },
  rowBetween: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 6 },
  grade: { borderRadius: 7, paddingHorizontal: 8, paddingVertical: 4, fontSize: 10, fontWeight: '800', overflow: 'hidden', maxWidth: '48%' },
  deadlineBadge: { borderRadius: 20, paddingHorizontal: 8, paddingVertical: 4, fontSize: 9, fontWeight: '800', overflow: 'hidden', maxWidth: '60%' },
  org: { fontSize: 10, fontWeight: '800' },
  post: { fontSize: 15, lineHeight: 21, fontWeight: '800', minHeight: 42 },
  dateRow: { flexDirection: 'row', gap: 8 },
  dateBox: { flex: 1, padding: 9, borderRadius: 9, minWidth: 0 },
  dateCaption: { fontSize: 9, fontWeight: '600' },
  dateValue: { fontSize: 11, fontWeight: '800', marginTop: 4 },
  examBadge: { fontSize: 9, fontWeight: '700', paddingHorizontal: 7, paddingVertical: 4, borderRadius: 6, overflow: 'hidden', maxWidth: '72%' },
  footer: { borderTopWidth: 1, paddingHorizontal: 12, paddingVertical: 10, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 7 },
  statusButton: { borderWidth: 1, borderRadius: 8, paddingHorizontal: 9, paddingVertical: 7 },
  loading: { paddingVertical: 50, alignItems: 'center' },
  empty: { borderWidth: 1, borderStyle: 'dashed', borderRadius: 16, padding: 28, alignItems: 'center', gap: 9 },
  emptyTitle: { fontSize: 16, fontWeight: '800' },
  emptyButton: { marginTop: 5, backgroundColor: '#059669', borderRadius: 9, paddingHorizontal: 14, paddingVertical: 10 },
  backdrop: { ...StyleSheet.absoluteFillObject, backgroundColor: '#020617AA', alignItems: 'center', justifyContent: 'center', padding: 20, zIndex: 20 },
  modal: { width: '100%', maxWidth: 420, borderWidth: 1, borderRadius: 16, padding: 18, elevation: 12 },
  modalTitle: { fontSize: 16, fontWeight: '800', marginBottom: 5 },
  statusOption: { borderWidth: 1, borderRadius: 9, padding: 12, marginTop: 8, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
});
