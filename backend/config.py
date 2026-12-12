"""Firebase Admin SDK initialization for trusted backend processes."""

import json
import os
from pathlib import Path

import firebase_admin
from dotenv import load_dotenv
from firebase_admin import credentials, firestore

load_dotenv(Path(__file__).resolve().parent / ".env")


def get_firestore_client():
    """Return a Firestore client using a server-side service account or ADC."""
    project_id = os.getenv("FIREBASE_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
    if not project_id:
        raise RuntimeError("FIREBASE_PROJECT_ID is not configured.")

    try:
        app = firebase_admin.get_app()
    except ValueError:
        raw_service_account = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
        if raw_service_account:
            try:
                service_account_info = json.loads(raw_service_account)
            except json.JSONDecodeError as exc:
                raise RuntimeError("FIREBASE_SERVICE_ACCOUNT_JSON is not valid JSON.") from exc
            credential = credentials.Certificate(service_account_info)
        else:
            credential = credentials.ApplicationDefault()

        app = firebase_admin.initialize_app(
            credential,
            options={"projectId": project_id},
        )

    if app.project_id and app.project_id != project_id:
        raise RuntimeError(
            f"Firebase project mismatch: configured {project_id}, credential {app.project_id}."
        )
    return firestore.client(app=app)
