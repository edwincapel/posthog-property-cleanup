#!/usr/bin/env python3
"""PostHog Property Cleanup

Removes specified properties from person profiles using PostHog's
batch API with $unset. Supports --dry-run, --test, and --group-a-only.

Usage:
    python cleanup.py <property>                          # Unset property from all persons
    python cleanup.py <property1> <property2>             # Unset multiple properties
    python cleanup.py <property> --dry-run                # Preview without changes
    python cleanup.py <property> --test <distinct_id>     # Test on a single person
    python cleanup.py <property> --group-a-only           # Skip PII-only distinct_ids
"""

import argparse
import time
from datetime import datetime, timezone

import requests

from config import (
    BATCH_SIZE,
    CAPTURE_HOST,
    PROJECT_API_KEY,
    RATE_LIMIT_DELAY,
    check_config,
)
from api_client import get_persons_with_property


def send_unset_batch(persons_batch, properties):
    """Send a batch of $unset events to remove properties from person profiles."""
    url = f"{CAPTURE_HOST}/batch/"
    now = datetime.now(timezone.utc).isoformat()

    batch_events = []
    for person in persons_batch:
        batch_events.append({
            "event": "$set",
            "distinct_id": person["distinct_id"],
            "properties": {
                "$unset": properties,
            },
            "timestamp": now,
        })

    payload = {
        "api_key": PROJECT_API_KEY,
        "batch": batch_events,
    }

    response = requests.post(url, json=payload)

    if response.status_code == 429:
        retry_after = int(response.headers.get("Retry-After", 5))
        print(f"  Rate limited. Waiting {retry_after}s...")
        time.sleep(retry_after)
        response = requests.post(url, json=payload)

    response.raise_for_status()
    return response.status_code


def run_cleanup(properties, dry_run=False, test_id=None, group_a_only=False):
    check_config(need_project_key=True)

    mode = "DRY RUN" if dry_run else ("TEST" if test_id else "LIVE")
    props_str = ", ".join(properties)
    print(f"\n=== PostHog Property Cleanup ({mode}) ===")
    print(f"  Properties to unset: {props_str}\n")

    if test_id:
        print(f"  Test mode: targeting single person '{test_id}'")
        persons = [{"distinct_id": test_id, "property_value": "[test]", "has_safe_id": True}]
    else:
        # Fetch persons for the first property (they'll all get the same $unset)
        print(f"  Fetching persons with '{properties[0]}' property...")
        persons = get_persons_with_property(properties[0])

        if not persons:
            print(f"\n  No persons found with '{properties[0]}' property. Nothing to do.")
            return

        if group_a_only:
            before = len(persons)
            persons = [p for p in persons if p["has_safe_id"]]
            skipped = before - len(persons)
            print(f"\n  --group-a-only: skipping {skipped} persons with PII-only distinct_ids")

    print(f"  Total persons to process: {len(persons)}")

    if dry_run:
        print(f"\n  [DRY RUN] Would unset [{props_str}] from these persons:")
        for p in persons[:20]:
            print(f"    - {p['distinct_id']} ({p['property_value']})")
        if len(persons) > 20:
            print(f"    ... and {len(persons) - 20} more")
        print(f"\n  [DRY RUN] Total: {len(persons)} persons would be affected.")
        print("  Run without --dry-run to execute.\n")
        return

    # Confirm before proceeding
    print(f"\n  WARNING: This will unset [{props_str}] from {len(persons)} person profiles.")
    print("  This action is NOT reversible.\n")
    confirm = input("  Type 'yes' to proceed: ").strip().lower()
    if confirm != "yes":
        print("  Aborted.")
        return

    print(f"\n  Sending $unset batches for [{props_str}]...")
    total = len(persons)
    processed = 0

    for i in range(0, total, BATCH_SIZE):
        batch = persons[i : i + BATCH_SIZE]
        status = send_unset_batch(batch, properties)
        processed += len(batch)
        print(f"  Processed {processed}/{total} persons (HTTP {status})")
        if i + BATCH_SIZE < total:
            time.sleep(RATE_LIMIT_DELAY)

    print(f"\n  Successfully sent $unset for {processed} persons.")
    print("  Note: PostHog may take a few minutes to process all events.")
    print(f"  Run 'python audit.py {properties[0]}' to verify after processing.\n")
    print("=== Cleanup Complete ===\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Remove properties from PostHog person profiles",
    )
    parser.add_argument(
        "properties",
        nargs="+",
        help="Property names to unset (e.g., phone_number name location)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be deleted without making changes",
    )
    parser.add_argument(
        "--test",
        metavar="DISTINCT_ID",
        help="Target a single person by distinct_id for testing",
    )
    parser.add_argument(
        "--group-a-only",
        action="store_true",
        help="Only process persons with safe distinct_ids (skip PII-only)",
    )
    args = parser.parse_args()
    run_cleanup(
        properties=args.properties,
        dry_run=args.dry_run,
        test_id=args.test,
        group_a_only=args.group_a_only,
    )
