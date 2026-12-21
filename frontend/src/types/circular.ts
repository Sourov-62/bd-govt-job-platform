export type CircularCategory =
  | '9th-10th'
  | 'Bank'
  | 'Petrobangla'
  | 'BCS-NonCadre'
  | 'Other';

export type ApplicationStatus =
  | 'Not Applied'
  | 'Applied'
  | 'Admit Downloaded'
  | 'Exam Done';

export type PublicationStatus = 'draft' | 'published';
export type ThemeMode = 'system' | 'light' | 'dark';
export type AppLang = 'mix' | 'bn' | 'en';

export interface CircularDTO {
  id: string;
  organization: string;
  postTitle: string;
  category: CircularCategory;
  publicationStatus?: PublicationStatus;
  grade?: string;
  releaseDate?: string;
  applyStartDate?: string;
  applyDeadline?: string;
  admitCardDate?: string;
  examDate?: string;
  examType?: string;
  syllabus?: string;
  sourceUrl?: string;
  updatedAt?: string;
}

export interface PersonalTrackingDTO {
  circularId: string;
  status: ApplicationStatus;
  notes: string;
  admitCardDate?: string;
  examDate?: string;
  updatedAt: string;
}

export interface UserProfileDTO {
  uid: string;
  displayName: string;
  email: string;
  targetCategories: CircularCategory[];
  themeMode: ThemeMode;
  lang: AppLang;
  reminderDaysBefore: number;
  updatedAt: string;
}
