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
import { CircularRepository } from '../../src/services/circularRepository';
import { parseCircularWithGemini } from '../../src/services/geminiParser';
import { scheduleReminder } from '../../src/services/notifications';
import { CircularCategory } from '../../src/types/circular';
import { useAppSettings } from '../../src/context/AppSettingsContext';
import { useAuth } from '../../src/context/AuthContext';

export default function AddCircularScreen() {
  const { isDark, t } = useAppSettings();
  const { user, profile } = useAuth();

  const [geminiApiKey, setGeminiApiKey] = useState('');
  const [rawText, setRawText] = useState('');
  const [parsing, setParsing] = useState(false);

  const [organization, setOrganization] = useState('');
  const [postTitle, setPostTitle] = useState('');
  const [category, setCategory] = useState<CircularCategory>('9th-10th');
  const [grade, setGrade] = useState('');
  const [releaseDate, setReleaseDate] = useState('');
  const [applyDeadline, setApplyDeadline] = useState('');
  const [admitCardDate, setAdmitCardDate] = useState('');
  const [examDate, setExamDate] = useState('');
  const [examType, setExamType] = useState('');
  const [syllabus, setSyllabus] = useState('');

  const handleExtract = async () => {
    if (!geminiApiKey.trim() || !rawText.trim()) {
      Alert.alert('Missing Input', 'Gemini API Key এবং সার্কুলার টেক্সট দিন।');
      return;
    }
    setParsing(true);
    try {
      const parsed = await parseCircularWithGemini(rawText, geminiApiKey.trim());
      setOrganization(parsed.organization || '');
      setPostTitle(parsed.postTitle || '');
      if (parsed.category) setCategory(parsed.category);
      setGrade(parsed.grade || '');
      setReleaseDate(parsed.releaseDate || '');
      setApplyDeadline(parsed.applyDeadline || '');
      setAdmitCardDate(parsed.admitCardDate || '');
      setExamDate(parsed.examDate || '');
      setExamType(parsed.examType || '');
      setSyllabus(parsed.syllabus || '');
    } catch (err: any) {
      Alert.alert('AI Parse Error', err?.message || 'Could not parse circular.');
    } finally {
      setParsing(false);
    }
  };

  const handleSave = async () => {
    if (!user) {
      Alert.alert(
        'Login required',
        'সার্কুলার যোগ করতে Profile ট্যাব থেকে আগে লগইন করুন।'
      );
      return;
    }

    if (!organization.trim() || !postTitle.trim()) {
      Alert.alert('Required', 'প্রতিষ্ঠানের নাম ও পদের নাম দিন।');
      return;
    }

    try {
      const circularId = await CircularRepository.createCircular({
        organization: organization.trim(),
        postTitle: postTitle.trim(),
        category,
        grade: grade.trim(),
        releaseDate: releaseDate.trim(),
        applyDeadline: applyDeadline.trim(),
        admitCardDate: admitCardDate.trim(),
        examDate: examDate.trim(),
        examType: examType.trim(),
        syllabus: syllabus.trim(),
      });

      const daysBefore = profile?.reminderDaysBefore ?? 1;
      if (admitCardDate.trim()) {
        await scheduleReminder(
          `Admit Card: ${organization}`,
          `${postTitle} — অ্যাডমিট কার্ডের তারিখ: ${admitCardDate}`,
          admitCardDate.trim(),
          daysBefore
        );
      }
      if (examDate.trim()) {
        await scheduleReminder(
          `Exam Reminder: ${organization}`,
          `${postTitle} (${examType || 'Exam'}) — পরীক্ষার তারিখ: ${examDate}`,
          examDate.trim(),
          daysBefore
        );
      }

      if (user) {
        await CircularRepository.savePersonalTracking(user.uid, circularId, {
          status: 'Not Applied',
          notes: '',
          admitCardDate: admitCardDate.trim(),
          examDate: examDate.trim(),
        });
      }

      Alert.alert('Saved', 'সার্কুলার সেভ হয়েছে।');
      setPostTitle('');
      setRawText('');
    } catch (err: any) {
      Alert.alert('Save Error', err?.message || 'Failed to save circular.');
    }
  };

  const bg = isDark ? '#0F172A' : '#F8FAFC';
  const cardBg = isDark ? '#1E293B' : '#FFFFFF';
  const textPrimary = isDark ? '#F8FAFC' : '#0F172A';
  const textMuted = isDark ? '#94A3B8' : '#64748B';
  const borderCol = isDark ? '#334155' : '#CBD5E1';

  return (
    <ScrollView
      style={[styles.container, { backgroundColor: bg }]}
      contentContainerStyle={{ paddingBottom: 40 }}
    >
      <Text style={[styles.title, { color: textPrimary }]}>{t.addCircular}</Text>

      <TextInput
        value={geminiApiKey}
        onChangeText={setGeminiApiKey}
        placeholder="Gemini API Key"
        placeholderTextColor={textMuted}
        secureTextEntry
        style={[styles.input, { backgroundColor: cardBg, color: textPrimary, borderColor: borderCol }]}
      />

      <TextInput
        value={rawText}
        onChangeText={setRawText}
        placeholder="সার্কুলারের নোটিশ বা টেক্সট পেস্ট করুন..."
        placeholderTextColor={textMuted}
        multiline
        numberOfLines={4}
        style={[
          styles.input,
          { backgroundColor: cardBg, color: textPrimary, borderColor: borderCol, height: 100 },
        ]}
      />

      <TouchableOpacity style={styles.aiBtn} onPress={handleExtract} disabled={parsing}>
        <Text style={styles.btnText}>
          {parsing ? 'Extracting...' : t.extractWithAi}
        </Text>
      </TouchableOpacity>

      {[
        { val: organization, set: setOrganization, ph: 'Organization (e.g. Petrobangla, Bank)' },
        { val: postTitle, set: setPostTitle, ph: 'Post Name (পদের নাম)' },
        { val: grade, set: setGrade, ph: 'Grade (e.g. 9th Grade / 10th Grade)' },
        { val: releaseDate, set: setReleaseDate, ph: 'Release Date (YYYY-MM-DD)' },
        { val: applyDeadline, set: setApplyDeadline, ph: 'Application Deadline (YYYY-MM-DD)' },
        { val: admitCardDate, set: setAdmitCardDate, ph: 'Admit Card Date (YYYY-MM-DD)' },
        { val: examDate, set: setExamDate, ph: 'Exam Date (YYYY-MM-DD)' },
        { val: examType, set: setExamType, ph: 'Exam Type (MCQ + Written + Viva)' },
      ].map((f, idx) => (
        <TextInput
          key={idx}
          value={f.val}
          onChangeText={f.set}
          placeholder={f.ph}
          placeholderTextColor={textMuted}
          style={[styles.input, { backgroundColor: cardBg, color: textPrimary, borderColor: borderCol }]}
        />
      ))}

      <TextInput
        value={syllabus}
        onChangeText={setSyllabus}
        placeholder="Syllabus & Marks Distribution"
        placeholderTextColor={textMuted}
        multiline
        numberOfLines={4}
        style={[
          styles.input,
          { backgroundColor: cardBg, color: textPrimary, borderColor: borderCol, height: 90 },
        ]}
      />

      <TouchableOpacity style={styles.saveBtn} onPress={handleSave}>
        <Text style={styles.btnText}>{t.save}</Text>
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, paddingTop: 48, paddingHorizontal: 16 },
  title: { fontSize: 20, fontWeight: '700', marginBottom: 12 },
  input: {
    borderWidth: 1,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    marginBottom: 10,
    fontSize: 14,
  },
  aiBtn: {
    backgroundColor: '#7C3AED',
    padding: 12,
    borderRadius: 10,
    alignItems: 'center',
    marginBottom: 14,
  },
  saveBtn: {
    backgroundColor: '#16A34A',
    padding: 14,
    borderRadius: 10,
    alignItems: 'center',
    marginTop: 6,
  },
  btnText: { color: '#FFFFFF', fontWeight: '700', fontSize: 14 },
});
