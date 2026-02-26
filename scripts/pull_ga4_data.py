#!/usr/bin/env python3
"""
Pull content performance data from Google Analytics 4 for the content audit.

Usage:
    # Discover top pages and events
    python3 pull_ga4_data.py --discover --property-id "123456789"

    # Pull audit data (last 6 months)
    python3 pull_ga4_data.py --output audit-data.csv --property-id "123456789"

    # Filter to blog pages and track specific conversions
    python3 pull_ga4_data.py --output audit-data.csv --property-id "123456789" \
        --url-filter "/blog/" --conversion-events "sign_up,purchase,generate_lead"

Setup:
    1. Enable Analytics Data API in Google Cloud Console
    2. Create a service account and download the JSON key
    3. Add the service account email as a Viewer in GA4 property settings
    4. Set env var: GA4_CREDENTIALS_PATH=/path/to/credentials.json

Requires: pip install google-analytics-data google-auth
"""

import argparse
import csv
import os
import sys
from datetime import datetime, timedelta

try:
    from google.analytics.data_v1beta import BetaAnalyticsDataClient
    from google.analytics.data_v1beta.types import (
        DateRange,
        Dimension,
        FilterExpression,
        Filter,
        Metric,
        RunReportRequest,
    )
    from google.oauth2 import service_account
except ImportError:
    print("Error: Install dependencies with: pip3 install google-analytics-data google-auth", file=sys.stderr)
    sys.exit(1)

CREDENTIALS_PATH = os.environ.get("GA4_CREDENTIALS_PATH")
SCOPES = ["https://www.googleapis.com/auth/analytics.readonly"]


def get_client():
    """Build the GA4 Data API client."""
    if not CREDENTIALS_PATH:
        print("Error: GA4_CREDENTIALS_PATH not set", file=sys.stderr)
        sys.exit(1)
    if not os.path.exists(CREDENTIALS_PATH):
        print(f"Error: Credentials file not found: {CREDENTIALS_PATH}", file=sys.stderr)
        sys.exit(1)

    credentials = service_account.Credentials.from_service_account_file(
        CREDENTIALS_PATH, scopes=SCOPES
    )
    return BetaAnalyticsDataClient(credentials=credentials)


def discover(property_id):
    """Show top pages and events from GA4."""
    client = get_client()

    print("=== Top Pages (last 6 months) ===\n")
    request = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date="180daysAgo", end_date="today")],
        dimensions=[Dimension(name="pagePath")],
        metrics=[
            Metric(name="screenPageViews"),
            Metric(name="totalUsers"),
            Metric(name="sessions"),
            Metric(name="bounceRate"),
        ],
        limit=30,
    )
    response = client.run_report(request)
    for row in response.rows:
        path = row.dimension_values[0].value
        views = row.metric_values[0].value
        users = row.metric_values[1].value
        sessions = row.metric_values[2].value
        bounce = float(row.metric_values[3].value) * 100
        print(f"  {path[:60]:60s}  views={views:>8}  users={users:>8}  sessions={sessions:>8}  bounce={bounce:>5.1f}%")

    print("\n=== Top Events (last 6 months) ===\n")
    request = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date="180daysAgo", end_date="today")],
        dimensions=[Dimension(name="eventName")],
        metrics=[Metric(name="eventCount")],
        limit=30,
    )
    response = client.run_report(request)
    for row in response.rows:
        event = row.dimension_values[0].value
        count = row.metric_values[0].value
        print(f"  {event:40s}  {count:>10}")


def pull_page_data(property_id, url_filter=None):
    """Pull per-page performance data from GA4."""
    client = get_client()

    request = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date="180daysAgo", end_date="today")],
        dimensions=[Dimension(name="pagePath")],
        metrics=[
            Metric(name="screenPageViews"),
            Metric(name="totalUsers"),
            Metric(name="sessions"),
            Metric(name="bounceRate"),
            Metric(name="averageSessionDuration"),
            Metric(name="conversions"),
        ],
        limit=5000,
    )

    if url_filter:
        request.dimension_filter = FilterExpression(
            filter=Filter(
                field_name="pagePath",
                string_filter=Filter.StringFilter(
                    match_type=Filter.StringFilter.MatchType.CONTAINS,
                    value=url_filter,
                ),
            )
        )

    response = client.run_report(request)
    return response.rows


def pull_traffic_sources(property_id, url_filter=None):
    """Pull traffic source data per page."""
    client = get_client()

    dims = [
        Dimension(name="pagePath"),
        Dimension(name="sessionSource"),
    ]

    request = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date="180daysAgo", end_date="today")],
        dimensions=dims,
        metrics=[Metric(name="sessions")],
        limit=5000,
    )

    if url_filter:
        request.dimension_filter = FilterExpression(
            filter=Filter(
                field_name="pagePath",
                string_filter=Filter.StringFilter(
                    match_type=Filter.StringFilter.MatchType.CONTAINS,
                    value=url_filter,
                ),
            )
        )

    response = client.run_report(request)

    source_map = {}
    for row in response.rows:
        path = row.dimension_values[0].value
        source = row.dimension_values[1].value
        sessions = int(row.metric_values[0].value)
        if path not in source_map:
            source_map[path] = []
        source_map[path].append(f"{source} ({sessions})")

    # Sort each page's sources by session count
    for path in source_map:
        source_map[path] = sorted(
            source_map[path],
            key=lambda x: int(x.split("(")[1].rstrip(")")),
            reverse=True,
        )[:5]

    return source_map


def main():
    parser = argparse.ArgumentParser(description="Pull GA4 data for content audit")
    parser.add_argument("--discover", action="store_true", help="Discover top pages and events")
    parser.add_argument("--output", "-o", type=str, help="Output CSV file path")
    parser.add_argument("--property-id", type=str, required=True, help="GA4 property ID (numbers only)")
    parser.add_argument("--url-filter", type=str, help="Filter pages containing this string (e.g. /blog/)")
    args = parser.parse_args()

    if args.discover:
        discover(args.property_id)
        return

    if not args.output:
        print("Error: --output required (or use --discover)", file=sys.stderr)
        sys.exit(1)

    print("Pulling page data from GA4...")
    page_rows = pull_page_data(args.property_id, args.url_filter)

    print("Pulling traffic source data...")
    source_data = pull_traffic_sources(args.property_id, args.url_filter)

    rows = []
    for row in page_rows:
        path = row.dimension_values[0].value
        pageviews = int(row.metric_values[0].value)
        users = int(row.metric_values[1].value)
        sessions = int(row.metric_values[2].value)
        bounce_rate = round(float(row.metric_values[3].value) * 100, 1)
        avg_duration = round(float(row.metric_values[4].value), 1)
        conversions = int(row.metric_values[5].value)
        sources = source_data.get(path, [])

        rows.append({
            "URL Path": path,
            "Pageviews (6mo)": pageviews,
            "Users": users,
            "Sessions": sessions,
            "Bounce Rate (%)": bounce_rate,
            "Avg Session Duration (s)": avg_duration,
            "Conversions": conversions,
            "Top Sources": "; ".join(sources),
            # Audit columns
            "The Job": "",
            "Job Flag": "",
            "The Evidence": "",
            "Evidence Flag": "",
            "The Gap": "",
            "Recommended Action": "",
        })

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
