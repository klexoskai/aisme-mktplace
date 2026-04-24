# Data Sources for SME Targeting

## Overview

This document maps all available data sources for building and enriching the cold outreach list. Sources are ranked by signal quality and ease of access.

---

## 1. ACRA Open Data (Free, Public)

**What it is:** Singapore's national business registry. 2M+ entity records updated monthly.

**Dataset ID:** `d_3f960c10fed6145404ca7b821f263b87`  
**API:** `https://data.gov.sg/api/action/datastore_search?resource_id=<dataset_id>`  
**Docs:** https://data.gov.sg/collections/1/view

**Available fields:**
| Field | Usefulness |
|---|---|
| `uen` | Unique identifier — links to all other ACRA data |
| `entity_name` | Used for keyword classification into verticals |
| `uen_status_desc` | `Registered` / `Deregistered` — filter to Registered only |
| `entity_type_desc` | `Local Company` / `Sole Prop` / `LLP` — proxy for formalisation |
| `uen_issue_date` | Company age — proxy for SME stage |
| `reg_street_name` + `reg_postal_code` | Location — useful for field outreach or postal targeting |

**What it does NOT have:** Revenue, headcount, industry code, contact info.

**Rate limits:** ~1 req/10s on free tier. Sign up at https://data.gov.sg for a key.

---

## 2. ACRA Corporate Entities Dataset — Extended (Free, Public)

**What it is:** A richer version of the UEN dataset (Collection 2), organised as 27 CSV files (A–Z + others). Contains SSIC industry codes in addition to basic fields.

**Collection ID:** `2`  
**Metadata API:** `https://api-production.data.gov.sg/v2/public/api/collections/2/metadata`  
**Docs:** https://data.gov.sg/collections/2/view

**Key additional field:**
| Field | Usefulness |
|---|---|
| `ssic_code` (primary + secondary) | Singapore Standard Industrial Classification code — enables **industry-level filtering without keyword matching** |

**SSIC codes relevant to our verticals:**
```
# Accounting / Bookkeeping
69201 — Accounting and auditing activities
69202 — Bookkeeping activities
69209 — Other activities auxiliary to financial service activities

# Renovation / Contractors
41001 — Construction of residential buildings
41009 — Construction of other buildings
43110 — Demolition work
43120 — Site preparation
43210 — Electrical installation
43220 — Plumbing, heat & air-conditioning installation
43290 — Other construction installation
43300 — Building completion and finishing (includes painting, tiling, carpentry)
43910 — Roofing activities
74100 — Specialised design activities (includes interior design)
```

**Recommended:** Use SSIC codes from Collection 2 instead of keyword matching on entity names for higher precision.

---

## 3. ACRA Financial Information Query (FIQ) API — XBRL Data

**What it is:** ACRA's paid API that returns financial data from XBRL filings (annual financial statements that companies submit as part of their Annual Return).

**Access:** Must apply via ACRA API Marketplace: https://www.acra.gov.sg/resources/eservice-tools-portals/api-marketplace/

**What XBRL filings contain (per ACRA 2021 Taxonomy):**
| Financial field | Signal value for targeting |
|---|---|
| Revenue / Turnover | Primary filter — target S$500K–S$10M range (established SME) |
| Profit after tax | Indicates margin health — higher margin = more budget for automation |
| Total assets | Secondary size signal |
| Total equity | Financial stability indicator |
| Financial year-end date | Useful for timing outreach (post-FYE = reflection period) |
| Auditor name | Tells you if they have an external auditor (more formal) |

**Critical caveat — who files XBRL:**
- **Required:** Singapore-incorporated companies with revenue > S$500K (roughly)
- **Exempt:** Dormant companies, insolvent companies (file PDF instead), very small sole props
- **Result:** XBRL coverage skews toward established Local Companies — exactly the target profile

**Why this is valuable:** Revenue from XBRL lets you replace the age/type heuristic scoring in `acra_pipeline.py` with an **actual financial filter**:
```
Target: Revenue S$500K–S$10M AND vertical keyword match AND Registered status
```
This is dramatically more precise than the current proxy scoring.

**Current limitation:** The FIQ API requires a subscription — pricing not publicly listed, requires direct ACRA engagement. As a 2-man team in validation stage, use the free SSIC-based approach first, then layer in FIQ once you have traction.

---

## 4. Bizfile (Manual, Free per lookup)

**What it is:** ACRA's public company profile portal. Each company page shows:
- Paid-up capital (proxy for size)
- Number of officers / directors
- Registered address
- Business activities (SSIC description)
- Annual return filing history

**URL pattern:** `https://www.bizfile.gov.sg/` → search by UEN or entity name

**Use case:** Manual enrichment of top 50–100 shortlisted companies before outreach.

---

## Recommended Data Pipeline (Prioritised)

```
Step 1 [Free, automated]
  └─ ACRA Collection 2 (SSIC codes) 
     → filter by Registered status + target SSIC codes
     → ~5,000–15,000 companies

Step 2 [Free, automated]  
  └─ Score by entity type + company age
     → shortlist top 500 Priority 4–5 companies

Step 3 [Free, manual]
  └─ Bizfile lookup on top 100
     → check paid-up capital, officer count, filing recency

Step 4 [Paid, when ready]
  └─ ACRA FIQ API (XBRL)
     → filter by revenue band S$500K–S$10M
     → highly targeted list of ~200–500 companies
```

---

## What Revenue Data Is NOT Available (Publicly)

- No revenue field in the free ACRA open dataset
- No headcount data at company level (only sector-level aggregates from SingStat)
- Singstat enterprise datasets show revenue distributions by industry but not by individual company
- IRAS tax data is not publicly accessible at entity level

The XBRL/FIQ route is the only programmatic path to individual company revenue.
