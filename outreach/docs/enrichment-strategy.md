# Contact Enrichment Strategy

## The Core Problem

ACRA open data gives you company names and registration details — but **no contact info**. Director names, emails, and phone numbers are not in the public dataset. This document maps every available route to get them.

---

## Enrichment Sources — Ranked by Fit for Singapore SMEs

### Tier 1: Free / Low Cost, Use First

| Source | What you get | Coverage for SG SMEs | Cost |
|---|---|---|---|
| **Bizfile (ACRA)** | Director name, registered address, paid-up capital | 100% — every registered company | S$5.50 per company profile |
| **Hunter.io** | Founder/director email from company domain | ~20–35% for SG SMEs | 25 free/month; $49/month for 500 |
| **SerpAPI** | Company website domain from Google search | ~60–70% (find domain first) | 100 free/month; $50/month for 5000 |
| **LinkedIn** | Full contact + title + mutual connections | High for professional services | Free (manual); Sales Navigator $99/month |

### Tier 2: Paid, Better Coverage

| Source | What you get | Coverage for SG SMEs | Cost |
|---|---|---|---|
| **Apollo.io** | Email + phone + LinkedIn from 275M+ database | ~30–45% for SG SMEs | 50 free exports/month; $59/month |
| **Lusha** | Mobile phone numbers, works well in Asia | ~25–35% for SG SMEs | Credits-based; ~$49/month |
| **Snov.io** | Email finder + verifier + drip campaigns | ~25–30% for SG SMEs | $39/month, good for small teams |

### Tier 3: Do Not Use (for this use case)

| Source | Why not |
|---|---|
| Bulk SG email database vendors (eSalesClub, BinaryClues) | Low accuracy, stale data, legal/spam risk, not founder-targeted |
| ZoomInfo / Cognism | Enterprise pricing ($15K+/year), overkill for validation stage |

---

## Recommended Waterfall (2-Man Team, Validation Stage)

```
For each company in acra_targets.csv (priority >= 4):

1. SerpAPI Google search → find domain
   └── ~60% will have a findable domain

2. Hunter.io domain search → find founder email
   └── ~20–35% match rate
   └── Prioritise emails with "founder", "owner", "director" in title

3. Apollo.io fallback → search by company name + Singapore
   └── Adds ~10–15% incremental coverage

4. LinkedIn manual lookup → for top 50 priority targets
   └── Search by company name, filter by founder/director title

5. Bizfile S$5.50 purchase → for companies with no email found
   └── Gives you director name → then search LinkedIn by name
   └── Recommended for top 20 "must-reach" targets only
```

**Realistic combined coverage:** 40–55% of priority companies will have at least a name + email after steps 1–4.

---

## Running the Enrichment Script

```bash
# Install dependencies
pip install requests

# Set API keys (get free accounts at each service)
export HUNTER_API_KEY="your_key_here"
export APOLLO_API_KEY="your_key_here"
export SERPAPI_KEY="your_key_here"

# Run (enriches top 200 priority companies by default)
python3 outreach/scripts/enrich_contacts.py
```

Output: `acra_enriched.csv` — adds these columns to your existing CSV:

| Column | Source |
|---|---|
| `domain` | SerpAPI / domain pattern matching |
| `contact_name` | Hunter.io / Apollo.io |
| `contact_email` | Hunter.io / Apollo.io |
| `contact_title` | Hunter.io / Apollo.io |
| `contact_phone` | Apollo.io / Lusha |
| `linkedin_url` | Apollo.io |
| `email_confidence` | Hunter.io confidence score (0–100) |
| `enrichment_source` | Which tool found the data |
| `bizfile_needed` | YES = needs manual Bizfile purchase |

---

## PDPA Compliance Note (Singapore)

Singapore's Personal Data Protection Act (PDPA) applies to how you use this data:

- **Business contact info** (work email, company phone) used for B2B outreach is **generally permitted** under the "business contact information" exception
- You must **include an opt-out** in every outreach message ("Reply STOP to unsubscribe")
- Do **not** use personal emails (Gmail, Hotmail) or personal mobile numbers obtained without consent
- Cold email is legal in Singapore for B2B but must be honest about who you are

Safe outreach template footer:
> *You're receiving this because [your company] identified [their company] as a potential fit for our marketplace. To unsubscribe, reply "unsubscribe" and we'll remove you immediately.*

---

## Free Tier Budget for 200 Companies

| Tool | Free tier | Cost if maxed |
|---|---|---|
| SerpAPI | 100 searches/month | $50/month for 5000 |
| Hunter.io | 25 searches/month | $49/month for 500 |
| Apollo.io | 50 exports/month | $59/month for unlimited |
| Bizfile | Manual, S$5.50 each | S$275 for top 50 |

**Total to enrich 200 companies:** ~S$100–150 (paid tiers) or S$0 + manual Bizfile work (free tiers, slower).

For a validation run of 50 companies, free tiers are sufficient.
