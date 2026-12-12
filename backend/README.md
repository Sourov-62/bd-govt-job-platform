# Backend — BD Govt Job Tracker

This folder contains trusted server-side utilities. Do not import Firebase Admin SDK code into the Expo frontend.

## Current capability

- Initializes Firebase Admin SDK using a server-side service-account JSON secret or Google Application Default Credentials.
- Defines an allowlisted registry for the initial Teletalk Alljobs and BPSC sources.
- Seeds source registry documents idempotently.
- Validates the shape of parsed circular candidates with Pydantic. Candidate defaults are pending_review and unverified.
- Includes unit tests for candidate validation and the official source allowlist.

The source seeder does not scrape websites, publish circulars, or deploy Firestore rules. Those are separate steps and are intentionally not activated yet.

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

## Run tests (no Firebase credentials required)

From the backend folder, with the virtual environment activated:

```powershell
python -m unittest discover -s tests -v
```

The tests validate candidate defaults and constraints, reject unknown fields, and check the source registry's HTTPS/domain allowlist. They do not connect to Firebase or write any data.

## Security notes

- Use a dedicated backend service account with only the required Firestore permissions where practical.
- Never put service-account credentials in frontend environment variables, source control, or a public GitHub Actions variable.
- Do not deploy the draft Firestore rules until backend admin claims, frontend query compatibility, and emulator tests are complete.
- New circular data must retain the official source URL and SHA-256 document hash. Missing official facts remain null; they must not be guessed.
