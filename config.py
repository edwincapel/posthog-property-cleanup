"""Shared configuration: environment variables and constants."""

import os
import sys

from dotenv import load_dotenv

load_dotenv()

PERSONAL_API_KEY = os.getenv("POSTHOG_PERSONAL_API_KEY")
PROJECT_API_KEY = os.getenv("POSTHOG_PROJECT_API_KEY")
PROJECT_ID = os.getenv("POSTHOG_PROJECT_ID")
API_BASE_URL = os.getenv("POSTHOG_API_BASE_URL", "https://us.posthog.com")
CAPTURE_HOST = os.getenv("POSTHOG_CAPTURE_HOST", "https://us.i.posthog.com")

BATCH_SIZE = 500
RATE_LIMIT_DELAY = 0.1  # seconds between batch requests


def check_config(need_project_key=False):
    """Validate that required environment variables are set."""
    missing = []
    if not PERSONAL_API_KEY:
        missing.append("POSTHOG_PERSONAL_API_KEY")
    if not PROJECT_ID:
        missing.append("POSTHOG_PROJECT_ID")
    if need_project_key and not PROJECT_API_KEY:
        missing.append("POSTHOG_PROJECT_API_KEY")
    if missing:
        print(f"Error: Missing environment variables: {', '.join(missing)}")
        print("Copy .env.example to .env and fill in the values.")
        sys.exit(1)
