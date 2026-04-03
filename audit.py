#!/usr/bin/env python3
"""PostHog Property Audit

Scans person profiles and events for a specified property, then generates
a report.

Usage:
    python audit.py <property>
    python audit.py <property1> <property2>    # audit multiple properties
"""

import argparse
import csv
import json
import os
from datetime import datetime, timezone

from config import (
    API_BASE_URL,
    PROJECT_ID,
    check_config,
)
from api_client import (
    get_persons_with_property,
    sample_events_with_property,
)


def audit_property(property_name, audit_dir):
    """Audit a single property and write results to audit_dir."""
    print(f"\n--- Auditing property: '{property_name}' ---\n")

    print(f"  Scanning person profiles for '{property_name}'...")
    persons = get_persons_with_property(property_name)

    print(f"\n  Sampling events for '{property_name}'...")
    events = sample_events_with_property(property_name, limit=100)

    # Classify persons by distinct_id type
    has_safe = [p for p in persons if p["has_safe_id"]]
    no_safe = [p for p in persons if not p["has_safe_id"]]
    has_pii_in_ids = [p for p in persons if p["has_pii_in_ids"]]

    # Print summary
    print(f"\n  Total persons with '{property_name}': {len(persons)}")
    print(f"  Has safe distinct_id (UUID/numeric):  {len(has_safe)}")
    print(f"  PII-only distinct_id:                 {len(no_safe)}")
    print(f"  Has PII in distinct_ids:              {len(has_pii_in_ids)}")
    print(f"  Events with '{property_name}' (sample): {len(events)}")

    # Create property subdirectory
    prop_dir = f"{audit_dir}/{property_name}"
    os.makedirs(prop_dir, exist_ok=True)

    csv_header = ["distinct_id", "uuid", property_name, "has_safe_id", "has_pii_in_ids"]

    def write_persons_csv(filepath, person_list):
        with open(filepath, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(csv_header)
            for p in person_list:
                writer.writerow([
                    p["distinct_id"],
                    p["uuid"],
                    p["property_value"],
                    p["has_safe_id"],
                    p["has_pii_in_ids"],
                ])

    # All persons CSV
    all_csv = f"{prop_dir}/all_persons.csv"
    write_persons_csv(all_csv, persons)
    print(f"\n  All persons: {all_csv} ({len(persons)} rows)")

    # Persons without a UUID distinct_id (PII-only IDs — need special handling)
    if no_safe:
        no_safe_csv = f"{prop_dir}/persons_no_safe_distinct_id.csv"
        write_persons_csv(no_safe_csv, no_safe)
        print(f"  No UUID distinct_id: {no_safe_csv} ({len(no_safe)} rows)")

    # Persons with PII in their distinct_ids (even if they also have a UUID)
    if has_pii_in_ids:
        pii_ids_csv = f"{prop_dir}/persons_with_pii_in_distinct_ids.csv"
        write_persons_csv(pii_ids_csv, has_pii_in_ids)
        print(f"  PII in distinct_ids: {pii_ids_csv} ({len(has_pii_in_ids)} rows)")

    return {
        "property": property_name,
        "total_persons": len(persons),
        "has_safe_id": len(has_safe),
        "no_safe_id": len(no_safe),
        "has_pii_in_distinct_ids": len(has_pii_in_ids),
        "events_sample_count": len(events),
    }


def run_audit(properties):
    check_config()

    print("\n=== PostHog Property Audit ===")
    print(f"  Properties to audit: {', '.join(properties)}\n")

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    audit_dir = f"audits/audit_{timestamp}"
    os.makedirs(audit_dir, exist_ok=True)

    results = []
    for prop in properties:
        result = audit_property(prop, audit_dir)
        results.append(result)

    # JSON summary
    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "project_id": PROJECT_ID,
        "api_base_url": API_BASE_URL,
        "properties_audited": properties,
        "results": results,
    }
    json_filename = f"{audit_dir}/summary.json"
    with open(json_filename, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"\n  Summary: {json_filename}")

    print("\n=== Audit Complete ===\n")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Audit PostHog person profiles for specified properties",
    )
    parser.add_argument(
        "properties",
        nargs="+",
        help="Property names to audit (e.g., phone_number name location)",
    )
    args = parser.parse_args()
    run_audit(args.properties)
