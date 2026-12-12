import { CircularCategory, CircularDTO } from '../types/circular';

export type ParsedCircular = Pick<
  CircularDTO,
  | 'organization'
  | 'postTitle'
  | 'category'
  | 'grade'
  | 'releaseDate'
  | 'applyDeadline'
  | 'admitCardDate'
  | 'examDate'
  | 'examType'
  | 'syllabus'
>;

const CATEGORIES: CircularCategory[] = [
  '9th-10th',
  'Bank',
  'Petrobangla',
  'BCS-NonCadre',
  'Other',
];

function asString(value: unknown): string {
  return typeof value === 'string' ? value.trim() : '';
}

export async function parseCircularWithGemini(
  rawText: string,
  apiKey: string
): Promise<ParsedCircular> {
  if (!apiKey.trim()) throw new Error('Gemini API key is required.');
  if (!rawText.trim()) throw new Error('Paste the circular text first.');

  const prompt = `Extract information from this Bangladesh job circular.
Return only valid JSON with these keys:
organization, postTitle, category, grade, releaseDate, applyDeadline,
admitCardDate, examDate, examType, syllabus.
category must be exactly one of: 9th-10th, Bank, Petrobangla, BCS-NonCadre, Other.
Use an empty string when a value is not clearly present. Do not invent dates,
organizations, post names, or exam details. Dates must use YYYY-MM-DD when possible.

CIRCULAR TEXT:
${rawText}`;

  let response: Response;
  try {
    response = await fetch(
      `https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=${encodeURIComponent(apiKey.trim())}`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          contents: [{ parts: [{ text: prompt }] }],
          generationConfig: {
            temperature: 0.1,
            responseMimeType: 'application/json',
          },
        }),
      }
    );
  } catch (error) {
    throw new Error(
      'Gemini request could not reach Google. Check your internet connection, API key restrictions, and try again.'
    );
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      payload?.error?.message ||
      `Gemini API request failed (HTTP ${response.status}).`;
    throw new Error(message);
  }

  const modelText = payload?.candidates?.[0]?.content?.parts
    ?.map((part: { text?: string }) => part.text || '')
    .join('')
    .trim();

  if (!modelText) {
    throw new Error('Gemini returned an empty response. Try a clearer circular text.');
  }

  const firstBrace = modelText.indexOf('{');
  const lastBrace = modelText.lastIndexOf('}');
  if (firstBrace < 0 || lastBrace <= firstBrace) {
    throw new Error('Gemini did not return valid JSON. Please enter the circular details manually.');
  }

  let parsed: Record<string, unknown>;
  try {
    parsed = JSON.parse(modelText.slice(firstBrace, lastBrace + 1));
  } catch {
    throw new Error('Gemini returned invalid JSON. Please try again or enter the details manually.');
  }

  const requestedCategory = asString(parsed.category) as CircularCategory;
  return {
    organization: asString(parsed.organization),
    postTitle: asString(parsed.postTitle),
    category: CATEGORIES.includes(requestedCategory) ? requestedCategory : 'Other',
    grade: asString(parsed.grade),
    releaseDate: asString(parsed.releaseDate),
    applyDeadline: asString(parsed.applyDeadline),
    admitCardDate: asString(parsed.admitCardDate),
    examDate: asString(parsed.examDate),
    examType: asString(parsed.examType),
    syllabus: asString(parsed.syllabus),
  };
}
