# Firestore Schema v1 — BD Govt Job Tracker

## Principles
- Public users see only verified, published circulars and notices.
- Public circular data is separate from private user application tracking.
- Every fact must retain its official source URL and document hash.
- Unknown official dates or syllabus values remain null; never infer them.
- Admin privileges are Firebase Auth custom claims assigned only by trusted server code (Admin SDK), never by the client.
- Keep ingestion credentials and service-account credentials on the backend, not in Expo.

## Collections

### sources/{sourceId}
Official source registry:
`name, organizationKey, baseUrl, allowedDomains[], sourceType, enabled, checkIntervalMinutes, lastCheckedAt, lastSuccessAt, lastError, createdAt, updatedAt`.
Use Firestore Timestamps for dates.

### circulars/{circularId}
One job circular:
```ts
{
  organization: string;
  organizationKey: string;
  postTitle: string;
  category: "9th-10th" | "Bank" | "Petrobangla" | "BCS-NonCadre" | "Other";
  grade: string | null;
  vacancies: number | null;
  salaryMin: number | null;
  salaryMax: number | null;
  releaseDate: Timestamp | null;
  applyStartDate: Timestamp | null;
  applyDeadline: Timestamp | null;
  applicationUrl: string | null;
  circularPdfUrl: string | null;
  sourceId: string;
  sourceUrl: string;
  sourceDocumentHash: string;
  examType: string | null;
  examDate: Timestamp | null;
  syllabus: string | null;
  syllabusStatus: "announced" | "not_announced" | "not_available";
  publicationStatus: "pending_review" | "published" | "rejected" | "archived";
  verificationStatus: "unverified" | "verified" | "needs_correction";
  extractionMethod: "manual" | "gemini" | "rule_based";
  extractionConfidence: number | null; // 0..1
  reviewedBy: string | null;
  reviewedAt: Timestamp | null;
  createdAt: Timestamp;
  updatedAt: Timestamp;
  revision: number;
}
```
Public read requires publicationStatus=published AND verificationStatus=verified. Client create/update/delete are forbidden.

### circulars/{circularId}/history/{historyId}
Append-only audit entry: changedFields, before/after values, actorType, actorUid, sourceUrl, sourceDocumentHash, createdAt. Trusted backend/admin writes only.

### notices/{noticeId}
A later announcement linked to a circular:
```ts
{
  circularId: string;
  organization: string;
  noticeType: "exam_date" | "admit_card" | "seat_plan" | "result" | "amendment" | "other";
  title: string;
  noticeDate: Timestamp | null;
  effectiveDate: Timestamp | null;
  details: string | null;
  sourceId: string;
  sourceUrl: string;
  sourceDocumentHash: string;
  publicationStatus: "pending_review" | "published" | "rejected";
  verificationStatus: "unverified" | "verified" | "needs_correction";
  createdAt: Timestamp;
  updatedAt: Timestamp;
}
```
Public read requires published + verified. Client writes forbidden.

### users/{uid}
Private profile: `uid, displayName, email, targetCategories[], themeMode, lang, reminderDaysBefore, createdAt, updatedAt`. Document ID must match authenticated UID.

### users/{uid}/trackedCirculars/{circularId}
Private tracking: `circularId, status, notes, appliedAt, updatedAt`. Status is one of Not Applied, Applied, Admit Downloaded, Exam Done. User can access only their own subcollection.

### ingestionRuns/{runId}
Private automation audit: `sourceId, startedAt, finishedAt, status, discoveredCount, newDocumentCount, duplicateCount, errorCount, errors[]`. Backend only.

## Security
1. Public read is restricted to published and verified circulars/notices.
2. A signed-in user can read/write only their own profile and tracking records, with strict field/type validation.
3. Admin write requires a trusted Firebase Auth custom claim `admin == true`.
4. Backend ingestion uses Admin SDK and server-side secrets.
5. Deny all other access by default.

## Ingestion workflow
1. Scheduler checks enabled allowlisted sources and creates an ingestion run.
2. Scraper records source URL and document hash.
3. Parser extracts fields; missing facts remain null.
4. Deduplication uses source hash plus normalized organization/post/release-date identity.
5. New or changed data enters pending_review and is not public.
6. Admin checks the original notice/PDF and publishes or rejects.
7. Changes append history; later exam/admit-card/seat-plan/result notices are separate notice documents.

## Migration and rollout
- Existing circular documents use string dates and lack publication/verification states. Do not automatically mark them verified.
- Keep current category values and frontend DTOs compatible during the first migration.
- Add Timestamp and review fields via a controlled migration, then update frontend types/repository and Firestore Rules together.
- Back up Firestore and test with Firebase Emulator before deploying stricter rules. Validate current user flows to avoid locking out users.
