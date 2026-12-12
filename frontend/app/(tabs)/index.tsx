import React, { useCallback, useMemo, useState } from 'react';
import {
  View,
  Text,
  TextInput,
  FlatList,
  TouchableOpacity,
  StyleSheet,
} from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { CircularRepository } from '../../src/services/circularRepository';
import { CircularDTO, PersonalTrackingDTO } from '../../src/types/circular';
import { useAppSettings } from '../../src/context/AppSettingsContext';
import { useAuth } from '../../src/context/AuthContext';

function daysRemaining(dateStr?: string): number | null {
  if (!dateStr) return null;
  const target = new Date(`${dateStr}T23:59:59`);
  if (Number.isNaN(target.getTime())) return null;
  return Math.ceil((target.getTime() - Date.now()) / (1000 * 60 * 60 * 24));
}

export default function DashboardScreen() {
  const router = useRouter();
  const { user } = useAuth();
  const { isDark, t } = useAppSettings();

  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('ALL');
  const [items, setItems] = useState<CircularDTO[]>([]);
  const [trackingMap, setTrackingMap] = useState<Record<string, PersonalTrackingDTO>>({});
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const circulars = await CircularRepository.getAllCirculars();
      setItems(circulars);
      if (user) {
        const tracked = await CircularRepository.getAllPersonalTracking(user.uid);
        setTrackingMap(tracked);
      } else {
        setTrackingMap({});
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useFocusEffect(
    useCallback(() => {
      load();
    }, [user])
  );

  const categories = [
    { key: 'ALL', label: t.all },
    { key: '9th-10th', label: t.grade9_10 },
    { key: 'Bank', label: t.bank },
    { key: 'Petrobangla', label: t.petrobangla },
    { key: 'BCS-NonCadre', label: t.bcsNonCadre },
  ];

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return items.filter((item) => {
      const catOk = category === 'ALL' || item.category === category;
      const searchOk =
        !q ||
        item.organization.toLowerCase().includes(q) ||
        item.postTitle.toLowerCase().includes(q) ||
        (item.grade || '').toLowerCase().includes(q);
      return catOk && searchOk;
    });
  }, [items, category, search]);

  const bg = isDark ? '#0F172A' : '#F8FAFC';
  const cardBg = isDark ? '#1E293B' : '#FFFFFF';
  const textPrimary = isDark ? '#F8FAFC' : '#0F172A';
  const textMuted = isDark ? '#94A3B8' : '#64748B';
  const borderCol = isDark ? '#334155' : '#E2E8F0';

  return (
    <View style={[styles.container, { backgroundColor: bg }]}>
      <Text style={[styles.headerTitle, { color: textPrimary }]}>{t.appTitle}</Text>

      <TextInput
        value={search}
        onChangeText={setSearch}
        placeholder="Search post, org, grade..."
        placeholderTextColor={textMuted}
        style={[
          styles.searchInput,
          { backgroundColor: cardBg, color: textPrimary, borderColor: borderCol },
        ]}
      />

      <View style={styles.chipRow}>
        {categories.map((cat) => {
          const active = category === cat.key;
          return (
            <TouchableOpacity
              key={cat.key}
              onPress={() => setCategory(cat.key)}
              style={[
                styles.chip,
                {
                  backgroundColor: active ? '#2563EB' : cardBg,
                  borderColor: active ? '#2563EB' : borderCol,
                },
              ]}
            >
              <Text
                style={{
                  color: active ? '#FFFFFF' : textPrimary,
                  fontWeight: '600',
                  fontSize: 12,
                }}
              >
                {cat.label}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>

      <FlatList
        data={filtered}
        keyExtractor={(item) => item.id}
        refreshing={loading}
        onRefresh={load}
        contentContainerStyle={{ paddingBottom: 32 }}
        renderItem={({ item }) => {
          const rem = daysRemaining(item.applyDeadline);
          const personal = trackingMap[item.id];
          const exam = personal?.examDate || item.examDate || 'TBA';
          const statusText = personal?.status || 'Not Applied';

          return (
            <TouchableOpacity
              onPress={() => router.push(`/circular/${item.id}`)}
              style={[styles.card, { backgroundColor: cardBg, borderColor: borderCol }]}
            >
              <View style={styles.cardTop}>
                <Text style={{ color: '#3B82F6', fontSize: 12, fontWeight: '700' }}>
                  {item.organization} {item.grade ? `• ${item.grade}` : ''}
                </Text>
                {rem !== null && (
                  <Text
                    style={[
                      styles.badge,
                      {
                        backgroundColor: rem <= 3 ? '#FEE2E2' : '#DBEAFE',
                        color: rem <= 3 ? '#B91C1C' : '#1D4ED8',
                      },
                    ]}
                  >
                    {rem >= 0 ? `${t.deadlineIn}: ${rem} ${t.days}` : 'Closed'}
                  </Text>
                )}
              </View>

              <Text style={[styles.postTitle, { color: textPrimary }]}>
                {item.postTitle}
              </Text>
              <Text style={{ color: textMuted, fontSize: 12 }}>
                My Status: {statusText} • {t.examDate}: {exam}
              </Text>
            </TouchableOpacity>
          );
        }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, paddingTop: 48, paddingHorizontal: 16 },
  headerTitle: { fontSize: 22, fontWeight: '700', marginBottom: 12 },
  searchInput: {
    borderWidth: 1,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 10,
    fontSize: 14,
    marginBottom: 12,
  },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 14 },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 20, borderWidth: 1 },
  card: { borderWidth: 1, borderRadius: 14, padding: 14, marginBottom: 12 },
  cardTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 6,
  },
  badge: {
    fontSize: 11,
    fontWeight: '700',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8,
    overflow: 'hidden',
  },
  postTitle: { fontSize: 16, fontWeight: '700', marginBottom: 6 },
});
