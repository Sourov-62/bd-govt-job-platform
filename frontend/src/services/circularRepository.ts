import {
  addDoc,
  collection,
  deleteDoc,
  doc,
  getDoc,
  getDocs,
  query,
  setDoc,
  updateDoc,
  where,
} from 'firebase/firestore';
import { circularsCollection, db } from '../config/firebase';
import { CircularDTO, PersonalTrackingDTO } from '../types/circular';

export const CircularRepository = {
  async getAllCirculars(includeDrafts = false): Promise<CircularDTO[]> {
    const source = includeDrafts
      ? circularsCollection
      : query(circularsCollection, where('publicationStatus', '==', 'published'));
    const snap = await getDocs(source);
    const items = snap.docs.map((d) => ({
      id: d.id,
      ...(d.data() as Omit<CircularDTO, 'id'>),
    }));
    return items.sort((a, b) =>
      (a.applyDeadline || '9999-12-31').localeCompare(b.applyDeadline || '9999-12-31')
    );
  },

  async getCircularById(id: string): Promise<CircularDTO | null> {
    const snap = await getDoc(doc(db, 'circulars', id));
    if (!snap.exists()) return null;
    return { id: snap.id, ...(snap.data() as Omit<CircularDTO, 'id'>) };
  },

  async createCircular(payload: Omit<CircularDTO, 'id'>): Promise<string> {
    const ref = await addDoc(circularsCollection, {
      ...payload,
      publicationStatus: payload.publicationStatus || 'draft',
      updatedAt: new Date().toISOString(),
    });
    return ref.id;
  },

  async updateCircular(id: string, payload: Partial<Omit<CircularDTO, 'id'>>): Promise<void> {
    await updateDoc(doc(db, 'circulars', id), {
      ...payload,
      updatedAt: new Date().toISOString(),
    });
  },

  async deleteCircular(id: string): Promise<void> {
    await deleteDoc(doc(db, 'circulars', id));
  },

  async getAllPersonalTracking(
    uid: string
  ): Promise<Record<string, PersonalTrackingDTO>> {
    const trackedCollection = collection(db, 'users', uid, 'trackedCirculars');
    const snap = await getDocs(trackedCollection);
    const map: Record<string, PersonalTrackingDTO> = {};
    snap.forEach((d) => {
      map[d.id] = d.data() as PersonalTrackingDTO;
    });
    return map;
  },

  async getPersonalTracking(
    uid: string,
    circularId: string
  ): Promise<PersonalTrackingDTO | null> {
    const snap = await getDoc(
      doc(db, 'users', uid, 'trackedCirculars', circularId)
    );
    return snap.exists() ? (snap.data() as PersonalTrackingDTO) : null;
  },

  async savePersonalTracking(
    uid: string,
    circularId: string,
    patch: Partial<PersonalTrackingDTO>
  ): Promise<void> {
    const ref = doc(db, 'users', uid, 'trackedCirculars', circularId);
    await setDoc(
      ref,
      {
        circularId,
        status: 'Not Applied',
        notes: '',
        ...patch,
        updatedAt: new Date().toISOString(),
      },
      { merge: true }
    );
  },
};
