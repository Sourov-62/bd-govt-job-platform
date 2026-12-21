import React, { createContext, useContext, useEffect, useState } from 'react';
import { Platform } from 'react-native';
import * as Google from 'expo-auth-session/providers/google';
import * as WebBrowser from 'expo-web-browser';
import {
  User,
  GoogleAuthProvider,
  onAuthStateChanged,
  signInWithEmailAndPassword,
  createUserWithEmailAndPassword,
  signInWithCredential,
  signInWithPopup,
  signOut,
  updateProfile,
} from 'firebase/auth';
import { doc, getDoc, setDoc } from 'firebase/firestore';
import { auth, db, googleProvider } from '../config/firebase';
import { UserProfileDTO } from '../types/circular';

WebBrowser.maybeCompleteAuthSession();

interface AuthContextType {
  user: User | null;
  profile: UserProfileDTO | null;
  isAdmin: boolean;
  loading: boolean;
  loginEmail: (email: string, password: string) => Promise<void>;
  registerEmail: (name: string, email: string, password: string) => Promise<void>;
  loginWithGoogle: () => Promise<void>;
  saveProfile: (patch: Partial<UserProfileDTO>) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<UserProfileDTO | null>(null);
  const [isAdmin, setIsAdmin] = useState(false);
  const [loading, setLoading] = useState(true);

  const [, googleResponse, promptGoogleAsync] = Google.useIdTokenAuthRequest({
    webClientId: process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID,
  });

  const ensureUserDoc = async (u: User): Promise<UserProfileDTO> => {
    const ref = doc(db, 'users', u.uid);
    const snap = await getDoc(ref);
    if (snap.exists()) return snap.data() as UserProfileDTO;
    const defaultProfile: UserProfileDTO = {
      uid: u.uid,
      displayName: u.displayName || 'Job Aspirant',
      email: u.email || '',
      targetCategories: ['9th-10th', 'Bank', 'Petrobangla', 'BCS-NonCadre'],
      themeMode: 'system',
      lang: 'mix',
      reminderDaysBefore: 1,
      updatedAt: new Date().toISOString(),
    };
    await setDoc(ref, defaultProfile);
    return defaultProfile;
  };

  useEffect(() => {
    let eventId = 0;
    const unsub = onAuthStateChanged(
      auth,
      async (currentUser) => {
        const thisEvent = ++eventId;
        setUser(currentUser);
        setProfile(null);
        setIsAdmin(false);
        try {
          if (currentUser) {
            const [nextProfile, adminSnap] = await Promise.all([
              ensureUserDoc(currentUser),
              getDoc(doc(db, 'admins', currentUser.uid)),
            ]);
            if (thisEvent === eventId) {
              setProfile(nextProfile);
              setIsAdmin(adminSnap.exists());
            }
          }
        } catch (error) {
          console.error('Could not load account access:', error);
        } finally {
          if (thisEvent === eventId) setLoading(false);
        }
      },
      (error) => {
        console.error('Firebase Auth state listener failed:', error);
        setLoading(false);
      }
    );
    return () => {
      eventId += 1;
      unsub();
    };
  }, []);

  useEffect(() => {
    if (googleResponse?.type === 'success') {
      const idToken = googleResponse.params?.id_token;
      if (idToken) {
        const credential = GoogleAuthProvider.credential(idToken);
        signInWithCredential(auth, credential).catch(console.error);
      }
    }
  }, [googleResponse]);

  const loginEmail = async (email: string, password: string) => {
    await signInWithEmailAndPassword(auth, email.trim(), password);
  };

  const registerEmail = async (name: string, email: string, password: string) => {
    const cred = await createUserWithEmailAndPassword(auth, email.trim(), password);
    if (name.trim()) await updateProfile(cred.user, { displayName: name.trim() });
    await ensureUserDoc(cred.user);
  };

  const loginWithGoogle = async () => {
    if (Platform.OS === 'web') await signInWithPopup(auth, googleProvider);
    else await promptGoogleAsync();
  };

  const saveProfile = async (patch: Partial<UserProfileDTO>) => {
    if (!user) return;
    const ref = doc(db, 'users', user.uid);
    const nextData: Partial<UserProfileDTO> = {
      ...patch,
      updatedAt: new Date().toISOString(),
    };
    await setDoc(ref, nextData, { merge: true });
    setProfile((prev) => (prev ? { ...prev, ...nextData } : null));
  };

  const logout = async () => {
    await signOut(auth);
    setIsAdmin(false);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        profile,
        isAdmin,
        loading,
        loginEmail,
        registerEmail,
        loginWithGoogle,
        saveProfile,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
