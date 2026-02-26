---
name: content-audit
description: "Run a 3-column content audit (Job / Evidence / Gap) on any content library. Use when the user wants to audit their content, evaluate what's working, figure out what to create next, identify content gaps, or clean up dead-weight content. Also use when the user mentions 'content audit,' 'content review,' 'what should we write next,' 'content ROI,' 'content performance,' or 'content gaps.' Outputs a flagged inventory with action recommendations."
---

# Content Audit — Job / Evidence / Gap Framework

## Core Principle
The question is never "is this performing?" — it's "what job is this piece doing?" If you can't answer that in one sentence, it's dead weight regardless of the numbers.

## Workflow

### 0. Collect Context (always do this first)
Do NOT run scripts or process data until you have answers to these three questions:
1. **What does your product do?** (one sentence)
2. **Who is your primary ICP?** (who are you trying to reach)
3. **What counts as a conversion?** (signup, download, demo request, etc.)

This context is required to assign Jobs and identify Gaps. Ask once, use throughout.

### 1. Connect Data Source
Ask which analytics provider they use, then help them connect it.

**PostHog** — `scripts/pull_posthog_data.py`
Env vars: `POSTHOG_API_KEY`, `POSTHOG_PROJECT_ID`, `POSTHOG_HOST`
Data: pageviews, unique visitors, referrers, custom conversion events.

**Google Search Console** — `scripts/pull_gsc_data.py`
Env vars: `GSC_CREDENTIALS_PATH` (service account JSON)
Data: clicks, impressions, CTR, avg position, search queries.

**Google Analytics 4** — `scripts/pull_ga4_data.py`
Env vars: `GA4_CREDENTIALS_PATH` (service account JSON)
Data: pageviews, users, bounce rate, session duration, conversions, sources.

Each script has `--discover` (explore data) and `--output` (pull CSV) modes.
Combining two sources (e.g. GSC + PostHog) gives the strongest audit.
If no provider is available, accept a manual inventory.

### 2. Auto-Flag Evidence
Use data thresholds to auto-flag Evidence (Column 2) instantly — no manual review needed:
- **RED**: <50 pageviews AND 0 conversions in 6 months
- **YELLOW**: traffic but 0 conversions, OR conversions but <100 pageviews
- **GREEN**: >100 pageviews AND >0 conversions

Adjust thresholds to the user's scale. A site with 1M visits/mo has different baselines than one with 10k.

### 3. Group and Summarize
Do NOT analyze every row individually. Instead:
1. Group by content type using URL patterns (competitor pages, listicles, guides, product posts, company/culture, changelog)
2. Show per-group summary: count, total traffic, conversion rate, % red/yellow/green
3. Flag duplicate URLs (trailing slash vs non-trailing slash splitting traffic)

Present this summary to the user BEFORE going deeper.

### 4. Deep Audit (Top 20-30 Only)
Apply qualitative analysis only to pieces worth the effort:
- Top 15 by traffic
- Top 5 by conversions
- 5-10 yellow-flagged pieces near the green threshold (biggest opportunities)

For each, fill:
- **The Job:** "This exists to [awareness / consideration / conversion / retention] for [specific ICP]."
- **The Evidence:** One-sentence data summary.
- **The Gap:** What's missing upstream or downstream.
- **Recommended Action:** One specific next step.

Red-flagged content below the traffic threshold gets a bulk recommendation: redirect or cut.

### 5. Save Final CSV
After completing the audit, save a final CSV file with ALL rows — not just the deep-audited ones. Every row must have its flag columns filled:
- Auto-flagged rows: fill Evidence Flag from thresholds, set Job to "Not assessed — below threshold", set Recommended Action to bulk action (redirect/cut).
- Deep-audited rows: fill all columns (Job, Job Flag, Evidence, Evidence Flag, Gap, Recommended Action).

Save to `content-audit-results.csv` (or ask user for preferred filename). The flag columns should contain the literal strings RED, YELLOW, or GREEN so they can be filtered/sorted in any spreadsheet tool.

### 6. Surface the Gaps
After saving the CSV, present a summary in chat:
- Overall health: % red / yellow / green
- Which content groups are working vs dead weight
- Buying journey stages with no coverage
- Top 3-5 pieces to create next (specific job + ICP)
- Top pieces to scale (templatize what's working)
- Duplicate/split URL issues to fix
- Path to the saved CSV file

See [references/framework.md](references/framework.md) for flag definitions and action playbooks.

## Key Rules
- Always collect product context before running anything.
- Never dump 100+ rows of analysis. Summarize, group, then go deep on what matters.
- Every recommendation must tie to a specific ICP and funnel stage.
- Do not recommend "write more content." Recommend filling a specific job for a specific audience.
