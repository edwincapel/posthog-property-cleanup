"""PostHog API client helpers for fetching persons and events."""

import json
import random
import re
import time

import requests

from config import (
    API_BASE_URL,
    PERSONAL_API_KEY,
    PROJECT_ID,
    RATE_LIMIT_DELAY,
)

# PII detection patterns
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_PHONE_RE = re.compile(r"^\+?\d[\d\s\-()]{7,}$")
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
_NUMERIC_ID_RE = re.compile(r"^\d+$")


def is_pii(value):
    """Check if a string looks like PII (email, phone number, or name-like string).

    Returns False for UUIDs, numeric IDs, and other non-PII identifiers.
    """
    if not value or not isinstance(value, str):
        return False
    value = value.strip()

    # UUIDs and numeric IDs are safe
    if _UUID_RE.match(value) or _NUMERIC_ID_RE.match(value):
        return False

    # Email addresses
    if _EMAIL_RE.match(value):
        return True

    # Phone numbers (international formats), capped at 20 chars
    if len(value) <= 20 and _PHONE_RE.match(value):
        return True

    # Name-like strings: contains spaces, all alpha/spaces, and is short
    # e.g. "John Smith" used as a distinct_id
    if " " in value and 5 <= len(value) <= 50 and all(c.isalpha() or c.isspace() or c in "'-." for c in value):
        return True

    return False


def _request_with_retry(method, url, max_retries=3, **kwargs):
    """Make an HTTP request with exponential backoff on 429 rate limits.

    Raises on final failure or non-retryable errors (after printing
    helpful messages for 401/403).
    """
    for attempt in range(max_retries + 1):
        response = requests.request(method, url, **kwargs)

        if response.status_code == 429:
            if attempt >= max_retries:
                print(f"  Rate limited after {max_retries} retries. Giving up.")
                response.raise_for_status()

            retry_after = int(response.headers.get("Retry-After", 5))
            backoff = min(retry_after * (2 ** attempt), 60)
            jitter = random.uniform(0, 1)
            wait = backoff + jitter
            print(f"  Rate limited (attempt {attempt + 1}/{max_retries}). "
                  f"Retrying in {wait:.1f}s...")
            time.sleep(wait)
            continue

        if response.status_code == 401:
            print("  Error 401 Unauthorized: Check that POSTHOG_PERSONAL_API_KEY is valid and not expired.")
        elif response.status_code == 403:
            print("  Error 403 Forbidden: The API key does not have permission for this resource. "
                  "Verify project ID and key scopes.")

        response.raise_for_status()
        return response

    # Should not be reached, but just in case
    response.raise_for_status()
    return response


def get_persons_with_property(property_name):
    """Fetch all persons that have the given property set."""
    url = f"{API_BASE_URL}/api/projects/{PROJECT_ID}/persons"
    headers = {"Authorization": f"Bearer {PERSONAL_API_KEY}"}
    params = {
        "properties": json.dumps([
            {"key": property_name, "type": "person", "operator": "is_set", "value": "is_set"}
        ]),
        "limit": 100,
    }

    persons = []
    page = 1

    while True:
        print(f"  Fetching persons page {page}...", end="\r")
        response = _request_with_retry("GET", url, headers=headers, params=params)
        data = response.json()

        for person in data.get("results", []):
            distinct_ids = person.get("distinct_ids", [])
            if distinct_ids:
                safe_ids = [d for d in distinct_ids if not is_pii(d)]
                pii_ids = [d for d in distinct_ids if is_pii(d)]
                primary_id = safe_ids[0] if safe_ids else pii_ids[0]

                persons.append({
                    "distinct_id": primary_id,
                    "uuid": person.get("uuid", ""),
                    "all_distinct_ids": distinct_ids,
                    "safe_ids": safe_ids,
                    "pii_ids": pii_ids,
                    "has_safe_id": len(safe_ids) > 0,
                    "has_pii_in_ids": len(pii_ids) > 0,
                    "property_value": person.get("properties", {}).get(property_name),
                    "id": person.get("id"),
                })

        next_url = data.get("next")
        if not next_url:
            break

        url = next_url
        params = {}  # next_url includes query params
        page += 1
        time.sleep(RATE_LIMIT_DELAY)

    print(f"  Found {len(persons)} persons with '{property_name}' property.")
    return persons


def sample_events_with_property(property_name, limit=100):
    """Fetch a sample of events that contain the given property."""
    url = f"{API_BASE_URL}/api/projects/{PROJECT_ID}/events"
    headers = {"Authorization": f"Bearer {PERSONAL_API_KEY}"}
    params = {
        "properties": json.dumps([
            {"key": property_name, "type": "event", "operator": "is_set", "value": "is_set"}
        ]),
        "limit": limit,
    }

    print(f"  Fetching up to {limit} events with '{property_name}' data...")
    response = _request_with_retry("GET", url, headers=headers, params=params)
    data = response.json()
    results = data.get("results", [])
    print(f"  Found {len(results)} events with '{property_name}' in sample.")
    return results
