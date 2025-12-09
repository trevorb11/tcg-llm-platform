# Database Schema - Entity Relationship Diagram

## Overview

This document provides a visual overview of the database schema for the AI-Powered Financing CRM platform.

---

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           CORE DATA LAYER                                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ┌──────────────────────────────────────────────────────────────────────┐  │
│   │                         CONTACTS                                      │  │
│   │  (Master table - 183K+ records)                                      │  │
│   │                                                                       │  │
│   │  • Basic Info: name, email, phone, company                          │  │
│   │  • Location: address, city, state, zip                              │  │
│   │  • Business: industry, revenue, employees                           │  │
│   │  • AI Scores: financing_readiness, intent, credit_estimate          │  │
│   │  • GHL: contact_id, tags, sync status                               │  │
│   └──────────────────────────────────────────────────────────────────────┘  │
│                                    │                                         │
│                    ┌───────────────┴───────────────┐                        │
│                    ▼                               ▼                        │
│   ┌─────────────────────────┐     ┌─────────────────────────┐              │
│   │   ENRICHMENT DATA       │     │   SEGMENTATION          │              │
│   │   (1:Many per contact)  │     │   (Many:Many)           │              │
│   └─────────────────────────┘     └─────────────────────────┘              │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Detailed Entity Relationships

### Core Contact & Enrichment Tables

```
                                    ┌─────────────────┐
                                    │   CONTACTS      │
                                    │   (Master)      │
                                    └────────┬────────┘
                                             │
              ┌──────────────┬───────────────┼───────────────┬──────────────┐
              │              │               │               │              │
              ▼              ▼               ▼               ▼              ▼
    ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐
    │FIRMOGRAPHICS│  │ UCC_FILINGS │  │  BUSINESS   │  │     SOS     │  │   INTENT    │
    │             │  │             │  │   CREDIT    │  │REGISTRATIONS│  │  SIGNALS    │
    │ • ZoomInfo  │  │ • D&B       │  │             │  │             │  │             │
    │ • Clearbit  │  │ • LexisNexis│  │ • D&B       │  │ • Cobalt    │  │ • Bombora   │
    │ • Apollo    │  │             │  │ • Experian  │  │ • State APIs│  │ • G2        │
    └─────────────┘  └──────┬──────┘  │ • Equifax   │  └─────────────┘  └─────────────┘
                           │         └─────────────┘
                           │
                           ▼
                   ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
                   │ UCC_SUMMARY │     │  TRIGGER    │     │  INDUSTRY   │
                   │ (Aggregated)│     │   EVENTS    │     │    DATA     │
                   │             │     │             │     │             │
                   │ • Analysis  │     │ • News      │     │ • DOT/FMCSA │
                   │ • Scoring   │     │ • Funding   │     │ • Licenses  │
                   │ • AI Interp │     │ • Jobs      │     │ • Permits   │
                   └─────────────┘     └─────────────┘     └─────────────┘
```

### Segmentation & Campaign Tables

```
                        ┌─────────────────┐
                        │    SEGMENTS     │
                        │                 │
                        │ • AI Criteria   │
                        │ • Messaging     │
                        │ • Stats         │
                        └────────┬────────┘
                                 │
              ┌──────────────────┼──────────────────┐
              │                  │                  │
              ▼                  ▼                  ▼
    ┌─────────────────┐  ┌─────────────┐  ┌─────────────────┐
    │SEGMENT_CONTACTS │  │  CAMPAIGNS  │  │   GHL SYNC      │
    │  (Junction)     │  │             │  │   (via Tags)    │
    │                 │  │ • Content   │  │                 │
    │ • Contact refs  │  │ • Schedule  │  │ • Tag name      │
    │ • Match scores  │  │ • Analytics │  │ • Sync status   │
    │ • GHL tag sync  │  │ • A/B Tests │  │                 │
    └────────┬────────┘  └──────┬──────┘  └─────────────────┘
             │                  │
             │                  ▼
             │         ┌─────────────────┐
             │         │    CAMPAIGN     │
             │         │   RECIPIENTS    │
             │         │                 │
             │         │ • Personalized  │
             │         │ • Engagement    │
             │         │ • Tracking      │
             └────────►└─────────────────┘
                              │
                              ▼
                       ┌─────────────┐
                       │  CONTACTS   │
                       └─────────────┘
```

---

## Table Relationships Summary

### One-to-Many (Contact → Enrichment)

| Parent Table | Child Table | Relationship | Description |
|--------------|-------------|--------------|-------------|
| contacts | firmographics | 1:N | Multiple data sources over time |
| contacts | ucc_filings | 1:N | Multiple UCC filings per company |
| contacts | business_credit | 1:N | Credit reports from multiple bureaus |
| contacts | sos_registrations | 1:N | Registrations in multiple states |
| contacts | intent_signals | 1:N | Multiple intent topics/dates |
| contacts | trigger_events | 1:N | Multiple business events |
| contacts | industry_data | 1:N | Industry-specific data points |

### One-to-One (Contact → Summary)

| Parent Table | Child Table | Relationship | Description |
|--------------|-------------|--------------|-------------|
| contacts | ucc_summary | 1:1 | Aggregated UCC analysis |

### Many-to-Many (Contacts ↔ Segments)

| Table A | Junction Table | Table B | Description |
|---------|----------------|---------|-------------|
| contacts | segment_contacts | segments | Contacts can belong to multiple segments |
| contacts | campaign_recipients | campaigns | Contacts can receive multiple campaigns |

---

## Key Fields by Table

### contacts (Master Table)

```
┌────────────────────────────────────────────────────────────────────────┐
│                             CONTACTS                                    │
├────────────────────────────────────────────────────────────────────────┤
│ IDENTIFIERS                                                             │
│   id (UUID, PK)          - Internal unique ID                          │
│   ghl_contact_id         - GoHighLevel sync ID                         │
│                                                                         │
│ CONTACT INFO                                                            │
│   first_name, last_name  - Contact person                              │
│   email, phone, mobile   - Contact methods                             │
│                                                                         │
│ COMPANY INFO                                                            │
│   company_name           - Business name                               │
│   dba_name               - "Doing Business As"                         │
│   website                - Company website                             │
│                                                                         │
│ LOCATION                                                                │
│   address_line1/2        - Street address                              │
│   city, state, zip_code  - Location details                            │
│                                                                         │
│ BUSINESS CLASSIFICATION                                                 │
│   industry               - Primary industry                            │
│   naics_code, sic_code   - Industry codes                              │
│   business_type          - LLC, Corp, etc.                             │
│                                                                         │
│ FINANCIAL (Original/Uploaded)                                           │
│   revenue_reported       - Self-reported revenue                       │
│   employees_reported     - Self-reported employees                     │
│   funding_purpose        - Why they need financing                     │
│   funding_amount_needed  - Requested amount                            │
│                                                                         │
│ AI SCORES (Calculated)                                                  │
│   ai_financing_readiness_score  - 0-100, likelihood to qualify         │
│   ai_intent_score               - 0-100, buying intent level           │
│   ai_credit_estimate_score      - 0-100, estimated creditworthiness    │
│   ai_priority_rank              - Ranking within segment               │
│   ai_recommended_products       - JSON array of product suggestions    │
│                                                                         │
│ WORKFLOW                                                                │
│   status                 - new/contacted/qualified/opportunity/etc.    │
│   assigned_to            - Sales rep assignment                        │
│                                                                         │
│ GHL SYNC                                                                │
│   ghl_tags               - Array of GHL tags                           │
│   ghl_last_sync          - Last sync timestamp                         │
│                                                                         │
│ ENRICHMENT STATUS                                                       │
│   enrichment_status      - pending/partial/complete/failed             │
│   last_enriched_at       - When enrichment last ran                    │
└────────────────────────────────────────────────────────────────────────┘
```

### firmographics (Company Data)

```
┌────────────────────────────────────────────────────────────────────────┐
│                           FIRMOGRAPHICS                                 │
├────────────────────────────────────────────────────────────────────────┤
│ SOURCE                                                                  │
│   data_source            - zoominfo/clearbit/apollo                    │
│   source_company_id      - ID from source system                       │
│   match_confidence       - How confident in the match                  │
│                                                                         │
│ COMPANY IDENTIFIERS                                                     │
│   legal_name             - Official business name                      │
│   duns_number            - D&B identifier                              │
│   ein                    - Tax ID (encrypted)                          │
│                                                                         │
│ SIZE METRICS                                                            │
│   revenue_exact          - Precise revenue figure                      │
│   revenue_range          - Revenue bracket                             │
│   employee_count         - Number of employees                         │
│   year_founded           - When established                            │
│                                                                         │
│ GROWTH INDICATORS                                                       │
│   growth_score           - 0-100 growth trajectory                     │
│   hiring_velocity        - Jobs posted in 90 days                      │
│   funding_total          - Total funding raised                        │
│   funding_stage          - seed/series_a/etc.                          │
│                                                                         │
│ TECHNOLOGY                                                              │
│   tech_stack             - Software they use                           │
│   annual_it_spend        - IT budget estimate                          │
└────────────────────────────────────────────────────────────────────────┘
```

### ucc_filings (Financing History)

```
┌────────────────────────────────────────────────────────────────────────┐
│                            UCC_FILINGS                                  │
├────────────────────────────────────────────────────────────────────────┤
│ FILING IDENTIFICATION                                                   │
│   filing_number          - Unique filing ID                            │
│   jurisdiction           - State filed in                              │
│   filing_type            - original/amendment/continuation             │
│   filing_status          - active/terminated/expired                   │
│   filing_date            - When filed                                  │
│                                                                         │
│ PARTIES                                                                 │
│   debtor_name            - Company being financed                      │
│   secured_party_name     - Lender name                                 │
│   secured_party_type     - bank/equipment_lender/mca/factor            │
│                                                                         │
│ COLLATERAL                                                              │
│   collateral_type        - equipment/inventory/all_assets              │
│   collateral_description - Full description                            │
│   estimated_amount       - Financing amount (if available)             │
│                                                                         │
│ ANALYSIS FLAGS (AI-generated)                                           │
│   is_equipment_financing - Equipment loan detected                     │
│   is_working_capital     - Working capital loan detected               │
│   is_mca_or_alternative  - Alternative lender detected                 │
│   financing_recency_days - Days since this filing                      │
└────────────────────────────────────────────────────────────────────────┘
```

### ucc_summary (Aggregated Analysis)

```
┌────────────────────────────────────────────────────────────────────────┐
│                            UCC_SUMMARY                                  │
├────────────────────────────────────────────────────────────────────────┤
│ FILING COUNTS                                                           │
│   total_filings          - All-time UCC count                          │
│   active_filings         - Currently active                            │
│   terminated_filings     - Paid off                                    │
│                                                                         │
│ TIMING                                                                  │
│   first_filing_date      - First ever financing                        │
│   most_recent_filing_date - Latest activity                            │
│   days_since_last_filing - Recency indicator                           │
│   filing_frequency       - frequent/occasional/rare/none               │
│                                                                         │
│ LENDER ANALYSIS                                                         │
│   unique_lenders         - Number of different lenders                 │
│   lender_types           - Types: [bank, mca, equipment]               │
│   known_lenders          - Actual lender names                         │
│   has_bank_relationship  - Has traditional bank financing              │
│   has_alternative_lending - Has MCA or alt lenders                     │
│                                                                         │
│ RISK INDICATORS                                                         │
│   stacking_risk_score    - Multiple recent filings = high              │
│   has_all_assets_filing  - Heavily leveraged indicator                 │
│                                                                         │
│ AI ANALYSIS                                                             │
│   ai_financing_behavior  - active_borrower/conservative/overleveraged  │
│   ai_ucc_interpretation  - Claude's detailed analysis                  │
│   ai_recommended_approach - How to approach this contact               │
└────────────────────────────────────────────────────────────────────────┘
```

---

## Scoring Algorithm Components

The `ai_financing_readiness_score` is calculated from multiple enrichment sources:

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    AI FINANCING READINESS SCORE                          │
│                         (0-100 scale)                                    │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  BASE SCORE: 50 points                                                   │
│                                                                          │
│  + FIRMOGRAPHICS (up to +25 points)                                      │
│    • Revenue > $500K: +10                                                │
│    • Revenue > $1M: +5 (additional)                                      │
│    • Years in business >= 2: +5                                          │
│    • Employee growth: +5                                                 │
│                                                                          │
│  + UCC ANALYSIS (up to +20 points)                                       │
│    • Has existing financing: +10 (proven borrower)                       │
│    • Recent filing (< 6 months): +5 (active)                            │
│    • Bank relationship: +5                                               │
│    • MINUS: High stacking risk: -10                                      │
│                                                                          │
│  + CREDIT SIGNALS (up to +15 points)                                     │
│    • PAYDEX > 70: +10                                                    │
│    • Payment trend improving: +5                                         │
│    • MINUS: Bankruptcies/liens: -15                                      │
│                                                                          │
│  + INTENT SIGNALS (up to +15 points)                                     │
│    • Financing-related surge > 70: +10                                   │
│    • Active vendor research: +5                                          │
│                                                                          │
│  + TRIGGER EVENTS (up to +10 points)                                     │
│    • Recent funding round: +5                                            │
│    • Expansion signals: +5                                               │
│    • Contract wins: +5                                                   │
│                                                                          │
│  FINAL SCORE = MIN(calculated_score, 100)                                │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Query Examples

### Find High-Intent Contacts with Recent UCC Activity

```sql
SELECT
    c.company_name,
    c.ai_financing_readiness_score,
    f.revenue_exact,
    u.most_recent_filing_date,
    u.ai_financing_behavior,
    i.surge_score as intent_score
FROM contacts c
LEFT JOIN firmographics f ON f.contact_id = c.id
LEFT JOIN ucc_summary u ON u.contact_id = c.id
LEFT JOIN intent_signals i ON i.contact_id = c.id AND i.is_financing_related = TRUE
WHERE c.ai_financing_readiness_score > 75
  AND u.most_recent_filing_date > CURRENT_DATE - INTERVAL '6 months'
  AND f.revenue_exact > 500000
ORDER BY c.ai_financing_readiness_score DESC
LIMIT 100;
```

### Get Enrichment Coverage Stats

```sql
SELECT
    COUNT(*) as total_contacts,
    COUNT(CASE WHEN enrichment_status = 'complete' THEN 1 END) as fully_enriched,
    COUNT(CASE WHEN enrichment_status = 'partial' THEN 1 END) as partially_enriched,
    COUNT(CASE WHEN enrichment_status = 'pending' THEN 1 END) as pending,
    ROUND(COUNT(CASE WHEN enrichment_status = 'complete' THEN 1 END)::numeric / COUNT(*) * 100, 1) as pct_complete
FROM contacts
WHERE is_deleted = FALSE;
```

### Find Contacts by Segment with Full Enrichment

```sql
SELECT
    c.*,
    f.revenue_exact,
    f.employee_count,
    u.total_filings,
    u.ai_financing_behavior,
    bc.primary_score as credit_score
FROM segment_contacts sc
JOIN contacts c ON c.id = sc.contact_id
JOIN segments s ON s.id = sc.segment_id
LEFT JOIN firmographics f ON f.contact_id = c.id
LEFT JOIN ucc_summary u ON u.contact_id = c.id
LEFT JOIN business_credit bc ON bc.contact_id = c.id
WHERE s.name = 'Construction CA Equipment'
ORDER BY sc.match_score DESC;
```

---

## Data Flow Diagram

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│   CSV/GHL    │     │  ENRICHMENT  │     │     AI       │
│   IMPORT     │────▶│    APIS      │────▶│  ANALYSIS    │
└──────────────┘     └──────────────┘     └──────────────┘
       │                    │                    │
       │                    │                    │
       ▼                    ▼                    ▼
┌──────────────────────────────────────────────────────────┐
│                     CONTACTS TABLE                        │
│                   (Master Records)                        │
└──────────────────────────────────────────────────────────┘
       │                    │                    │
       │                    │                    │
       ▼                    ▼                    ▼
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│ FIRMOGRAPHICS│     │ UCC_FILINGS  │     │   INTENT     │
│              │     │ UCC_SUMMARY  │     │   SIGNALS    │
│  (ZoomInfo)  │     │  (D&B/Lexis) │     │  (Bombora)   │
└──────────────┘     └──────────────┘     └──────────────┘
                            │
                            ▼
                    ┌──────────────┐
                    │   SEGMENTS   │
                    │  (AI-Created)│
                    └──────────────┘
                            │
                            ▼
                    ┌──────────────┐
                    │  CAMPAIGNS   │
                    │  (GHL Push)  │
                    └──────────────┘
                            │
                            ▼
                    ┌──────────────┐
                    │     GHL      │
                    │  (Delivery)  │
                    └──────────────┘
```

---

## Index Strategy

### High-Priority Indexes (Query Performance)

| Table | Index | Purpose |
|-------|-------|---------|
| contacts | company_name (gin_trgm) | Fuzzy company search |
| contacts | ai_financing_readiness_score | Sorting by score |
| contacts | state, industry | Filtering |
| contacts | enrichment_status | Job querying |
| ucc_filings | filing_date DESC | Recent filings |
| ucc_filings | secured_party_name | Lender lookup |
| intent_signals | is_financing_related | Financing intent filter |
| intent_signals | surge_score DESC | High-intent ranking |
| segment_contacts | (segment_id, contact_id) | Membership lookup |

### Composite Indexes

```sql
-- For segment querying with score
CREATE INDEX idx_contacts_segment_query
ON contacts(state, industry, ai_financing_readiness_score DESC)
WHERE is_deleted = FALSE;

-- For campaign recipient lookup
CREATE INDEX idx_recipients_campaign_status
ON campaign_recipients(campaign_id, status);

-- For enrichment job processing
CREATE INDEX idx_contacts_enrichment_queue
ON contacts(enrichment_status, created_at)
WHERE enrichment_status = 'pending';
```
