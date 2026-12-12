import {
  addDoc,
  doc,
  getDoc,
  getDocs,
  orderBy,
  query,
  setDoc,
} from 'firebase/firestore';
import { circularsCollection, db } from '../config/firebase';
import { CircularDTO, PersonalTrackingDTO } from '../types/circular';

export const CircularRepository = {
  async getAllCirculars(): Promise<CircularDTO[]> {
    const q = query(circularsCollection, orderBy('applyDeadline', 'asc'));
    const snap = await getDocs(q);
    return snap.docs.map((d) => ({
      id: d.id,
      ...(d.data() as Omit<CircularDTO, 'id'>),
    }));
  },

  async getCircularById(id: string): Promise<CircularDTO | null> {
    const snap = await getDoc(doc(db, 'circulars', id));
    if (!snap.exists()) return null;
    return { id: snap.id, ...(snap.data() as Omit<CircularDTO, 'id'>) };
  },

  async createCircular(payload: Omit<CircularDTO, 'id'>): Promise<string> {
    const ref = await addDoc(circularsCollection, {
      ...payload,
      updatedAt: new Date().toISOString(),
    });
    return ref.id;
  },

  async getAllPersonalTracking(
    uid: string
  ): Promise<Record<string, PersonalTrackingDTO>> {
    const snap = await getDocs(doc(db, 'users', uid).firestore.collection
      ? (await import('firebase/firestore')).collection(db, 'users', uid, 'trackedCirculars')
      : (await import('firebase/firestore')).collection(db, 'users', uid, 'trackedCirculars'));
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
