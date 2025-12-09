-- =============================================================================
-- AI-POWERED FINANCING CRM - COMPLETE DATABASE SCHEMA
-- Designed for enriched lead data with multiple data sources
-- =============================================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";  -- For fuzzy text search

-- =============================================================================
-- CORE TABLES
-- =============================================================================

-- -----------------------------------------------------------------------------
-- CONTACTS: Master contact/company table
-- -----------------------------------------------------------------------------
CREATE TABLE contacts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    ghl_contact_id VARCHAR(100) UNIQUE,  -- GoHighLevel ID for sync

    -- Basic Contact Info
    first_name VARCHAR(100),
    last_name VARCHAR(100),
    email VARCHAR(255),
    phone VARCHAR(50),
    mobile VARCHAR(50),

    -- Company Info (Original/Uploaded)
    company_name VARCHAR(255),
    dba_name VARCHAR(255),  -- "Doing Business As"
    website VARCHAR(255),

    -- Location
    address_line1 VARCHAR(255),
    address_line2 VARCHAR(255),
    city VARCHAR(100),
    state VARCHAR(50),
    zip_code VARCHAR(20),
    country VARCHAR(50) DEFAULT 'USA',

    -- Business Classification (Original)
    industry VARCHAR(100),
    naics_code VARCHAR(10),
    sic_code VARCHAR(10),
    business_type VARCHAR(50),  -- LLC, Corp, Sole Prop, etc.

    -- Original Financial Data (from upload)
    revenue_reported VARCHAR(50),
    employees_reported VARCHAR(50),
    years_in_business_reported INTEGER,
    funding_purpose VARCHAR(100),
    funding_amount_needed DECIMAL(15, 2),

    -- Source Tracking
    lead_source VARCHAR(100),
    lead_source_detail VARCHAR(255),
    upload_batch_id UUID,

    -- Status & Workflow
    status VARCHAR(50) DEFAULT 'new',  -- new, contacted, qualified, opportunity, customer, lost
    assigned_to VARCHAR(100),

    -- AI-Generated Scores (updated by enrichment)
    ai_financing_readiness_score DECIMAL(5, 2),
    ai_intent_score DECIMAL(5, 2),
    ai_credit_estimate_score DECIMAL(5, 2),
    ai_priority_rank INTEGER,
    ai_recommended_products JSONB,
    ai_segment_tags TEXT[],

    -- GHL Sync
    ghl_tags TEXT[],
    ghl_last_sync TIMESTAMP WITH TIME ZONE,

    -- Metadata
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_enriched_at TIMESTAMP WITH TIME ZONE,
    enrichment_status VARCHAR(50) DEFAULT 'pending',  -- pending, partial, complete, failed

    -- Soft delete
    is_deleted BOOLEAN DEFAULT FALSE,
    deleted_at TIMESTAMP WITH TIME ZONE
);

-- Indexes for contacts
CREATE INDEX idx_contacts_company_name ON contacts USING gin(company_name gin_trgm_ops);
CREATE INDEX idx_contacts_email ON contacts(email);
CREATE INDEX idx_contacts_state ON contacts(state);
CREATE INDEX idx_contacts_industry ON contacts(industry);
CREATE INDEX idx_contacts_status ON contacts(status);
CREATE INDEX idx_contacts_ai_score ON contacts(ai_financing_readiness_score DESC);
CREATE INDEX idx_contacts_ghl_id ON contacts(ghl_contact_id);
CREATE INDEX idx_contacts_enrichment ON contacts(enrichment_status, last_enriched_at);


-- =============================================================================
-- ENRICHMENT DATA TABLES
-- =============================================================================

-- -----------------------------------------------------------------------------
-- FIRMOGRAPHICS: Company demographic data (ZoomInfo, Clearbit, etc.)
-- -----------------------------------------------------------------------------
CREATE TABLE firmographics (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,

    -- Data Source
    data_source VARCHAR(50) NOT NULL,  -- zoominfo, clearbit, apollo, etc.
    source_company_id VARCHAR(100),  -- ID from the source system

    -- Company Identifiers
    legal_name VARCHAR(255),
    dba_names TEXT[],
    ein VARCHAR(20),  -- Encrypted/hashed for security
    duns_number VARCHAR(20),

    -- Verified Location
    headquarters_address JSONB,  -- Full address object
    mailing_address JSONB,
    location_type VARCHAR(50),  -- headquarters, branch, subsidiary

    -- Size Metrics
    revenue_exact DECIMAL(15, 2),
    revenue_range VARCHAR(50),
    revenue_currency VARCHAR(10) DEFAULT 'USD',
    revenue_year INTEGER,
    employee_count INTEGER,
    employee_range VARCHAR(50),

    -- Company Details
    year_founded INTEGER,
    company_age_years INTEGER,
    ownership_type VARCHAR(50),  -- private, public, subsidiary, government
    stock_ticker VARCHAR(20),
    parent_company VARCHAR(255),

    -- Industry Classification
    primary_industry VARCHAR(100),
    secondary_industries TEXT[],
    naics_codes TEXT[],
    sic_codes TEXT[],
    industry_keywords TEXT[],

    -- Technology & Operations
    tech_stack TEXT[],  -- Software they use
    annual_it_spend DECIMAL(15, 2),
    website_technologies TEXT[],

    -- Social & Web Presence
    linkedin_url VARCHAR(255),
    twitter_handle VARCHAR(100),
    facebook_url VARCHAR(255),
    website_traffic_rank INTEGER,
    domain_authority INTEGER,

    -- Growth Indicators
    growth_score INTEGER,  -- 0-100
    hiring_velocity INTEGER,  -- Jobs posted in last 90 days
    funding_total DECIMAL(15, 2),
    last_funding_date DATE,
    last_funding_amount DECIMAL(15, 2),
    funding_stage VARCHAR(50),  -- seed, series_a, etc.
    investors TEXT[],

    -- Confidence & Quality
    match_confidence DECIMAL(5, 2),  -- How confident is the match
    data_quality_score INTEGER,  -- 0-100

    -- Timestamps
    data_retrieved_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    data_expires_at TIMESTAMP WITH TIME ZONE,  -- When to refresh
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_firmographics_contact ON firmographics(contact_id);
CREATE INDEX idx_firmographics_source ON firmographics(data_source);
CREATE INDEX idx_firmographics_revenue ON firmographics(revenue_exact);
CREATE INDEX idx_firmographics_employees ON firmographics(employee_count);


-- -----------------------------------------------------------------------------
-- UCC_FILINGS: Uniform Commercial Code filing data
-- -----------------------------------------------------------------------------
CREATE TABLE ucc_filings (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,

    -- Data Source
    data_source VARCHAR(50) NOT NULL,  -- dnb, lexisnexis, state_direct

    -- Filing Identification
    filing_number VARCHAR(100),
    jurisdiction VARCHAR(50),  -- State or jurisdiction
    filing_office VARCHAR(100),

    -- Filing Details
    filing_type VARCHAR(50),  -- original, amendment, continuation, termination
    filing_status VARCHAR(50),  -- active, terminated, expired
    filing_date DATE,
    expiration_date DATE,
    last_action_date DATE,

    -- Parties
    debtor_name VARCHAR(255),
    debtor_address JSONB,
    secured_party_name VARCHAR(255),
    secured_party_address JSONB,
    secured_party_type VARCHAR(50),  -- bank, equipment_lender, mca, factor

    -- Collateral
    collateral_description TEXT,
    collateral_type VARCHAR(100),  -- equipment, inventory, accounts_receivable, all_assets
    collateral_categories TEXT[],

    -- Financial Indicators
    estimated_amount DECIMAL(15, 2),  -- If available
    lender_category VARCHAR(50),  -- traditional_bank, alternative, equipment_finance

    -- Analysis Flags (AI-generated)
    is_equipment_financing BOOLEAN,
    is_working_capital BOOLEAN,
    is_mca_or_alternative BOOLEAN,
    financing_recency_days INTEGER,  -- Days since filing

    -- Raw Data
    raw_filing_data JSONB,

    -- Timestamps
    data_retrieved_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_ucc_contact ON ucc_filings(contact_id);
CREATE INDEX idx_ucc_filing_date ON ucc_filings(filing_date DESC);
CREATE INDEX idx_ucc_secured_party ON ucc_filings(secured_party_name);
CREATE INDEX idx_ucc_status ON ucc_filings(filing_status);
CREATE INDEX idx_ucc_collateral ON ucc_filings(collateral_type);


-- -----------------------------------------------------------------------------
-- UCC_SUMMARY: Aggregated UCC analysis per contact
-- -----------------------------------------------------------------------------
CREATE TABLE ucc_summary (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contact_id UUID UNIQUE NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,

    -- Filing Counts
    total_filings INTEGER DEFAULT 0,
    active_filings INTEGER DEFAULT 0,
    terminated_filings INTEGER DEFAULT 0,

    -- Timing Analysis
    first_filing_date DATE,
    most_recent_filing_date DATE,
    days_since_last_filing INTEGER,
    filing_frequency VARCHAR(50),  -- frequent, occasional, rare, none

    -- Lender Analysis
    unique_lenders INTEGER,
    lender_types TEXT[],  -- [bank, equipment_finance, mca]
    known_lenders TEXT[],  -- Specific lender names
    has_bank_relationship BOOLEAN,
    has_alternative_lending BOOLEAN,
    has_equipment_financing BOOLEAN,

    -- Collateral Analysis
    collateral_types TEXT[],
    has_all_assets_filing BOOLEAN,  -- Important: indicates heavy leverage

    -- Risk Indicators
    stacking_risk_score INTEGER,  -- 0-100, high = multiple recent filings
    lender_diversity_score INTEGER,

    -- AI Analysis
    ai_ucc_interpretation TEXT,  -- Claude's analysis
    ai_financing_behavior VARCHAR(50),  -- active_borrower, conservative, overleveraged
    ai_recommended_approach TEXT,

    -- Timestamps
    last_analyzed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_ucc_summary_contact ON ucc_summary(contact_id);
CREATE INDEX idx_ucc_summary_recent ON ucc_summary(most_recent_filing_date DESC);


-- -----------------------------------------------------------------------------
-- BUSINESS_CREDIT: Credit bureau data (D&B, Experian, Equifax)
-- -----------------------------------------------------------------------------
CREATE TABLE business_credit (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,

    -- Data Source
    data_source VARCHAR(50) NOT NULL,  -- dnb, experian, equifax, creditsafe
    report_date DATE,
    report_id VARCHAR(100),

    -- Credit Scores
    primary_score INTEGER,  -- Main score from this bureau
    primary_score_name VARCHAR(50),  -- PAYDEX, Intelliscore, etc.
    primary_score_range VARCHAR(50),  -- e.g., "0-100"

    secondary_score INTEGER,
    secondary_score_name VARCHAR(50),

    risk_class VARCHAR(50),  -- low, moderate, high
    delinquency_score INTEGER,
    failure_score INTEGER,

    -- Payment Behavior
    payment_index INTEGER,
    days_beyond_terms_avg INTEGER,
    payment_trend VARCHAR(50),  -- improving, stable, declining
    slow_payment_percentage DECIMAL(5, 2),

    -- Trade Lines
    trade_lines_count INTEGER,
    trade_lines_reported INTEGER,
    high_credit DECIMAL(15, 2),
    current_balance DECIMAL(15, 2),

    -- Public Records
    bankruptcies INTEGER DEFAULT 0,
    bankruptcy_date DATE,
    tax_liens INTEGER DEFAULT 0,
    tax_lien_amount DECIMAL(15, 2),
    judgments INTEGER DEFAULT 0,
    judgment_amount DECIMAL(15, 2),
    collections INTEGER DEFAULT 0,

    -- Credit Limits
    recommended_credit_limit DECIMAL(15, 2),

    -- D&B Specific
    dnb_rating VARCHAR(20),
    paydex_score INTEGER,
    financial_stress_score INTEGER,
    supplier_evaluation_risk VARCHAR(50),

    -- Experian Specific
    intelliscore INTEGER,
    fsr_score INTEGER,  -- Financial Stability Risk

    -- Raw Data
    raw_report_data JSONB,

    -- Timestamps
    data_retrieved_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    data_expires_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_credit_contact ON business_credit(contact_id);
CREATE INDEX idx_credit_source ON business_credit(data_source);
CREATE INDEX idx_credit_score ON business_credit(primary_score DESC);
CREATE INDEX idx_credit_date ON business_credit(report_date DESC);


-- -----------------------------------------------------------------------------
-- SOS_REGISTRATIONS: Secretary of State / Business Registration data
-- -----------------------------------------------------------------------------
CREATE TABLE sos_registrations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,

    -- Data Source
    data_source VARCHAR(50) NOT NULL,  -- cobalt, opencorporates, state_direct

    -- Registration Details
    state_of_formation VARCHAR(50),
    entity_number VARCHAR(100),
    entity_type VARCHAR(50),  -- LLC, Corporation, LP, etc.
    entity_status VARCHAR(50),  -- Active, Inactive, Dissolved, etc.

    -- Dates
    formation_date DATE,
    registration_date DATE,
    expiration_date DATE,
    last_annual_report_date DATE,
    next_annual_report_due DATE,
    dissolution_date DATE,

    -- Names
    legal_name VARCHAR(255),
    prior_names TEXT[],
    fictitious_names TEXT[],

    -- Registered Agent
    registered_agent_name VARCHAR(255),
    registered_agent_address JSONB,
    registered_agent_changed_date DATE,

    -- Officers & Directors
    officers JSONB,  -- Array of {name, title, address}
    directors JSONB,
    members JSONB,  -- For LLCs

    -- Address
    principal_address JSONB,
    mailing_address JSONB,

    -- Flags
    is_good_standing BOOLEAN,
    has_annual_report_delinquency BOOLEAN,
    has_tax_delinquency BOOLEAN,

    -- Calculated Fields
    years_in_business INTEGER,
    months_since_formation INTEGER,

    -- Foreign Registrations (if applicable)
    foreign_registrations JSONB,  -- States where registered as foreign entity

    -- Raw Data
    raw_sos_data JSONB,

    -- Timestamps
    data_retrieved_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_sos_contact ON sos_registrations(contact_id);
CREATE INDEX idx_sos_state ON sos_registrations(state_of_formation);
CREATE INDEX idx_sos_status ON sos_registrations(entity_status);
CREATE INDEX idx_sos_formation ON sos_registrations(formation_date);


-- -----------------------------------------------------------------------------
-- INTENT_SIGNALS: Buying intent and behavior data
-- -----------------------------------------------------------------------------
CREATE TABLE intent_signals (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,

    -- Data Source
    data_source VARCHAR(50) NOT NULL,  -- bombora, g2, zoominfo_intent

    -- Signal Details
    signal_type VARCHAR(50),  -- topic_surge, content_engagement, search_activity
    signal_date DATE,

    -- Topic/Intent Details
    topic_name VARCHAR(255),
    topic_category VARCHAR(100),
    topic_cluster VARCHAR(100),

    -- Scores
    surge_score INTEGER,  -- 0-100, how much above baseline
    composite_score INTEGER,
    intensity_level VARCHAR(50),  -- low, medium, high, very_high

    -- Specific Financing Intent
    is_financing_related BOOLEAN,
    financing_topics TEXT[],  -- equipment_financing, business_loans, etc.

    -- Engagement Details
    page_views INTEGER,
    content_downloads INTEGER,
    comparison_activity BOOLEAN,
    vendor_research_detected BOOLEAN,

    -- Timing
    signal_start_date DATE,
    signal_peak_date DATE,
    days_active INTEGER,
    trend VARCHAR(50),  -- rising, stable, declining

    -- Raw Data
    raw_signal_data JSONB,

    -- Timestamps
    data_retrieved_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_intent_contact ON intent_signals(contact_id);
CREATE INDEX idx_intent_source ON intent_signals(data_source);
CREATE INDEX idx_intent_date ON intent_signals(signal_date DESC);
CREATE INDEX idx_intent_score ON intent_signals(surge_score DESC);
CREATE INDEX idx_intent_financing ON intent_signals(is_financing_related) WHERE is_financing_related = TRUE;


-- -----------------------------------------------------------------------------
-- TRIGGER_EVENTS: Business events and news signals
-- -----------------------------------------------------------------------------
CREATE TABLE trigger_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,

    -- Data Source
    data_source VARCHAR(50) NOT NULL,  -- zoominfo, owler, crunchbase, news

    -- Event Details
    event_type VARCHAR(100),  -- funding, acquisition, expansion, leadership_change, etc.
    event_category VARCHAR(50),  -- growth, financial, operational, personnel
    event_date DATE,
    event_title VARCHAR(500),
    event_description TEXT,
    event_url VARCHAR(500),

    -- Specific Event Types

    -- Funding Events
    funding_amount DECIMAL(15, 2),
    funding_round VARCHAR(50),
    funding_investors TEXT[],

    -- Leadership Changes
    person_name VARCHAR(255),
    person_title VARCHAR(255),
    change_type VARCHAR(50),  -- hired, promoted, departed

    -- Expansion Events
    expansion_type VARCHAR(50),  -- new_location, new_market, new_product
    expansion_location VARCHAR(255),

    -- Job Posting Events
    job_title VARCHAR(255),
    job_department VARCHAR(100),
    jobs_posted_count INTEGER,

    -- Contract/Award Events
    contract_value DECIMAL(15, 2),
    contract_description TEXT,

    -- Financing Relevance
    financing_relevance_score INTEGER,  -- 0-100, AI-scored
    ai_financing_angle TEXT,  -- Why this event matters for financing

    -- Raw Data
    raw_event_data JSONB,

    -- Timestamps
    data_retrieved_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_trigger_contact ON trigger_events(contact_id);
CREATE INDEX idx_trigger_type ON trigger_events(event_type);
CREATE INDEX idx_trigger_date ON trigger_events(event_date DESC);
CREATE INDEX idx_trigger_relevance ON trigger_events(financing_relevance_score DESC);


-- -----------------------------------------------------------------------------
-- INDUSTRY_DATA: Industry-specific enrichment data
-- -----------------------------------------------------------------------------
CREATE TABLE industry_data (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,

    -- Data Source
    data_source VARCHAR(50) NOT NULL,
    industry_category VARCHAR(50),  -- construction, transportation, healthcare, etc.

    -- Universal Fields
    license_number VARCHAR(100),
    license_type VARCHAR(100),
    license_status VARCHAR(50),
    license_state VARCHAR(50),
    license_expiration DATE,

    -- Construction Specific
    contractor_class VARCHAR(50),
    bonding_capacity DECIMAL(15, 2),
    project_types TEXT[],
    recent_permits INTEGER,
    permit_value_total DECIMAL(15, 2),

    -- Transportation Specific
    dot_number VARCHAR(50),
    mc_number VARCHAR(50),
    carrier_status VARCHAR(50),
    safety_rating VARCHAR(50),
    fleet_size INTEGER,
    power_units INTEGER,
    drivers_count INTEGER,
    operating_authority TEXT[],
    insurance_on_file BOOLEAN,

    -- Healthcare Specific
    npi_number VARCHAR(50),
    taxonomy_codes TEXT[],
    medicare_enrolled BOOLEAN,
    medicaid_enrolled BOOLEAN,
    practice_size VARCHAR(50),

    -- Restaurant/Hospitality
    health_inspection_score INTEGER,
    last_inspection_date DATE,
    yelp_rating DECIMAL(3, 2),
    yelp_review_count INTEGER,
    google_rating DECIMAL(3, 2),

    -- Raw Data
    raw_industry_data JSONB,

    -- Timestamps
    data_retrieved_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_industry_contact ON industry_data(contact_id);
CREATE INDEX idx_industry_category ON industry_data(industry_category);
CREATE INDEX idx_industry_source ON industry_data(data_source);


-- =============================================================================
-- SEGMENTATION & CAMPAIGN TABLES
-- =============================================================================

-- -----------------------------------------------------------------------------
-- SEGMENTS: AI-created and manual segments
-- -----------------------------------------------------------------------------
CREATE TABLE segments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),

    -- Basic Info
    name VARCHAR(255) NOT NULL,
    description TEXT,
    segment_type VARCHAR(50) DEFAULT 'dynamic',  -- dynamic, static, smart

    -- Criteria (for dynamic segments)
    criteria_natural_language TEXT,  -- User's original request
    criteria_parsed JSONB,  -- Structured criteria from AI
    criteria_sql TEXT,  -- Generated SQL for filtering

    -- AI Analysis
    ai_analysis TEXT,
    ai_recommended_messaging TEXT,
    ai_estimated_response_rate DECIMAL(5, 2),
    ai_best_send_time VARCHAR(100),
    ai_messaging_tone VARCHAR(50),

    -- GHL Integration
    ghl_tag_name VARCHAR(255),
    ghl_tag_synced BOOLEAN DEFAULT FALSE,

    -- Stats
    contact_count INTEGER DEFAULT 0,
    last_count_update TIMESTAMP WITH TIME ZONE,

    -- Campaign Stats
    campaigns_sent INTEGER DEFAULT 0,
    total_emails_sent INTEGER DEFAULT 0,
    avg_open_rate DECIMAL(5, 2),
    avg_click_rate DECIMAL(5, 2),
    avg_response_rate DECIMAL(5, 2),

    -- Metadata
    created_by VARCHAR(100),
    is_active BOOLEAN DEFAULT TRUE,
    is_archived BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_segments_active ON segments(is_active) WHERE is_active = TRUE;
CREATE INDEX idx_segments_type ON segments(segment_type);


-- -----------------------------------------------------------------------------
-- SEGMENT_CONTACTS: Junction table for segment membership
-- -----------------------------------------------------------------------------
CREATE TABLE segment_contacts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    segment_id UUID NOT NULL REFERENCES segments(id) ON DELETE CASCADE,
    contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,

    -- Membership Details
    added_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    added_method VARCHAR(50),  -- ai_match, manual, import
    match_score DECIMAL(5, 2),  -- How well they match criteria (0-100)

    -- Tracking
    ghl_tag_applied BOOLEAN DEFAULT FALSE,
    ghl_tag_applied_at TIMESTAMP WITH TIME ZONE,

    UNIQUE(segment_id, contact_id)
);

CREATE INDEX idx_segment_contacts_segment ON segment_contacts(segment_id);
CREATE INDEX idx_segment_contacts_contact ON segment_contacts(contact_id);


-- -----------------------------------------------------------------------------
-- CAMPAIGNS: Email/SMS campaigns
-- -----------------------------------------------------------------------------
CREATE TABLE campaigns (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    segment_id UUID REFERENCES segments(id),

    -- Basic Info
    name VARCHAR(255) NOT NULL,
    description TEXT,
    campaign_type VARCHAR(50) DEFAULT 'email',  -- email, sms, multi_channel

    -- Content
    subject_line VARCHAR(500),
    preview_text VARCHAR(255),
    email_body TEXT,
    email_html TEXT,
    sms_content TEXT,

    -- AI Generation
    ai_prompt_used TEXT,
    ai_generation_timestamp TIMESTAMP WITH TIME ZONE,
    content_variants JSONB,  -- A/B test variants
    selected_variant INTEGER,

    -- GHL Integration
    ghl_campaign_id VARCHAR(100),
    ghl_workflow_id VARCHAR(100),

    -- Scheduling
    status VARCHAR(50) DEFAULT 'draft',  -- draft, scheduled, sending, sent, completed, paused
    scheduled_send_time TIMESTAMP WITH TIME ZONE,
    actual_send_time TIMESTAMP WITH TIME ZONE,
    completed_time TIMESTAMP WITH TIME ZONE,

    -- Recipients
    total_recipients INTEGER DEFAULT 0,

    -- Email Analytics
    emails_sent INTEGER DEFAULT 0,
    emails_delivered INTEGER DEFAULT 0,
    emails_bounced INTEGER DEFAULT 0,
    emails_opened INTEGER DEFAULT 0,
    unique_opens INTEGER DEFAULT 0,
    emails_clicked INTEGER DEFAULT 0,
    unique_clicks INTEGER DEFAULT 0,
    emails_unsubscribed INTEGER DEFAULT 0,
    emails_complained INTEGER DEFAULT 0,
    replies_received INTEGER DEFAULT 0,

    -- Calculated Rates
    delivery_rate DECIMAL(5, 2),
    open_rate DECIMAL(5, 2),
    click_rate DECIMAL(5, 2),
    click_to_open_rate DECIMAL(5, 2),
    unsubscribe_rate DECIMAL(5, 2),

    -- SMS Analytics (if applicable)
    sms_sent INTEGER DEFAULT 0,
    sms_delivered INTEGER DEFAULT 0,
    sms_failed INTEGER DEFAULT 0,

    -- Revenue Attribution
    opportunities_created INTEGER DEFAULT 0,
    pipeline_value DECIMAL(15, 2) DEFAULT 0,
    deals_closed INTEGER DEFAULT 0,
    revenue_attributed DECIMAL(15, 2) DEFAULT 0,

    -- Metadata
    created_by VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_campaigns_segment ON campaigns(segment_id);
CREATE INDEX idx_campaigns_status ON campaigns(status);
CREATE INDEX idx_campaigns_scheduled ON campaigns(scheduled_send_time);


-- -----------------------------------------------------------------------------
-- CAMPAIGN_RECIPIENTS: Individual recipient tracking
-- -----------------------------------------------------------------------------
CREATE TABLE campaign_recipients (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    campaign_id UUID NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,

    -- Personalization
    personalized_subject VARCHAR(500),
    personalized_body TEXT,
    merge_data JSONB,  -- Data used for personalization

    -- Status
    status VARCHAR(50) DEFAULT 'pending',  -- pending, sent, delivered, bounced, failed

    -- Delivery
    sent_at TIMESTAMP WITH TIME ZONE,
    delivered_at TIMESTAMP WITH TIME ZONE,
    bounce_type VARCHAR(50),  -- hard, soft
    bounce_reason TEXT,

    -- Engagement
    first_opened_at TIMESTAMP WITH TIME ZONE,
    last_opened_at TIMESTAMP WITH TIME ZONE,
    open_count INTEGER DEFAULT 0,

    first_clicked_at TIMESTAMP WITH TIME ZONE,
    last_clicked_at TIMESTAMP WITH TIME ZONE,
    click_count INTEGER DEFAULT 0,
    clicked_links JSONB,  -- Array of clicked URLs

    -- Actions
    replied_at TIMESTAMP WITH TIME ZONE,
    unsubscribed_at TIMESTAMP WITH TIME ZONE,
    complained_at TIMESTAMP WITH TIME ZONE,

    -- Device/Location
    open_device VARCHAR(50),
    open_client VARCHAR(100),
    open_location VARCHAR(100),

    -- GHL Tracking
    ghl_message_id VARCHAR(100),

    UNIQUE(campaign_id, contact_id)
);

CREATE INDEX idx_recipients_campaign ON campaign_recipients(campaign_id);
CREATE INDEX idx_recipients_contact ON campaign_recipients(contact_id);
CREATE INDEX idx_recipients_status ON campaign_recipients(status);
CREATE INDEX idx_recipients_opened ON campaign_recipients(first_opened_at) WHERE first_opened_at IS NOT NULL;


-- =============================================================================
-- ENRICHMENT MANAGEMENT TABLES
-- =============================================================================

-- -----------------------------------------------------------------------------
-- ENRICHMENT_JOBS: Track enrichment batch jobs
-- -----------------------------------------------------------------------------
CREATE TABLE enrichment_jobs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),

    -- Job Details
    job_type VARCHAR(50) NOT NULL,  -- full_enrichment, firmographics_only, ucc_only, etc.
    status VARCHAR(50) DEFAULT 'pending',  -- pending, running, completed, failed, cancelled

    -- Scope
    total_contacts INTEGER DEFAULT 0,
    contacts_processed INTEGER DEFAULT 0,
    contacts_enriched INTEGER DEFAULT 0,
    contacts_failed INTEGER DEFAULT 0,

    -- Data Sources Used
    data_sources TEXT[],

    -- Timing
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    estimated_completion TIMESTAMP WITH TIME ZONE,

    -- Cost Tracking
    api_calls_made INTEGER DEFAULT 0,
    estimated_cost DECIMAL(10, 2),
    actual_cost DECIMAL(10, 2),

    -- Error Tracking
    errors JSONB,  -- Array of error objects

    -- Metadata
    created_by VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_enrichment_jobs_status ON enrichment_jobs(status);
CREATE INDEX idx_enrichment_jobs_created ON enrichment_jobs(created_at DESC);


-- -----------------------------------------------------------------------------
-- ENRICHMENT_LOG: Detailed log of all enrichment activities
-- -----------------------------------------------------------------------------
CREATE TABLE enrichment_log (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contact_id UUID REFERENCES contacts(id) ON DELETE SET NULL,
    job_id UUID REFERENCES enrichment_jobs(id) ON DELETE SET NULL,

    -- Action Details
    data_source VARCHAR(50) NOT NULL,
    action_type VARCHAR(50),  -- lookup, refresh, validate

    -- Result
    status VARCHAR(50),  -- success, not_found, error, rate_limited
    records_found INTEGER DEFAULT 0,

    -- API Details
    api_endpoint VARCHAR(255),
    api_response_time_ms INTEGER,
    api_credits_used DECIMAL(10, 4),

    -- Error Details
    error_code VARCHAR(50),
    error_message TEXT,

    -- Data Changes
    fields_updated TEXT[],
    data_before JSONB,
    data_after JSONB,

    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_enrichment_log_contact ON enrichment_log(contact_id);
CREATE INDEX idx_enrichment_log_job ON enrichment_log(job_id);
CREATE INDEX idx_enrichment_log_source ON enrichment_log(data_source);
CREATE INDEX idx_enrichment_log_created ON enrichment_log(created_at DESC);


-- =============================================================================
-- ANALYTICS & REPORTING TABLES
-- =============================================================================

-- -----------------------------------------------------------------------------
-- CONTACT_SCORES_HISTORY: Track score changes over time
-- -----------------------------------------------------------------------------
CREATE TABLE contact_scores_history (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,

    -- Scores Snapshot
    financing_readiness_score DECIMAL(5, 2),
    intent_score DECIMAL(5, 2),
    credit_estimate_score DECIMAL(5, 2),
    priority_rank INTEGER,

    -- Score Components (for debugging/analysis)
    score_components JSONB,

    -- Context
    trigger_event VARCHAR(100),  -- What caused the score update

    -- Timestamps
    recorded_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_scores_history_contact ON contact_scores_history(contact_id);
CREATE INDEX idx_scores_history_date ON contact_scores_history(recorded_at DESC);


-- -----------------------------------------------------------------------------
-- AI_ANALYSIS_LOG: Track all AI/Claude API usage
-- -----------------------------------------------------------------------------
CREATE TABLE ai_analysis_log (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),

    -- Context
    analysis_type VARCHAR(50),  -- segmentation, content_generation, scoring, etc.
    related_entity_type VARCHAR(50),  -- contact, segment, campaign
    related_entity_id UUID,

    -- AI Interaction
    model_used VARCHAR(50),
    prompt_template VARCHAR(100),
    prompt_text TEXT,
    response_text TEXT,

    -- Usage
    input_tokens INTEGER,
    output_tokens INTEGER,
    total_tokens INTEGER,
    estimated_cost DECIMAL(10, 4),
    response_time_ms INTEGER,

    -- Quality
    was_successful BOOLEAN,
    error_message TEXT,
    user_feedback VARCHAR(50),  -- approved, edited, rejected

    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_ai_log_type ON ai_analysis_log(analysis_type);
CREATE INDEX idx_ai_log_entity ON ai_analysis_log(related_entity_type, related_entity_id);
CREATE INDEX idx_ai_log_created ON ai_analysis_log(created_at DESC);


-- =============================================================================
-- SYSTEM TABLES
-- =============================================================================

-- -----------------------------------------------------------------------------
-- USERS: Platform users
-- -----------------------------------------------------------------------------
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),

    -- Auth
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255),

    -- Profile
    first_name VARCHAR(100),
    last_name VARCHAR(100),
    role VARCHAR(50) DEFAULT 'user',  -- admin, user, viewer

    -- GHL Connection
    ghl_location_id VARCHAR(100),
    ghl_api_key_encrypted TEXT,
    ghl_connected_at TIMESTAMP WITH TIME ZONE,

    -- Settings
    preferences JSONB,

    -- Status
    is_active BOOLEAN DEFAULT TRUE,
    last_login_at TIMESTAMP WITH TIME ZONE,

    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_users_email ON users(email);


-- -----------------------------------------------------------------------------
-- API_CREDENTIALS: Store encrypted API keys for data sources
-- -----------------------------------------------------------------------------
CREATE TABLE api_credentials (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,

    -- Provider
    provider VARCHAR(50) NOT NULL,  -- ghl, clearbit, dnb, etc.

    -- Credentials (encrypted)
    api_key_encrypted TEXT,
    api_secret_encrypted TEXT,
    access_token_encrypted TEXT,
    refresh_token_encrypted TEXT,

    -- OAuth (if applicable)
    oauth_expires_at TIMESTAMP WITH TIME ZONE,

    -- Status
    is_active BOOLEAN DEFAULT TRUE,
    last_used_at TIMESTAMP WITH TIME ZONE,
    last_error TEXT,

    -- Usage Limits
    rate_limit_remaining INTEGER,
    rate_limit_reset_at TIMESTAMP WITH TIME ZONE,
    monthly_credits_used INTEGER,
    monthly_credits_limit INTEGER,

    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(user_id, provider)
);

CREATE INDEX idx_api_creds_user ON api_credentials(user_id);
CREATE INDEX idx_api_creds_provider ON api_credentials(provider);


-- -----------------------------------------------------------------------------
-- UPLOAD_BATCHES: Track CSV uploads
-- -----------------------------------------------------------------------------
CREATE TABLE upload_batches (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES users(id),

    -- File Info
    original_filename VARCHAR(255),
    file_size_bytes BIGINT,

    -- Processing
    status VARCHAR(50) DEFAULT 'pending',  -- pending, processing, completed, failed
    total_rows INTEGER,
    rows_processed INTEGER DEFAULT 0,
    rows_created INTEGER DEFAULT 0,
    rows_updated INTEGER DEFAULT 0,
    rows_failed INTEGER DEFAULT 0,

    -- Column Mapping
    column_mapping JSONB,  -- {file_column: db_field}

    -- Errors
    errors JSONB,

    -- Timestamps
    uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    processing_started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_uploads_user ON upload_batches(user_id);
CREATE INDEX idx_uploads_status ON upload_batches(status);


-- =============================================================================
-- VIEWS FOR COMMON QUERIES
-- =============================================================================

-- -----------------------------------------------------------------------------
-- View: Enriched contact summary
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_contact_enriched AS
SELECT
    c.id,
    c.company_name,
    c.email,
    c.phone,
    c.industry,
    c.state,
    c.status,
    c.ai_financing_readiness_score,
    c.ai_intent_score,
    c.ai_priority_rank,

    -- Firmographics
    f.revenue_exact AS enriched_revenue,
    f.employee_count AS enriched_employees,
    f.year_founded,
    f.growth_score,

    -- UCC Summary
    u.total_filings AS ucc_total_filings,
    u.active_filings AS ucc_active_filings,
    u.most_recent_filing_date AS ucc_last_filing,
    u.ai_financing_behavior,

    -- Credit
    bc.primary_score AS credit_score,
    bc.primary_score_name AS credit_score_type,
    bc.payment_trend AS credit_payment_trend,

    -- SOS
    s.entity_status AS sos_status,
    s.years_in_business,
    s.is_good_standing,

    -- Intent
    (SELECT MAX(surge_score) FROM intent_signals i WHERE i.contact_id = c.id AND i.is_financing_related = TRUE) AS max_financing_intent,

    -- Recent Events
    (SELECT COUNT(*) FROM trigger_events te WHERE te.contact_id = c.id AND te.event_date > CURRENT_DATE - INTERVAL '90 days') AS recent_events_count,

    -- Enrichment Status
    c.enrichment_status,
    c.last_enriched_at

FROM contacts c
LEFT JOIN firmographics f ON f.contact_id = c.id
    AND f.id = (SELECT id FROM firmographics WHERE contact_id = c.id ORDER BY data_retrieved_at DESC LIMIT 1)
LEFT JOIN ucc_summary u ON u.contact_id = c.id
LEFT JOIN business_credit bc ON bc.contact_id = c.id
    AND bc.id = (SELECT id FROM business_credit WHERE contact_id = c.id ORDER BY report_date DESC LIMIT 1)
LEFT JOIN sos_registrations s ON s.contact_id = c.id
    AND s.id = (SELECT id FROM sos_registrations WHERE contact_id = c.id ORDER BY data_retrieved_at DESC LIMIT 1)
WHERE c.is_deleted = FALSE;


-- -----------------------------------------------------------------------------
-- View: Campaign performance summary
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_campaign_performance AS
SELECT
    c.id,
    c.name,
    c.status,
    s.name AS segment_name,
    c.total_recipients,
    c.emails_sent,
    c.emails_delivered,
    c.emails_opened,
    c.emails_clicked,
    c.replies_received,
    c.open_rate,
    c.click_rate,
    c.opportunities_created,
    c.revenue_attributed,
    c.scheduled_send_time,
    c.actual_send_time,
    c.created_at
FROM campaigns c
LEFT JOIN segments s ON s.id = c.segment_id
ORDER BY c.created_at DESC;


-- =============================================================================
-- FUNCTIONS & TRIGGERS
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Function: Update updated_at timestamp
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Apply to all relevant tables
CREATE TRIGGER update_contacts_updated_at BEFORE UPDATE ON contacts
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_segments_updated_at BEFORE UPDATE ON segments
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_campaigns_updated_at BEFORE UPDATE ON campaigns
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();


-- -----------------------------------------------------------------------------
-- Function: Recalculate segment contact count
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION recalculate_segment_count()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' OR TG_OP = 'UPDATE' THEN
        UPDATE segments
        SET contact_count = (SELECT COUNT(*) FROM segment_contacts WHERE segment_id = NEW.segment_id),
            last_count_update = CURRENT_TIMESTAMP
        WHERE id = NEW.segment_id;
        RETURN NEW;
    ELSIF TG_OP = 'DELETE' THEN
        UPDATE segments
        SET contact_count = (SELECT COUNT(*) FROM segment_contacts WHERE segment_id = OLD.segment_id),
            last_count_update = CURRENT_TIMESTAMP
        WHERE id = OLD.segment_id;
        RETURN OLD;
    END IF;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_segment_count
    AFTER INSERT OR UPDATE OR DELETE ON segment_contacts
    FOR EACH ROW EXECUTE FUNCTION recalculate_segment_count();


-- -----------------------------------------------------------------------------
-- Function: Calculate campaign rates
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION calculate_campaign_rates()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.emails_delivered > 0 THEN
        NEW.delivery_rate = (NEW.emails_delivered::DECIMAL / NEW.emails_sent * 100);
        NEW.open_rate = (NEW.unique_opens::DECIMAL / NEW.emails_delivered * 100);
        NEW.click_rate = (NEW.unique_clicks::DECIMAL / NEW.emails_delivered * 100);
        NEW.unsubscribe_rate = (NEW.emails_unsubscribed::DECIMAL / NEW.emails_delivered * 100);
    END IF;

    IF NEW.unique_opens > 0 THEN
        NEW.click_to_open_rate = (NEW.unique_clicks::DECIMAL / NEW.unique_opens * 100);
    END IF;

    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER calculate_campaign_rates_trigger
    BEFORE UPDATE ON campaigns
    FOR EACH ROW EXECUTE FUNCTION calculate_campaign_rates();


-- =============================================================================
-- SAMPLE DATA QUERIES (for reference)
-- =============================================================================

-- Find high-intent contacts with recent UCC filings
-- SELECT * FROM v_contact_enriched
-- WHERE ai_financing_readiness_score > 75
--   AND ucc_last_filing > CURRENT_DATE - INTERVAL '6 months'
--   AND enriched_revenue > 500000
-- ORDER BY ai_financing_readiness_score DESC;

-- Find contacts by segment criteria
-- SELECT c.* FROM contacts c
-- JOIN segment_contacts sc ON sc.contact_id = c.id
-- JOIN segments s ON s.id = sc.segment_id
-- WHERE s.name = 'Construction CA Equipment'
-- AND c.ai_financing_readiness_score > 70;

-- Get enrichment coverage stats
-- SELECT
--     COUNT(*) as total_contacts,
--     COUNT(CASE WHEN enrichment_status = 'complete' THEN 1 END) as fully_enriched,
--     COUNT(CASE WHEN enrichment_status = 'partial' THEN 1 END) as partially_enriched,
--     COUNT(CASE WHEN enrichment_status = 'pending' THEN 1 END) as pending
-- FROM contacts WHERE is_deleted = FALSE;
