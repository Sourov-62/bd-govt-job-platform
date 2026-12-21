import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  ScrollView,
  StyleSheet,
  Alert,
  Linking,
} from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import { CircularRepository } from '../../src/services/circularRepository';
import { ApplicationStatus, CircularDTO } from '../../src/types/circular';
import { useAppSettings } from '../../src/context/AppSettingsContext';
import { useAuth } from '../../src/context/AuthContext';
import { scheduleReminder } from '../../src/services/notifications';

const STATUS_LIST: ApplicationStatus[] = [
  'Not Applied',
  'Applied',
  'Admit Downloaded',
  'Exam Done',
];

export default function CircularDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { user, profile } = useAuth();
  const { isDark, t } = useAppSettings();

  const [circular, setCircular] = useState<CircularDTO | null>(null);
  const [status, setStatus] = useState<ApplicationStatus>('Not Applied');
  const [admitCardDate, setAdmitCardDate] = useState('');
  const [examDate, setExamDate] = useState('');
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!id) return;
    (async () => {
      try {
        const c = await CircularRepository.getCircularById(id);
        setCircular(c);
        setAdmitCardDate(c?.admitCardDate || '');
        setExamDate(c?.examDate || '');

        if (user) {
          const personal = await CircularRepository.getPersonalTracking(user.uid, id);
          if (personal) {
            setStatus(personal.status);
            setNotes(personal.notes || '');
            if (personal.admitCardDate) setAdmitCardDate(personal.admitCardDate);
            if (personal.examDate) setExamDate(personal.examDate);
          }
        }
      } catch (error) {
        console.error('Could not load circular details or personal tracking:', error);
        setCircular(null);
      } finally {
        setLoading(false);
      }
    })();
  }, [id, user]);

  const handleSavePersonal = async () => {
    if (!id || !circular) return;
    try {
      if (user) {
        await CircularRepository.savePersonalTracking(user.uid, id, {
          status,
          notes: notes.trim(),
          admitCardDate: admitCardDate.trim(),
          examDate: examDate.trim(),
        });
      }

      const daysBefore = profile?.reminderDaysBefore ?? 1;
      if (admitCardDate.trim()) {
        await scheduleReminder(
          `Admit Card: ${circular.organization}`,
          `${circular.postTitle} — অ্যাডমিট কার্ডের তারিখ: ${admitCardDate}`,
          admitCardDate.trim(),
          daysBefore
        );
      }
      if (examDate.trim()) {
        await scheduleReminder(
          `Exam Reminder: ${circular.organization}`,
          `${circular.postTitle} — পরীক্ষার তারিখ: ${examDate}`,
          examDate.trim(),
          daysBefore
        );
      }

      Alert.alert(
        'Saved',
        user
          ? 'তোমার পার্সোনাল ট্র্যাকিং ও রিমাইন্ডার সেভ হয়েছে।'
          : 'রিমাইন্ডার সেট হয়েছে (ক্লাউডে পার্সোনাল ট্র্যাকিং সেভ করতে Profile ট্যাবে লগইন করো)।'
      );
    } catch (e: any) {
      Alert.alert('Error', e?.message || 'Save failed');
    }
  };

  const bg = isDark ? '#0F172A' : '#F8FAFC';
  const cardBg = isDark ? '#1E293B' : '#FFFFFF';
  const textPrimary = isDark ? '#F8FAFC' : '#0F172A';
  const textMuted = isDark ? '#94A3B8' : '#64748B';
  const borderCol = isDark ? '#334155' : '#CBD5E1';

  if (loading) {
    return (
      <View style={[styles.center, { backgroundColor: bg }]}>
        <Text style={{ color: textMuted }}>Loading...</Text>
      </View>
    );
  }

  if (!circular) {
    return (
      <View style={[styles.center, { backgroundColor: bg }]}>
        <Text style={{ color: textMuted }}>Circular not found.</Text>
      </View>
    );
  }

  return (
    <ScrollView
      style={[styles.container, { backgroundColor: bg }]}
      contentContainerStyle={{ paddingBottom: 40 }}
    >
      <View style={[styles.card, { backgroundColor: cardBg, borderColor: borderCol }]}>
        <Text style={{ color: '#3B82F6', fontWeight: '700', fontSize: 13 }}>
          {circular.organization} {circular.grade ? `• ${circular.grade}` : ''}
        </Text>
        <Text style={[styles.title, { color: textPrimary }]}>{circular.postTitle}</Text>
        <Text style={{ color: textMuted, fontSize: 12, marginTop: 4 }}>
          Deadline: {circular.applyDeadline || 'N/A'} • {t.examType}: {circular.examType || 'TBA'}
        </Text>
      </View>

      <Text style={[styles.label, { color: textPrimary }]}>My Application Status</Text>
      <View style={styles.row}>
        {STATUS_LIST.map((st) => {
          const active = status === st;
          return (
            <TouchableOpacity
              key={st}
              onPress={() => setStatus(st)}
              style={[
                styles.chip,
                {
                  backgroundColor: active ? '#2563EB' : cardBg,
                  borderColor: active ? '#2563EB' : borderCol,
                },
              ]}
            >
              <Text style={{ color: active ? '#FFFFFF' : textPrimary, fontSize: 12, fontWeight: '600' }}>
                {st}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>

      <Text style={[styles.label, { color: textPrimary }]}>{t.admitCard} Date</Text>
      <TextInput
        value={admitCardDate}
        onChangeText={setAdmitCardDate}
        placeholder="YYYY-MM-DD"
        placeholderTextColor={textMuted}
        style={[styles.input, { backgroundColor: cardBg, color: textPrimary, borderColor: borderCol }]}
      />

      <Text style={[styles.label, { color: textPrimary }]}>{t.examDate}</Text>
      <TextInput
        value={examDate}
        onChangeText={setExamDate}
        placeholder="YYYY-MM-DD"
        placeholderTextColor={textMuted}
        style={[styles.input, { backgroundColor: cardBg, color: textPrimary, borderColor: borderCol }]}
      />

      <Text style={[styles.label, { color: textPrimary }]}>{t.syllabus}</Text>
      <View style={[styles.card, { backgroundColor: cardBg, borderColor: borderCol }]}>
        <Text style={{ color: textPrimary, fontSize: 13, lineHeight: 20 }}>
          {circular.syllabus || 'No syllabus details available.'}
        </Text>
      </View>

      {circular.sourceUrl ? (
        <TouchableOpacity onPress={() => Linking.openURL(circular.sourceUrl!)}
          style={[styles.card, { backgroundColor: cardBg, borderColor: borderCol }]}>
          <Text style={{ color: '#2563EB', fontWeight: '700' }}>Open Official Circular / PDF</Text>
          <Text numberOfLines={2} style={{ color: textMuted, fontSize: 11, marginTop: 4 }}>{circular.sourceUrl}</Text>
        </TouchableOpacity>
      ) : null}

      <Text style={[styles.label, { color: textPrimary }]}>
        Personal Notes (Roll, Exam Center, Application Reference)
      </Text>
      <TextInput
        value={notes}
        onChangeText={setNotes}
        placeholder="Write your personal notes..."
        placeholderTextColor={textMuted}
        multiline
        numberOfLines={3}
        style={[
          styles.input,
          { backgroundColor: cardBg, color: textPrimary, borderColor: borderCol, height: 80 },
        ]}
      />

      <TouchableOpacity style={styles.btn} onPress={handleSavePersonal}>
        <Text style={styles.btnText}>Save Personal Tracking & Reminder</Text>
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 16 },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  card: { borderWidth: 1, borderRadius: 12, padding: 14, marginBottom: 14 },
  title: { fontSize: 18, fontWeight: '700', marginTop: 4 },
  label: { fontSize: 13, fontWeight: '700', marginBottom: 6 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 14 },
  chip: { paddingHorizontal: 10, paddingVertical: 7, borderRadius: 18, borderWidth: 1 },
  input: {
    borderWidth: 1,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    marginBottom: 12,
    fontSize: 14,
  },
  btn: {
    backgroundColor: '#2563EB',
    padding: 14,
    borderRadius: 10,
    alignItems: 'center',
    marginTop: 6,
  },
  btnText: { color: '#FFFFFF', fontWeight: '700', fontSize: 14 },
});
