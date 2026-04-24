"""
ACRA SME Outreach Pipeline
===========================
Pulls Singapore-registered businesses from the ACRA public dataset and
filters down to high-priority SME targets in two verticals:
  - Accounting / Bookkeeping
  - Renovation / Interior Design / Contractors

Outputs a prioritised CSV ready for LinkedIn enrichment and cold outreach.

SETUP
-----
1. (Optional but recommended) Get a free API key at https://data.gov.sg
   — free tier is rate-limited to ~1 req/10s; a key gives you higher limits
2. Paste your key into API_KEY below, or leave as None for keyless (slower)
3. Run: python3 acra_pipeline.py

OUTPUT
------
acra_targets.csv — sorted by vertical + priority score (5 = best)

WHAT THE PRIORITY SCORE MEANS
------------------------------
5 = Local Company, 3–15 years old, no large-group signals  ← ideal SME
4 = Local Company, age ok, minor signal
3 = Sole Prop / LLP, medium age
2 = Old or new company, or minor group signal
1 = Large group signal (Holdings, International, etc.)
"""

import requests
import json
import time
import csv
from datetime import datetime

# ── CONFIG ────────────────────────────────────────────────────────────────────

DATASET_ID  = "d_3f960c10fed6145404ca7b821f263b87"
BASE_URL    = "https://data.gov.sg/api/action/datastore_search"
OUTPUT_FILE = "acra_targets.csv"

API_KEY     = None          # "Bearer <your_api_key>" — get at data.gov.sg
PAGE_SIZE   = 100           # records per request (max 100 for free tier)
SLEEP_SEC   = 12            # seconds between requests; reduce with API key
MAX_RECORDS = 100_000       # safety cap; remove or increase for full dataset

# ── VERTICAL KEYWORDS ────────────────────────────────────────────────────────
# Matched case-insensitively against entity_name

ACCOUNTING_KEYWORDS = [
    "accounting", "accountants", "accounts", "bookkeeping",
    "audit", "auditors", "taxation", "tax advisory",
    "financial advisory", "corporate secretarial", "cfo services",
    "payroll", "compliance services",
]

RENOVATION_KEYWORDS = [
    "renovation", "interior design", "contractor", "contractors",
    "construction", "builders", "carpentry", "plumbing", "electrical",
    "flooring", "tiling", "painting", "fit-out", "fitout",
    "design & build", "design and build", "m&e engineering",
    "mechanical electrical", "home improvement", "furnishing",
]

# Entity types to include (excludes govt bodies, schools, hospitals)
VALID_ENTITY_TYPES = {
    "Local Company",
    "Sole Proprietorship/ Partnership",
    "Limited Liability Partnership",
}

# Signals that suggest a large group — deprioritise (don't exclude)
LARGE_GROUP_SIGNALS = [
    "group", "holdings", "holding", "international",
    "global", "asia pacific", "worldwide", "corporation",
]

# ── FUNCTIONS ─────────────────────────────────────────────────────────────────

def fetch_page(offset: int) -> dict | None:
    """Fetch one page of Registered entities from ACRA."""
    headers = {"Authorization": API_KEY} if API_KEY else {}
    params = {
        "resource_id": DATASET_ID,
        "filters": json.dumps({"uen_status_desc": "Registered"}),
        "limit": PAGE_SIZE,
        "offset": offset,
    }
    try:
        r = requests.get(BASE_URL, params=params, headers=headers, timeout=30)
        if r.status_code == 429:
            print("  [Rate limited] Sleeping 30s and retrying...")
            time.sleep(30)
            return fetch_page(offset)
        r.raise_for_status()
        return r.json().get("result")
    except Exception as e:
        print(f"  [Error at offset {offset}]: {e}")
        return None


def classify_vertical(name: str) -> str | None:
    """Return vertical label or None if name doesn't match either target."""
    n = name.lower()
    if any(kw in n for kw in ACCOUNTING_KEYWORDS):
        return "Accounting / Bookkeeping"
    if any(kw in n for kw in RENOVATION_KEYWORDS):
        return "Renovation / Contractor"
    return None


def priority_score(rec: dict) -> int:
    """
    Score 1–5. Higher = better outreach target.
    Uses entity type, company age, and name signals as proxies for SME fit
    (ACRA has no revenue or headcount data).
    """
    score = 3
    name = rec["entity_name"].lower()

    # Local Company = more established / formalised than sole prop
    if rec["entity_type_desc"] == "Local Company":
        score += 1

    # Age heuristic: 3–15 years = established but still growth-stage SME
    issue_date = rec.get("uen_issue_date", "")
    try:
        age = datetime.now().year - int(issue_date[:4])
        if 3 <= age <= 15:
            score += 1
        elif age > 20:
            score -= 1   # potentially legacy / inactive-but-registered
        elif age < 1:
            score -= 1   # too new, probably not ready
    except Exception:
        pass

    # Deprioritise large-group signals
    if any(signal in name for signal in LARGE_GROUP_SIGNALS):
        score -= 2

    return max(1, min(5, score))


def linkedin_search_url(entity_name: str) -> str:
    """Pre-built LinkedIn company search URL for manual lookup."""
    query = entity_name.replace(" ", "%20").replace(".", "").replace(",", "")
    return f"https://www.linkedin.com/search/results/companies/?keywords={query}"


# ── MAIN ──────────────────────────────────────────────────────────────────────

def run():
    print("=" * 62)
    print("  ACRA → SME Outreach Pipeline")
    print("=" * 62)

    targets = []
    offset = 0
    total_scanned = 0
    total_registered = None

    while total_scanned < MAX_RECORDS:
        result = fetch_page(offset)

        if result is None:
            print("  Fetch failed — stopping early.")
            break

        if total_registered is None:
            total_registered = result["total"]
            print(f"\n  Total Registered entities in ACRA: {total_registered:,}")
            est_pages = min(total_registered, MAX_RECORDS) // PAGE_SIZE
            print(f"  Estimated pages to scan: ~{est_pages:,} "
                  f"(~{est_pages * SLEEP_SEC / 60:.0f} mins at free-tier rate)\n")

        records = result["records"]
        if not records:
            print("  No more records.")
            break

        for rec in records:
            # Skip non-target entity types
            if rec["entity_type_desc"] not in VALID_ENTITY_TYPES:
                continue

            vertical = classify_vertical(rec["entity_name"])
            if vertical is None:
                continue

            score = priority_score(rec)
            targets.append({
                "priority_score":   score,
                "vertical":         vertical,
                "entity_name":      rec["entity_name"],
                "entity_type":      rec["entity_type_desc"],
                "uen":              rec["uen"],
                "uen_issue_date":   rec.get("uen_issue_date", ""),
                "reg_street":       rec.get("reg_street_name", ""),
                "postal_code":      rec.get("reg_postal_code", ""),
                "linkedin_search":  linkedin_search_url(rec["entity_name"]),
                "outreach_status":  "",   # fill in as you work through the list
                "notes":            "",
            })

        total_scanned += len(records)
        offset += PAGE_SIZE

        if total_scanned % 500 == 0:
            print(f"  Scanned {total_scanned:,} | Targets: {len(targets):,} "
                  f"(Acct: {sum(1 for t in targets if 'Accounting' in t['vertical'])}, "
                  f"Reno: {sum(1 for t in targets if 'Renovation' in t['vertical'])})")

        time.sleep(SLEEP_SEC)

    # Sort: priority desc, then alphabetical within priority
    targets.sort(key=lambda x: (-x["priority_score"], x["entity_name"]))

    # Write CSV
    if targets:
        with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(targets[0].keys()))
            writer.writeheader()
            writer.writerows(targets)

    # Summary
    acct_count = sum(1 for t in targets if "Accounting" in t["vertical"])
    reno_count = sum(1 for t in targets if "Renovation" in t["vertical"])
    p5 = [t for t in targets if t["priority_score"] == 5]

    print(f"\n{'='*62}")
    print(f"  COMPLETE")
    print(f"{'='*62}")
    print(f"  Total scanned:       {total_scanned:,}")
    print(f"  Targets found:       {len(targets):,}")
    print(f"    Accounting:        {acct_count:,}")
    print(f"    Renovation:        {reno_count:,}")
    print(f"  Priority 5 (best):   {len(p5):,}")
    print(f"\n  Top 15 targets (Priority 5):")
    for t in p5[:15]:
        print(f"    [{t['priority_score']}] {t['entity_name'][:50]:<50} | "
              f"{t['vertical'][:12]} | est. {t['uen_issue_date'][:4] if t['uen_issue_date'] else '?'}")
    print(f"\n  Saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    run()
