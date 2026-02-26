#!/usr/bin/env python3
"""
Pull content performance data from PostHog for the content audit.

Usage:
    # Discover what events are available
    python3 pull_posthog_data.py --discover

    # Pull audit data for all pages (last 6 months)
    python3 pull_posthog_data.py --output audit-data.csv

    # Pull for specific URL patterns
    python3 pull_posthog_data.py --output audit-data.csv --url-pattern "/blog%"

    # Specify conversion events to track
    python3 pull_posthog_data.py --output audit-data.csv --conversion-events "sign_up,demo_request,cta_click"

Env vars required:
    POSTHOG_API_KEY
    POSTHOG_PROJECT_ID
    POSTHOG_HOST (default: https://us.posthog.com)
"""

import argparse
import csv
import json
import os
import sys
import requests

HOST = os.environ.get("POSTHOG_HOST", "https://us.posthog.com")
PROJECT_ID = os.environ.get("POSTHOG_PROJECT_ID")
API_KEY = os.environ.get("POSTHOG_API_KEY")


def query_posthog(sql, name="content-audit-query"):
    """Run a HogQL query against PostHog API."""
    url = f"{HOST}/api/projects/{PROJECT_ID}/query/"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}",
    }
    payload = {
        "query": {
            "kind": "HogQLQuery",
            "query": sql,
        },
        "name": name,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=60)
    if resp.status_code != 200:
        print(f"Error {resp.status_code}: {resp.text}", file=sys.stderr)
        sys.exit(1)
    data = resp.json()
    return data.get("results", []), data.get("columns", [])


def discover_events():
    """Show top events tracked in PostHog to help identify conversion events."""
    print("=== Top Events (last 6 months) ===\n")
    results, _ = query_posthog(
        """
        SELECT event, count() as event_count
        FROM events
        WHERE timestamp >= now() - INTERVAL 6 MONTH
        GROUP BY event
        ORDER BY event_count DESC
        LIMIT 50
        """,
        name="discover-events",
    )
    for row in results:
        print(f"  {row[0]:40s}  {row[1]:>10,}")

    print("\n=== Top Page URLs (last 6 months) ===\n")
    results, _ = query_posthog(
        """
        SELECT properties.$pathname as path, count() as views
        FROM events
        WHERE event = '$pageview'
          AND timestamp >= now() - INTERVAL 6 MONTH
        GROUP BY path
        ORDER BY views DESC
        LIMIT 30
        """,
        name="discover-pages",
    )
    for row in results:
        print(f"  {str(row[0]):60s}  {row[1]:>10,}")


def pull_pageview_data(url_pattern=None):
    """Pull pageview data grouped by URL path."""
    where_clause = ""
    if url_pattern:
        where_clause = f"AND properties.$pathname LIKE '{url_pattern}'"

    results, columns = query_posthog(
        f"""
        SELECT
            properties.$pathname as path,
            count() as pageviews,
            count(DISTINCT person_id) as unique_visitors,
            min(timestamp) as first_seen,
            max(timestamp) as last_seen
        FROM events
        WHERE event = '$pageview'
          AND timestamp >= now() - INTERVAL 6 MONTH
          {where_clause}
        GROUP BY path
        ORDER BY pageviews DESC
        LIMIT 500
        """,
        name="pull-pageviews",
    )
    return results


def pull_conversion_data(conversion_events, url_pattern=None):
    """Pull conversion events that happened on or after visiting specific pages."""
    if not conversion_events:
        return {}

    events_list = ", ".join(f"'{e.strip()}'" for e in conversion_events)
    where_clause = ""
    if url_pattern:
        where_clause = f"AND properties.$pathname LIKE '{url_pattern}'"

    results, _ = query_posthog(
        f"""
        SELECT
            properties.$pathname as path,
            event,
            count() as conversions
        FROM events
        WHERE event IN ({events_list})
          AND timestamp >= now() - INTERVAL 6 MONTH
          {where_clause}
        GROUP BY path, event
        ORDER BY conversions DESC
        LIMIT 1000
        """,
        name="pull-conversions",
    )

    # Group by path
    conversion_map = {}
    for row in results:
        path = row[0]
        if path not in conversion_map:
            conversion_map[path] = {}
        conversion_map[path][row[1]] = row[2]
    return conversion_map


def pull_entry_exit_data(url_pattern=None):
    """Pull session-level data: which pages are entry points vs exits."""
    where_clause = ""
    if url_pattern:
        where_clause = f"AND properties.$pathname LIKE '{url_pattern}'"

    results, _ = query_posthog(
        f"""
        SELECT
            properties.$pathname as path,
            countIf(properties.$entry_current_url != '') as entry_count,
            countIf(properties.$exit_current_url != '') as exit_count
        FROM events
        WHERE event = '$pageview'
          AND timestamp >= now() - INTERVAL 6 MONTH
          {where_clause}
        GROUP BY path
        ORDER BY entry_count DESC
        LIMIT 500
        """,
        name="pull-entry-exit",
    )

    entry_exit_map = {}
    for row in results:
        entry_exit_map[row[0]] = {"entries": row[1], "exits": row[2]}
    return entry_exit_map


def pull_referrer_data(url_pattern=None):
    """Pull top referrer sources per page."""
    where_clause = ""
    if url_pattern:
        where_clause = f"AND properties.$pathname LIKE '{url_pattern}'"

    results, _ = query_posthog(
        f"""
        SELECT
            properties.$pathname as path,
            properties.$referring_domain as referrer,
            count() as visits
        FROM events
        WHERE event = '$pageview'
          AND timestamp >= now() - INTERVAL 6 MONTH
          AND properties.$referring_domain != ''
          {where_clause}
        GROUP BY path, referrer
        ORDER BY visits DESC
        LIMIT 1000
        """,
        name="pull-referrers",
    )

    referrer_map = {}
    for row in results:
        path = row[0]
        if path not in referrer_map:
            referrer_map[path] = []
        referrer_map[path].append(f"{row[1]} ({row[2]})")
    return referrer_map


def main():
    parser = argparse.ArgumentParser(description="Pull PostHog data for content audit")
    parser.add_argument("--discover", action="store_true", help="Discover available events and top pages")
    parser.add_argument("--output", "-o", type=str, help="Output CSV file path")
    parser.add_argument("--url-pattern", type=str, help="Filter URLs by pattern (SQL LIKE syntax, e.g. '/blog%%')")
    parser.add_argument("--conversion-events", type=str, help="Comma-separated list of conversion event names")
    args = parser.parse_args()

    # Validate env vars
    if not API_KEY:
        print("Error: POSTHOG_API_KEY not set", file=sys.stderr)
        sys.exit(1)
    if not PROJECT_ID:
        print("Error: POSTHOG_PROJECT_ID not set", file=sys.stderr)
        sys.exit(1)

    if args.discover:
        discover_events()
        return

    if not args.output:
        print("Error: --output required (or use --discover)", file=sys.stderr)
        sys.exit(1)

    conversion_events = []
    if args.conversion_events:
        conversion_events = [e.strip() for e in args.conversion_events.split(",")]

    print("Pulling pageview data...")
    pageview_data = pull_pageview_data(args.url_pattern)

    print("Pulling referrer data...")
    referrer_data = pull_referrer_data(args.url_pattern)

    conversion_data = {}
    if conversion_events:
        print(f"Pulling conversion data for: {', '.join(conversion_events)}...")
        conversion_data = pull_conversion_data(conversion_events, args.url_pattern)

    # Build output
    rows = []
    for row in pageview_data:
        path = row[0]
        referrers = referrer_data.get(path, [])
        conversions = conversion_data.get(path, {})
        conversion_str = "; ".join(f"{k}: {v}" for k, v in conversions.items()) if conversions else ""
        referrer_str = "; ".join(referrers[:5])  # top 5 referrers

        rows.append({
            "URL Path": path,
            "Pageviews (6mo)": row[1],
            "Unique Visitors": row[2],
            "First Seen": str(row[3])[:10] if row[3] else "",
            "Last Seen": str(row[4])[:10] if row[4] else "",
            "Top Referrers": referrer_str,
            "Conversions": conversion_str,
            # Audit columns — to be filled by the skill
            "The Job": "",
            "Job Flag": "",
            "The Evidence": "",
            "Evidence Flag": "",
            "The Gap": "",
            "Recommended Action": "",
        })

    # Write CSV
    if rows:
        with open(args.output, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        print(f"\nWrote {len(rows)} rows to {args.output}")
    else:
        print("No data found.")


if __name__ == "__main__":
    main()
