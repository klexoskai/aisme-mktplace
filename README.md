# AI SME Marketplace

A marketplace that helps small businesses in Singapore map their business workflows and connects them with vetted AI automation builders to optimise, materialise, and automate those workflows.

## Project Status
🟡 **Ideation / Validation** — Building outreach list and running discovery calls

## Repository Structure

```
outreach/
  scripts/
    acra_pipeline.py     # Pulls & filters ACRA registered entities by vertical
  docs/
    data-sources.md      # All data sources available for SME targeting (ACRA, XBRL, Bizfile)
    target-verticals.md  # ICP, SSIC codes, pain points, and outreach guide per vertical
```

## Target Verticals (Phase 1)
1. **Accounting / Bookkeeping Firms** — SSIC 69201, 69202
2. **Renovation / Interior Design / Contractors** — SSIC 43300, 43210, 74100

## Quick Start — Run the Outreach Pipeline

```bash
# Install dependencies
pip install requests

# Run (free tier — takes ~3hrs for 100k records due to rate limits)
python3 outreach/scripts/acra_pipeline.py

# Faster: add your data.gov.sg API key to the script
# API_KEY = "Bearer <your_key>"
# SLEEP_SEC = 2
```

Output: `acra_targets.csv` — prioritised list with LinkedIn search URLs

## Data Sources
See [`outreach/docs/data-sources.md`](outreach/docs/data-sources.md) for full breakdown including XBRL/FIQ API access for revenue-based filtering.
