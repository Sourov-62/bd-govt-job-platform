import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator, ScrollView, StyleSheet, Text, TextInput,
  TouchableOpacity, View,
} from 'react-native';
import { useAuth } from '../../src/context/AuthContext';
import { useAppSettings } from '../../src/context/AppSettingsContext';
import { CircularRepository } from '../../src/services/circularRepository';
import { CircularCategory, CircularDTO, PublicationStatus } from '../../src/types/circular';

const CATEGORIES: CircularCategory[] = ['9th-10th', 'Bank', 'Petrobangla', 'BCS-NonCadre', 'Other'];

export default function AdminCircularScreen() {
  const { user, isAdmin, loading: authLoading } = useAuth();
  const { isDark } = useAppSettings();
  const [items, setItems] = useState<CircularDTO[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [organization, setOrganization] = useState('');
  const [postTitle, setPostTitle] = useState('');
  const [category, setCategory] = useState<CircularCategory>('Other');
  const [grade, setGrade] = useState('');
  const [releaseDate, setReleaseDate] = useState('');
  const [applyStartDate, setApplyStartDate] = useState('');
  const [applyDeadline, setApplyDeadline] = useState('');
  const [examDate, setExamDate] = useState('');
  const [examType, setExamType] = useState('');
  const [syllabus, setSyllabus] = useState('');
  const [sourceUrl, setSourceUrl] = useState('');
  const [publicationStatus, setPublicationStatus] = useState<PublicationStatus>('draft');

  const dark = isDark;
  const colors = {
    bg: dark ? '#0F172A' : '#F8FAFC',
    card: dark ? '#1E293B' : '#FFFFFF',
    text: dark ? '#F8FAFC' : '#0F172A',
    muted: dark ? '#94A3B8' : '#64748B',
    border: dark ? '#334155' : '#CBD5E1',
    blue: '#2563EB',
    red: '#DC2626',
    green: '#059669',
  };

  const load = useCallback(async () => {
    if (!isAdmin) return;
    setLoading(true);
    setError('');
    try {
      setItems(await CircularRepository.getAllCirculars(true));
    } catch (e: any) {
      setError(e?.message || 'সার্কুলার লোড করা যায়নি।');
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => { load(); }, [load]);

  const resetForm = () => {
    setEditingId(null);
    setOrganization(''); setPostTitle(''); setCategory('Other'); setGrade('');
    setReleaseDate(''); setApplyStartDate(''); setApplyDeadline('');
    setExamDate(''); setExamType(''); setSyllabus(''); setSourceUrl('');
    setPublicationStatus('draft');
  };

  const edit = (item: CircularDTO) => {
    setEditingId(item.id);
    setOrganization(item.organization || '');
    setPostTitle(item.postTitle || '');
    setCategory(item.category || 'Other');
    setGrade(item.grade || '');
    setReleaseDate(item.releaseDate || '');
    setApplyStartDate(item.applyStartDate || '');
    setApplyDeadline(item.applyDeadline || '');
    setExamDate(item.examDate || '');
    setExamType(item.examType || '');
    setSyllabus(item.syllabus || '');
    setSourceUrl(item.sourceUrl || '');
    setPublicationStatus(item.publicationStatus || 'published');
  };

  const save = async () => {
    if (!organization.trim() || !postTitle.trim()) {
      setError('প্রতিষ্ঠানের নাম ও পদের নাম আবশ্যক।');
      return;
    }
    if (sourceUrl.trim() && !/^https?:\/\//i.test(sourceUrl.trim())) {
      setError('Official source URL অবশ্যই http:// অথবা https:// দিয়ে শুরু হবে।');
      return;
    }
    setSaving(true); setError('');
    const payload = {
      organization: organization.trim(), postTitle: postTitle.trim(), category,
      publicationStatus, grade: grade.trim(), releaseDate: releaseDate.trim(),
      applyStartDate: applyStartDate.trim(), applyDeadline: applyDeadline.trim(),
      examDate: examDate.trim(), examType: examType.trim(),
      syllabus: syllabus.trim(), sourceUrl: sourceUrl.trim(),
    };
    try {
      if (editingId) await CircularRepository.updateCircular(editingId, payload);
      else await CircularRepository.createCircular(payload);
      resetForm();
      await load();
    } catch (e: any) {
      setError(e?.message || 'Save failed. Admin access ও Firestore Rules পরীক্ষা করুন।');
    } finally { setSaving(false); }
  };

  const changeStatus = async (item: CircularDTO, next: PublicationStatus) => {
    try {
      await CircularRepository.updateCircular(item.id, { publicationStatus: next });
      await load();
    } catch (e: any) { setError(e?.message || 'Status update failed.'); }
  };

  const migrateOld = async () => {
    setSaving(true); setError('');
    try {
      const oldItems = items.filter((item) => !item.publicationStatus);
      for (const item of oldItems) {
        await CircularRepository.updateCircular(item.id, { publicationStatus: 'published' });
      }
      await load();
      setError(oldItems.length ? oldItems.length + 'টি পুরোনো circular published হিসেবে migrate হয়েছে।' : 'Migration প্রয়োজন এমন পুরোনো circular নেই।');
    } catch (e: any) {
      setError(e?.message || 'Migration failed. Existing document fields যাচাই করুন।');
    } finally { setSaving(false); }
  };

  const remove = async (id: string) => {
    try {
      await CircularRepository.deleteCircular(id);
      setDeleteId(null);
      await load();
    } catch (e: any) { setError(e?.message || 'Delete failed.'); }
  };

  if (authLoading) return <View style={[styles.center, { backgroundColor: colors.bg }]}><ActivityIndicator /></View>;
  if (!user || !isAdmin) return (
    <View style={[styles.center, { backgroundColor: colors.bg, padding: 24 }]}>
      <Text style={{ color: colors.text, fontSize: 20, fontWeight: '800', marginBottom: 8 }}>Admin access required</Text>
      <Text style={{ color: colors.muted, textAlign: 'center' }}>
        এই প্যানেল শুধু অনুমোদিত administrator ব্যবহার করতে পারবেন। Admin account দিয়ে sign in করুন।
      </Text>
    </View>
  );

  const field = (value: string, setter: (v: string) => void, placeholder: string, multiline = false) => (
    <TextInput value={value} onChangeText={setter} placeholder={placeholder}
      placeholderTextColor={colors.muted} multiline={multiline}
      style={[styles.input, { color: colors.text, borderColor: colors.border, backgroundColor: colors.bg }, multiline && { minHeight: 76, textAlignVertical: 'top' }]} />
  );

  return (
    <ScrollView style={{ flex: 1, backgroundColor: colors.bg }} contentContainerStyle={styles.page}>
      <Text style={[styles.title, { color: colors.text }]}>Circular Administration</Text>
      <Text style={{ color: colors.muted, marginBottom: 16 }}>Create, edit, publish, unpublish and remove official job circulars.</Text>
      {error ? <Text style={[styles.notice, { color: colors.blue, backgroundColor: colors.card }]}>{error}</Text> : null}

      <View style={[styles.card, { backgroundColor: colors.card, borderColor: colors.border }]}>
        <Text style={[styles.section, { color: colors.text }]}>{editingId ? 'Edit Circular' : 'Add New Circular'}</Text>
        {field(organization, setOrganization, 'Organization name *')}
        {field(postTitle, setPostTitle, 'Post / position title *')}
        <Text style={[styles.label, { color: colors.muted }]}>Category</Text>
        <View style={styles.chips}>
          {CATEGORIES.map((item) => (
            <TouchableOpacity key={item} onPress={() => setCategory(item)}
              style={[styles.chip, { borderColor: category === item ? colors.blue : colors.border, backgroundColor: category === item ? colors.blue : colors.bg }]}>
              <Text style={{ color: category === item ? '#FFF' : colors.text, fontSize: 12 }}>{item}</Text>
            </TouchableOpacity>
          ))}
        </View>
        {field(grade, setGrade, 'Grade (e.g. 9th Grade)')}
        {field(releaseDate, setReleaseDate, 'Circular release date (YYYY-MM-DD)')}
        {field(applyStartDate, setApplyStartDate, 'Application start date (YYYY-MM-DD)')}
        {field(applyDeadline, setApplyDeadline, 'Application deadline (YYYY-MM-DD)')}
        {field(examDate, setExamDate, 'Exam date (YYYY-MM-DD)')}
        {field(examType, setExamType, 'Exam type (MCQ / Written / Viva)')}
        {field(syllabus, setSyllabus, 'Syllabus and marks distribution', true)}
        {field(sourceUrl, setSourceUrl, 'Official circular / PDF URL')}
        <Text style={[styles.label, { color: colors.muted }]}>Publication</Text>
        <View style={styles.chips}>
          {(['draft', 'published'] as PublicationStatus[]).map((status) => (
            <TouchableOpacity key={status} onPress={() => setPublicationStatus(status)}
              style={[styles.chip, { borderColor: publicationStatus === status ? colors.green : colors.border, backgroundColor: publicationStatus === status ? colors.green : colors.bg }]}>
              <Text style={{ color: publicationStatus === status ? '#FFF' : colors.text, fontWeight: '700' }}>{status.toUpperCase()}</Text>
            </TouchableOpacity>
          ))}
        </View>
        <TouchableOpacity disabled={saving} onPress={save} style={[styles.primary, { backgroundColor: colors.blue, opacity: saving ? 0.6 : 1 }]}>
          <Text style={styles.primaryText}>{saving ? 'Saving...' : editingId ? 'Update Circular' : 'Save Circular'}</Text>
        </TouchableOpacity>
        {editingId ? <TouchableOpacity onPress={resetForm} style={styles.secondary}><Text style={{ color: colors.text }}>Cancel edit</Text></TouchableOpacity> : null}
      </View>

      <View style={styles.listHeader}>
        <Text style={[styles.section, { color: colors.text }]}>All Circulars ({items.length})</Text>
        <TouchableOpacity onPress={load}><Text style={{ color: colors.blue, fontWeight: '700' }}>Refresh</Text></TouchableOpacity>
      </View>
      {items.some((item) => !item.publicationStatus) ? (
        <TouchableOpacity disabled={saving} onPress={migrateOld} style={[styles.secondary, { backgroundColor: colors.card, borderColor: colors.border }]}>
          <Text style={{ color: colors.text, fontWeight: '700' }}>Migrate old circulars to Published</Text>
        </TouchableOpacity>
      ) : null}
      {loading ? <ActivityIndicator style={{ margin: 20 }} /> : items.map((item) => (
        <View key={item.id} style={[styles.item, { backgroundColor: colors.card, borderColor: colors.border }]}>
          <Text style={[styles.itemTitle, { color: colors.text }]}>{item.organization}</Text>
          <Text style={{ color: colors.muted, marginBottom: 8 }}>{item.postTitle} · {item.grade || item.category}</Text>
          <Text style={{ color: item.publicationStatus === 'published' ? colors.green : colors.muted, fontWeight: '800', fontSize: 11 }}>
            {(item.publicationStatus || 'LEGACY / NOT MIGRATED').toUpperCase()}
          </Text>
          <View style={styles.actions}>
            <TouchableOpacity onPress={() => edit(item)}><Text style={{ color: colors.blue, fontWeight: '700' }}>Edit</Text></TouchableOpacity>
            <TouchableOpacity onPress={() => changeStatus(item, item.publicationStatus === 'published' ? 'draft' : 'published')}>
              <Text style={{ color: colors.green, fontWeight: '700' }}>{item.publicationStatus === 'published' ? 'Unpublish' : 'Publish'}</Text>
            </TouchableOpacity>
            <TouchableOpacity onPress={() => setDeleteId(item.id)}><Text style={{ color: colors.red, fontWeight: '700' }}>Delete</Text></TouchableOpacity>
          </View>
          {deleteId === item.id ? (
            <View style={[styles.confirm, { backgroundColor: colors.bg }]}>
              <Text style={{ color: colors.text, marginBottom: 8 }}>এই circular স্থায়ীভাবে delete করবেন?</Text>
              <View style={styles.actions}>
                <TouchableOpacity onPress={() => remove(item.id)}><Text style={{ color: colors.red, fontWeight: '800' }}>Confirm delete</Text></TouchableOpacity>
                <TouchableOpacity onPress={() => setDeleteId(null)}><Text style={{ color: colors.muted }}>Cancel</Text></TouchableOpacity>
              </View>
            </View>
          ) : null}
        </View>
      ))}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: { padding: 16, paddingTop: 42, paddingBottom: 48, maxWidth: 920, width: '100%', alignSelf: 'center' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 23, fontWeight: '900', marginBottom: 4 },
  section: { fontSize: 17, fontWeight: '800' },
  card: { borderWidth: 1, borderRadius: 14, padding: 14, marginBottom: 22 },
  input: { borderWidth: 1, borderRadius: 9, padding: 11, marginTop: 8, fontSize: 14 },
  label: { marginTop: 12, fontSize: 12, fontWeight: '700' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 7, marginTop: 8, marginBottom: 6 },
  chip: { paddingHorizontal: 10, paddingVertical: 8, borderRadius: 20, borderWidth: 1 },
  primary: { padding: 14, borderRadius: 10, alignItems: 'center', marginTop: 14 },
  primaryText: { color: '#FFF', fontWeight: '800' },
  secondary: { padding: 12, borderRadius: 10, borderWidth: 1, alignItems: 'center', marginTop: 8 },
  notice: { padding: 10, borderRadius: 8, marginBottom: 12, fontSize: 12 },
  listHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 },
  item: { borderWidth: 1, borderRadius: 12, padding: 13, marginBottom: 10 },
  itemTitle: { fontSize: 15, fontWeight: '800' },
  actions: { flexDirection: 'row', gap: 20, marginTop: 12, flexWrap: 'wrap' },
  confirm: { padding: 10, borderRadius: 8, marginTop: 10 },
});
