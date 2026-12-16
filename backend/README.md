# Backend — BD Govt Job Tracker

This folder contains trusted server-side utilities. Do not import Firebase Admin SDK code into the Expo frontend.

## Current capability

- Initializes Firebase Admin SDK using a server-side service-account JSON secret or Google Application Default Credentials.
- Defines an allowlisted registry for the initial Teletalk Alljobs and BPSC sources.
- Seeds source registry documents idempotently.
- Validates parsed circular candidate data with Pydantic; candidates default to pending review and unverified.
- Discovers likely notice/PDF links from configured official pages and computes SHA-256 hashes when a document is downloaded.
- Includes unit tests for candidate validation, source allowlisting, and scanner safety.

The scanner only reads configured official discovery pages and prints candidate links. It does not write to Firestore, interpret circular contents, publish circulars, or deploy Firestore rules.

## Local setup (Windows PowerShell)

1. Open a terminal in the repository's backend folder.
2. Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

4. Copy .env.example to .env and set FIREBASE_PROJECT_ID.
5. For local use, set FIREBASE_SERVICE_ACCOUNT_JSON to the full JSON contents of a Firebase service-account key. Keep .env private and never commit it. Alternatively, configure Google Application Default Credentials.
6. Run the registry seeder only when you intend to write source records to Firestore:

   ```powershell
   python main.py seed-sources
   ```

This creates/updates the sources collection in the configured Firestore project. It does not create circulars or notices yet.

## Scan official source pages (read-only)

With dependencies installed, run from the backend folder:

```powershell
python main.py scan-sources
```

This fetches only HTTPS discovery URLs in the source registry, follows only allowlisted redirects, applies response-size and timeout limits, and prints likely notice links. It does not download every discovered link or write to Firestore. The document download helper validates PDF signatures/content types and calculates SHA-256 for later duplicate detection. Respect source website terms and access policies; scanning includes a short delay between pages.

## Run tests (no Firebase credentials required)

From the backend folder, with the virtual environment activated:

```powershell
python -m unittest discover -s tests -v
```

Tests do not connect to Firebase or write data.

## Security notes

- Use a dedicated backend service account with only the required Firestore permissions where practical.
- Never put service-account credentials in frontend environment variables, source control, or a public GitHub Actions variable.
- Do not deploy draft Firestore rules until backend admin claims, frontend query compatibility, and emulator tests are complete.
- New circular data must retain the official source URL and SHA-256 document hash. Missing official facts remain null; they must not be guessed.

## Read-only Teletalk API adapter

The Alljobs by Teletalk public JSON endpoints are supported by
`teletalk_adapter.py`. The adapter:

- fetches `/api/v1/govt-jobs/list` using 20 records per page;
- fetches supplementary records from `/api/v1/govt-jobs/notice-list`;
- deduplicates records by `job_id`;
- maps only source-provided job facts into `CircularCandidate`;
- leaves grade, application start date, exam date, syllabus, and the
  circular PDF URL empty when they are not present in the job-list record;
- does not write to Firestore or publish candidates.

Install dependencies in the backend virtual environment:

```bash
python -m pip install -r requirements.txt
```

Run the read-only adapter:

```bash
python main.py scan-teletalk
```

The command prints a small candidate preview and summary only. It does not
seed Firestore or make any database changes. The adapter configures Requests
to use the `certifi` CA bundle to avoid machine-specific PostgreSQL CA path
overrides. Do not disable TLS certificate verification.
