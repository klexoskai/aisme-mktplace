"""
Contact Enrichment Pipeline
============================
Takes the acra_targets.csv output and attempts to enrich each company with:
  1. Company website / domain (via Google Custom Search or SerpAPI)
  2. Founder/director email (via Hunter.io domain search)
  3. Director name (via Bizfile S$5.50 business profile, or LinkedIn)
  4. Phone number (via Apollo.io enrichment API)

Then writes an enriched CSV ready for outreach sequencing.

SETUP
-----
You need at least ONE of these API keys to get meaningful results:
  - HUNTER_API_KEY    → https://hunter.io (50 free searches/month)
  - APOLLO_API_KEY    → https://apollo.io (free tier: 50 exports/month)
  - SERPAPI_KEY       → https://serpapi.com (100 free searches/month)

Set them as environment variables or paste directly below.

ENRICHMENT STRATEGY (WATERFALL)
---------------------------------
For each company:
  Step 1: Google search "{entity_name} Singapore" → extract domain from top result
  Step 2: Hunter.io domain search → get founder/owner email + name
  Step 3: If Hunter fails → Apollo company search → get contacts
  Step 4: Manual fallback note added for Bizfile lookup (S$5.50/company)

REALISTIC COVERAGE EXPECTATIONS
---------------------------------
Singapore SMEs are UNDERREPRESENTED in Western B2B databases.
  - Hunter.io:   ~20–35% match rate for SG SMEs (better for professional services)
  - Apollo.io:   ~30–45% match rate (larger database, but thinner on SG SMEs)
  - Bizfile:     100% coverage for director names (paid, S$5.50 each)

For cold outreach at scale, combine:
  - Automated enrichment (Hunter + Apollo) for ~40% coverage
  - Manual Bizfile for your top 50 priority targets
"""

import csv
import os
import time
import json
import requests
from pathlib import Path

# ── CONFIG ────────────────────────────────────────────────────────────────────

INPUT_CSV  = "acra_targets.csv"          # output from acra_pipeline.py
OUTPUT_CSV = "acra_enriched.csv"

# API Keys — set as env vars or paste here
HUNTER_API_KEY = os.getenv("HUNTER_API_KEY", "")       # https://hunter.io/api-keys
APOLLO_API_KEY = os.getenv("APOLLO_API_KEY", "")       # https://app.apollo.io/#/settings/integrations/api
SERPAPI_KEY    = os.getenv("SERPAPI_KEY", "")          # https://serpapi.com/manage-api-key

# Only enrich companies with priority score >= this threshold
MIN_PRIORITY = 4

# Max companies to enrich per run (cost control)
MAX_ENRICH = 200

SLEEP_BETWEEN_CALLS = 1.5  # seconds


# ── DOMAIN FINDER ─────────────────────────────────────────────────────────────

def find_domain_serpapi(entity_name: str) -> str | None:
    """Use SerpAPI Google search to find the company's website domain."""
    if not SERPAPI_KEY:
        return None
    try:
        r = requests.get("https://serpapi.com/search", params={
            "engine": "google",
            "q": f'{entity_name} Singapore official website',
            "api_key": SERPAPI_KEY,
            "num": 3,
        }, timeout=10)
        results = r.json().get("organic_results", [])
        for result in results:
            link = result.get("link", "")
            # Skip directories and social platforms
            skip = ["linkedin", "facebook", "instagram", "yellowpages",
                    "sgpbusiness", "acra", "bizfile", "gobusiness", "data.gov"]
            if any(s in link for s in skip):
                continue
            # Extract domain
            from urllib.parse import urlparse
            domain = urlparse(link).netloc.replace("www.", "")
            if domain:
                return domain
    except Exception as e:
        print(f"    [SerpAPI error] {e}")
    return None


def find_domain_free(entity_name: str) -> str | None:
    """
    Fallback: try common domain patterns based on entity name.
    Useful when no API key available.
    """
    # Strip legal suffixes
    clean = (entity_name.lower()
             .replace(" pte. ltd.", "").replace(" pte ltd", "")
             .replace(" llp", "").replace(" sdn bhd", "")
             .replace(" (s)", "").replace("&", "and")
             .strip())
    # Remove special chars, replace spaces with hyphens
    import re
    slug = re.sub(r'[^a-z0-9\s-]', '', clean).strip().replace(' ', '-')
    slug = re.sub(r'-+', '-', slug)

    # Try .com.sg first, then .sg, then .com
    candidates = [f"{slug}.com.sg", f"{slug}.sg", f"{slug}.com"]
    for domain in candidates:
        try:
            r = requests.head(f"https://{domain}", timeout=3, allow_redirects=True)
            if r.status_code < 400:
                return domain
        except Exception:
            continue
    return None


# ── HUNTER.IO ─────────────────────────────────────────────────────────────────

def hunter_domain_search(domain: str) -> dict:
    """
    Search Hunter.io for emails associated with a domain.
    Returns best contact (prefers founder/owner/director titles).
    Free tier: 25 searches/month (upgraded: 500+/month at $49)
    """
    if not HUNTER_API_KEY or not domain:
        return {}
    try:
        r = requests.get("https://api.hunter.io/v2/domain-search", params={
            "domain": domain,
            "api_key": HUNTER_API_KEY,
            "limit": 10,
        }, timeout=10)
        data = r.json().get("data", {})
        emails = data.get("emails", [])
        if not emails:
            return {}

        # Prefer founder/owner/director titles
        priority_titles = ["founder", "owner", "director", "managing director",
                           "ceo", "md", "principal", "partner"]
        for email_rec in emails:
            title = (email_rec.get("position") or "").lower()
            if any(t in title for t in priority_titles):
                return {
                    "contact_name":  f"{email_rec.get('first_name','')} {email_rec.get('last_name','')}".strip(),
                    "contact_email": email_rec.get("value", ""),
                    "contact_title": email_rec.get("position", ""),
                    "email_confidence": email_rec.get("confidence", 0),
                    "source": "hunter.io"
                }

        # Fallback: return first email found
        e = emails[0]
        return {
            "contact_name":  f"{e.get('first_name','')} {e.get('last_name','')}".strip(),
            "contact_email": e.get("value", ""),
            "contact_title": e.get("position", ""),
            "email_confidence": e.get("confidence", 0),
            "source": "hunter.io"
        }
    except Exception as ex:
        print(f"    [Hunter error] {ex}")
        return {}


# ── APOLLO.IO ─────────────────────────────────────────────────────────────────

def apollo_company_search(entity_name: str, domain: str = None) -> dict:
    """
    Search Apollo.io for a company and return founder/owner contact.
    Free tier: 50 exports/month. Paid from $59/month.
    Apollo has better SG SME coverage than Hunter for smaller firms.
    """
    if not APOLLO_API_KEY:
        return {}
    try:
        # Search for people at the company with founder/owner titles
        payload = {
            "api_key": APOLLO_API_KEY,
            "q_organization_name": entity_name,
            "person_titles": ["founder", "owner", "director", "managing director", "ceo"],
            "person_locations": ["Singapore"],
            "page": 1,
            "per_page": 5,
        }
        if domain:
            payload["q_organization_domains"] = [domain]

        r = requests.post(
            "https://api.apollo.io/v1/mixed_people/search",
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=10
        )
        people = r.json().get("people", [])
        if not people:
            return {}

        p = people[0]
        email = p.get("email") or ""
        phone = ""
        if p.get("phone_numbers"):
            phone = p["phone_numbers"][0].get("sanitized_number", "")

        return {
            "contact_name":  p.get("name", ""),
            "contact_email": email,
            "contact_title": p.get("title", ""),
            "contact_phone": phone,
            "linkedin_url":  p.get("linkedin_url", ""),
            "source": "apollo.io"
        }
    except Exception as ex:
        print(f"    [Apollo error] {ex}")
        return {}


# ── MAIN ──────────────────────────────────────────────────────────────────────

def enrich(row: dict) -> dict:
    """Run the full enrichment waterfall for one company."""
    name = row["entity_name"]
    print(f"  Enriching: {name[:50]}")

    result = {
        "domain": "",
        "contact_name": "",
        "contact_email": "",
        "contact_title": "",
        "contact_phone": "",
        "linkedin_url": "",
        "email_confidence": "",
        "enrichment_source": "",
        "bizfile_needed": "",
    }

    # Step 1: Find domain
    domain = find_domain_serpapi(name) if SERPAPI_KEY else find_domain_free(name)
    result["domain"] = domain or ""
    time.sleep(SLEEP_BETWEEN_CALLS)

    # Step 2: Hunter.io
    if domain and HUNTER_API_KEY:
        hunter_result = hunter_domain_search(domain)
        if hunter_result.get("contact_email"):
            result.update(hunter_result)
            result["enrichment_source"] = "hunter.io"
            time.sleep(SLEEP_BETWEEN_CALLS)
            return result
        time.sleep(SLEEP_BETWEEN_CALLS)

    # Step 3: Apollo.io fallback
    if APOLLO_API_KEY:
        apollo_result = apollo_company_search(name, domain)
        if apollo_result.get("contact_email") or apollo_result.get("contact_name"):
            result.update(apollo_result)
            result["enrichment_source"] = "apollo.io"
            time.sleep(SLEEP_BETWEEN_CALLS)
            return result
        time.sleep(SLEEP_BETWEEN_CALLS)

    # Step 4: Flag for manual Bizfile enrichment
    result["bizfile_needed"] = "YES"
    result["enrichment_source"] = "manual_required"
    return result


def run():
    print("=" * 60)
    print("  Contact Enrichment Pipeline")
    print("=" * 60)

    if not any([HUNTER_API_KEY, APOLLO_API_KEY, SERPAPI_KEY]):
        print("\n⚠️  WARNING: No API keys configured.")
        print("   Domain guessing will be attempted but match rates will be low.")
        print("   Set HUNTER_API_KEY and/or APOLLO_API_KEY for meaningful results.\n")

    # Load ACRA targets
    input_path = Path(INPUT_CSV)
    if not input_path.exists():
        print(f"ERROR: {INPUT_CSV} not found. Run acra_pipeline.py first.")
        return

    with open(input_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    # Filter to priority targets only
    targets = [r for r in rows if int(r.get("priority_score", 0)) >= MIN_PRIORITY]
    targets = targets[:MAX_ENRICH]

    print(f"\nLoaded {len(rows):,} companies from {INPUT_CSV}")
    print(f"Enriching top {len(targets)} (priority >= {MIN_PRIORITY})\n")

    enriched = []
    manual_needed = 0

    for i, row in enumerate(targets, 1):
        print(f"[{i}/{len(targets)}]", end=" ")
        enrichment = enrich(row)
        row.update(enrichment)
        enriched.append(row)

        if enrichment.get("bizfile_needed") == "YES":
            manual_needed += 1

        # Save incrementally every 25 records
        if i % 25 == 0:
            _write_csv(enriched, OUTPUT_CSV)
            print(f"  → Checkpoint saved ({i} records)")

    _write_csv(enriched, OUTPUT_CSV)

    # Summary
    with_email = sum(1 for r in enriched if r.get("contact_email"))
    with_phone = sum(1 for r in enriched if r.get("contact_phone"))
    sources = {}
    for r in enriched:
        src = r.get("enrichment_source", "none")
        sources[src] = sources.get(src, 0) + 1

    print(f"\n{'='*60}")
    print(f"  DONE")
    print(f"{'='*60}")
    print(f"  Total enriched:      {len(enriched)}")
    print(f"  With email:          {with_email} ({with_email/len(enriched)*100:.0f}%)")
    print(f"  With phone:          {with_phone} ({with_phone/len(enriched)*100:.0f}%)")
    print(f"  Need manual Bizfile: {manual_needed}")
    print(f"  Sources: {sources}")
    print(f"\n  Saved to: {OUTPUT_CSV}")
    print(f"\n  NEXT STEP: Companies flagged bizfile_needed=YES →")
    print(f"  Buy business profile at https://www.bizfile.gov.sg (S$5.50 each)")
    print(f"  This gives you director name, address, paid-up capital.")


def _write_csv(rows: list, path: str):
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    run()
