import React, { createContext, useContext, useEffect, useState } from 'react';
import { useColorScheme } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { TRANSLATIONS } from '../i18n/translations';
import { AppLang, ThemeMode } from '../types/circular';
import { useAuth } from './AuthContext';

interface AppSettingsContextType {
  themeMode: ThemeMode;
  setThemeMode: (mode: ThemeMode) => Promise<void>;
  isDark: boolean;
  lang: AppLang;
  setLang: (lang: AppLang) => Promise<void>;
  t: Record<string, string>;
}

const AppSettingsContext = createContext<AppSettingsContextType | null>(null);

export function AppSettingsProvider({ children }: { children: React.ReactNode }) {
  const systemScheme = useColorScheme();
  const { user, profile, saveProfile } = useAuth();
  const [themeMode, setThemeModeState] = useState<ThemeMode>('system');
  const [currentLang, setCurrentLang] = useState<AppLang>('mix');

  useEffect(() => {
    (async () => {
      const savedTheme = await AsyncStorage.getItem('app_theme');
      const savedLang = await AsyncStorage.getItem('app_lang');
      if (savedTheme === 'light' || savedTheme === 'dark' || savedTheme === 'system') {
        setThemeModeState(savedTheme);
      }
      if (savedLang === 'en' || savedLang === 'bn' || savedLang === 'mix') {
        setCurrentLang(savedLang);
      }
    })();
  }, []);

  useEffect(() => {
    if (profile?.themeMode) setThemeModeState(profile.themeMode);
    if (profile?.lang) setCurrentLang(profile.lang);
  }, [profile]);

  const setThemeMode = async (mode: ThemeMode) => {
    setThemeModeState(mode);
    await AsyncStorage.setItem('app_theme', mode);
    if (user) await saveProfile({ themeMode: mode });
  };

  const setLang = async (newLang: AppLang) => {
    setCurrentLang(newLang);
    await AsyncStorage.setItem('app_lang', newLang);
    if (user) await saveProfile({ lang: newLang });
  };

  const isDark =
    themeMode === 'dark' || (themeMode === 'system' && systemScheme === 'dark');

  const activeTranslations =
    TRANSLATIONS[currentLang] || TRANSLATIONS.mix || TRANSLATIONS.en || {};

  return (
    <AppSettingsContext.Provider
      value={{
        themeMode,
        setThemeMode,
        isDark,
        lang: currentLang,
        setLang,
        t: activeTranslations,
      }}
    >
      {children}
    </AppSettingsContext.Provider>
  );
}

export function useAppSettings() {
  const ctx = useContext(AppSettingsContext);
  if (!ctx) throw new Error('useAppSettings must be used inside AppSettingsProvider');
  return ctx;
}
