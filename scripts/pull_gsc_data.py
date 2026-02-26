#!/usr/bin/env python3
"""
Pull content performance data from Google Search Console for the content audit.

Usage:
    # Discover top pages
    python3 pull_gsc_data.py --discover --site-url "https://example.com"

    # Pull audit data (last 6 months)
    python3 pull_gsc_data.py --output audit-data.csv --site-url "https://example.com"

    # Filter to blog pages only
    python3 pull_gsc_data.py --output audit-data.csv --site-url "https://example.com" --url-filter "/blog/"

Setup:
    1. Enable Search Console API in Google Cloud Console
    2. Create a service account and download the JSON key
    3. Add the service account email as a user in Search Console (Full permission)
    4. Set env var: GSC_CREDENTIALS_PATH=/path/to/credentials.json

Requires: pip install google-auth google-api-python-client
"""

import argparse
import csv
import json
import os
import sys
from datetime import datetime, timedelta

try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
except ImportError:
    print("Error: Install dependencies with: pip3 install google-auth google-api-python-client", file=sys.stderr)
    sys.exit(1)

CREDENTIALS_PATH = os.environ.get("GSC_CREDENTIALS_PATH")
SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]


def get_service():
    """Build the Search Console API service."""
    if not CREDENTIALS_PATH:
        print("Error: GSC_CREDENTIALS_PATH not set", file=sys.stderr)
        sys.exit(1)
    if not os.path.exists(CREDENTIALS_PATH):
        print(f"Error: Credentials file not found: {CREDENTIALS_PATH}", file=sys.stderr)
        sys.exit(1)

    credentials = service_account.Credentials.from_service_account_file(
        CREDENTIALS_PATH, scopes=SCOPES
    )
    return build("searchconsole", "v1", credentials=credentials)


def discover(site_url):
    """Show top pages and queries from GSC."""
    service = get_service()

    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - timedelta(days=180)).strftime("%Y-%m-%d")

    print(f"=== Top Pages ({start_date} to {end_date}) ===\n")

    response = service.searchanalytics().query(
        siteUrl=site_url,
        body={
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": ["page"],
            "rowLimit": 30,
            "type": "web",
        },
    ).execute()

    for row in response.get("rows", []):
        page = row["keys"][0]
        clicks = int(row["clicks"])
        impressions = int(row["impressions"])
        ctr = row["ctr"] * 100
        position = row["position"]
        print(f"  {page[:70]:70s}  clicks={clicks:>6}  imp={impressions:>8}  ctr={ctr:>5.1f}%  pos={position:>5.1f}")

    print(f"\n=== Top Queries ({start_date} to {end_date}) ===\n")

    response = service.searchanalytics().query(
        siteUrl=site_url,
        body={
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": ["query"],
            "rowLimit": 30,
            "type": "web",
        },
    ).execute()

    for row in response.get("rows", []):
        query = row["keys"][0]
        clicks = int(row["clicks"])
        impressions = int(row["impressions"])
        ctr = row["ctr"] * 100
        position = row["position"]
        print(f"  {query[:50]:50s}  clicks={clicks:>6}  imp={impressions:>8}  ctr={ctr:>5.1f}%  pos={position:>5.1f}")


def pull_page_data(site_url, url_filter=None):
    """Pull per-page performance data from GSC."""
    service = get_service()

    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - timedelta(days=180)).strftime("%Y-%m-%d")

    body = {
        "startDate": start_date,
        "endDate": end_date,
        "dimensions": ["page"],
        "rowLimit": 5000,
        "type": "web",
    }

    if url_filter:
        body["dimensionFilterGroups"] = [
            {
                "filters": [
                    {
                        "dimension": "page",
                        "operator": "contains",
                        "expression": url_filter,
                    }
                ]
            }
        ]

    response = service.searchanalytics().query(siteUrl=site_url, body=body).execute()
    return response.get("rows", [])


def pull_queries_per_page(site_url, page_url):
    """Pull top queries driving traffic to a specific page."""
    service = get_service()

    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - timedelta(days=180)).strftime("%Y-%m-%d")

    response = service.searchanalytics().query(
        siteUrl=site_url,
        body={
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": ["query"],
            "dimensionFilterGroups": [
                {
                    "filters": [
                        {
                            "dimension": "page",
                            "operator": "equals",
                            "expression": page_url,
                        }
                    ]
                }
            ],
            "rowLimit": 10,
            "type": "web",
        },
    ).execute()
    return response.get("rows", [])


def main():
    parser = argparse.ArgumentParser(description="Pull Google Search Console data for content audit")
    parser.add_argument("--discover", action="store_true", help="Discover top pages and queries")
    parser.add_argument("--output", "-o", type=str, help="Output CSV file path")
    parser.add_argument("--site-url", type=str, required=True, help="GSC site URL (e.g. https://example.com)")
    parser.add_argument("--url-filter", type=str, help="Filter pages containing this string (e.g. /blog/)")
    parser.add_argument("--include-queries", action="store_true", help="Include top search queries per page (slower)")
    args = parser.parse_args()

    if args.discover:
        discover(args.site_url)
        return

    if not args.output:
        print("Error: --output required (or use --discover)", file=sys.stderr)
        sys.exit(1)

    print("Pulling page data from GSC...")
    page_data = pull_page_data(args.site_url, args.url_filter)

    rows = []
    for i, row in enumerate(page_data):
        page_url = row["keys"][0]
        clicks = int(row["clicks"])
        impressions = int(row["impressions"])
        ctr = round(row["ctr"] * 100, 1)
        position = round(row["position"], 1)

        top_queries = ""
        if args.include_queries:
            if i % 20 == 0:
                print(f"  Pulling queries... ({i}/{len(page_data)})")
            query_rows = pull_queries_per_page(args.site_url, page_url)
            top_queries = "; ".join(
                f"{r['keys'][0]} ({int(r['clicks'])})" for r in query_rows[:5]
            )

        rows.append({
            "URL": page_url,
            "Clicks (6mo)": clicks,
            "Impressions (6mo)": impressions,
            "CTR (%)": ctr,
            "Avg Position": position,
            "Top Queries": top_queries,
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
