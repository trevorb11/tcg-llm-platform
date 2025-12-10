# =============================================================================
# AI-POWERED FINANCING CRM - SQLALCHEMY MODELS
# =============================================================================

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy import text
from datetime import datetime
import uuid

db = SQLAlchemy()


# =============================================================================
# CORE MODELS
# =============================================================================

class Contact(db.Model):
    """Master contact/company table"""
    __tablename__ = 'contacts'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ghl_contact_id = db.Column(db.String(100), unique=True)

    # Basic Contact Info
    first_name = db.Column(db.String(100))
    last_name = db.Column(db.String(100))
    email = db.Column(db.String(255))
    phone = db.Column(db.String(50))
    mobile = db.Column(db.String(50))

    # Company Info
    company_name = db.Column(db.String(255))
    dba_name = db.Column(db.String(255))
    website = db.Column(db.String(255))

    # Location
    address_line1 = db.Column(db.String(255))
    address_line2 = db.Column(db.String(255))
    city = db.Column(db.String(100))
    state = db.Column(db.String(50))
    zip_code = db.Column(db.String(20))
    country = db.Column(db.String(50), default='USA')

    # Business Classification
    industry = db.Column(db.String(100))
    naics_code = db.Column(db.String(10))
    sic_code = db.Column(db.String(10))
    business_type = db.Column(db.String(50))

    # Original Financial Data
    revenue_reported = db.Column(db.String(50))
    employees_reported = db.Column(db.String(50))
    years_in_business_reported = db.Column(db.Integer)
    funding_purpose = db.Column(db.String(100))
    funding_amount_needed = db.Column(db.Numeric(15, 2))

    # Source Tracking
    lead_source = db.Column(db.String(100))
    lead_source_detail = db.Column(db.String(255))
    upload_batch_id = db.Column(UUID(as_uuid=True))

    # Status & Workflow
    status = db.Column(db.String(50), default='new')
    assigned_to = db.Column(db.String(100))

    # AI-Generated Scores
    ai_financing_readiness_score = db.Column(db.Numeric(5, 2))
    ai_intent_score = db.Column(db.Numeric(5, 2))
    ai_credit_estimate_score = db.Column(db.Numeric(5, 2))
    ai_priority_rank = db.Column(db.Integer)
    ai_recommended_products = db.Column(JSONB)
    ai_segment_tags = db.Column(ARRAY(db.Text))

    # GHL Sync
    ghl_tags = db.Column(ARRAY(db.Text))
    ghl_last_sync = db.Column(db.DateTime(timezone=True))

    # Metadata
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)
    last_enriched_at = db.Column(db.DateTime(timezone=True))
    enrichment_status = db.Column(db.String(50), default='pending')

    # Soft delete
    is_deleted = db.Column(db.Boolean, default=False)
    deleted_at = db.Column(db.DateTime(timezone=True))

    # Relationships
    firmographics = db.relationship('Firmographic', backref='contact', lazy='dynamic', cascade='all, delete-orphan')
    ucc_filings = db.relationship('UCCFiling', backref='contact', lazy='dynamic', cascade='all, delete-orphan')
    ucc_summary = db.relationship('UCCSummary', backref='contact', uselist=False, cascade='all, delete-orphan')
    business_credits = db.relationship('BusinessCredit', backref='contact', lazy='dynamic', cascade='all, delete-orphan')
    sos_registrations = db.relationship('SOSRegistration', backref='contact', lazy='dynamic', cascade='all, delete-orphan')
    intent_signals = db.relationship('IntentSignal', backref='contact', lazy='dynamic', cascade='all, delete-orphan')
    trigger_events = db.relationship('TriggerEvent', backref='contact', lazy='dynamic', cascade='all, delete-orphan')
    industry_data = db.relationship('IndustryData', backref='contact', lazy='dynamic', cascade='all, delete-orphan')
    segment_memberships = db.relationship('SegmentContact', backref='contact', lazy='dynamic', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<Contact {self.company_name}>'

    def to_dict(self):
        """Convert to dictionary for API responses"""
        return {
            'id': str(self.id),
            'ghl_contact_id': self.ghl_contact_id,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'email': self.email,
            'phone': self.phone,
            'company_name': self.company_name,
            'industry': self.industry,
            'state': self.state,
            'city': self.city,
            'revenue_reported': self.revenue_reported,
            'employees_reported': self.employees_reported,
            'funding_purpose': self.funding_purpose,
            'funding_amount_needed': float(self.funding_amount_needed) if self.funding_amount_needed else None,
            'status': self.status,
            'ai_financing_readiness_score': float(self.ai_financing_readiness_score) if self.ai_financing_readiness_score else None,
            'ai_intent_score': float(self.ai_intent_score) if self.ai_intent_score else None,
            'ai_priority_rank': self.ai_priority_rank,
            'ai_recommended_products': self.ai_recommended_products,
            'enrichment_status': self.enrichment_status,
            'last_enriched_at': self.last_enriched_at.isoformat() if self.last_enriched_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

    def to_enriched_dict(self):
        """Convert to dictionary including enriched data"""
        base = self.to_dict()

        # Add latest firmographics
        latest_firmographic = self.firmographics.order_by(Firmographic.data_retrieved_at.desc()).first()
        if latest_firmographic:
            base['firmographics'] = latest_firmographic.to_dict()

        # Add UCC summary
        if self.ucc_summary:
            base['ucc_summary'] = self.ucc_summary.to_dict()

        # Add latest credit report
        latest_credit = self.business_credits.order_by(BusinessCredit.report_date.desc()).first()
        if latest_credit:
            base['business_credit'] = latest_credit.to_dict()

        # Add latest SOS registration
        latest_sos = self.sos_registrations.order_by(SOSRegistration.data_retrieved_at.desc()).first()
        if latest_sos:
            base['sos_registration'] = latest_sos.to_dict()

        # Add recent intent signals
        recent_intent = self.intent_signals.filter(
            IntentSignal.is_financing_related == True
        ).order_by(IntentSignal.surge_score.desc()).first()
        if recent_intent:
            base['top_intent_signal'] = recent_intent.to_dict()

        # Add recent trigger events
        recent_events = self.trigger_events.order_by(
            TriggerEvent.event_date.desc()
        ).limit(5).all()
        base['recent_events'] = [e.to_dict() for e in recent_events]

        return base


# =============================================================================
# ENRICHMENT DATA MODELS
# =============================================================================

class Firmographic(db.Model):
    """Company firmographic data from ZoomInfo, Clearbit, etc."""
    __tablename__ = 'firmographics'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contact_id = db.Column(UUID(as_uuid=True), db.ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False)

    # Data Source
    data_source = db.Column(db.String(50), nullable=False)
    source_company_id = db.Column(db.String(100))

    # Company Identifiers
    legal_name = db.Column(db.String(255))
    dba_names = db.Column(ARRAY(db.Text))
    ein = db.Column(db.String(20))
    duns_number = db.Column(db.String(20))

    # Location
    headquarters_address = db.Column(JSONB)
    mailing_address = db.Column(JSONB)
    location_type = db.Column(db.String(50))

    # Size Metrics
    revenue_exact = db.Column(db.Numeric(15, 2))
    revenue_range = db.Column(db.String(50))
    revenue_currency = db.Column(db.String(10), default='USD')
    revenue_year = db.Column(db.Integer)
    employee_count = db.Column(db.Integer)
    employee_range = db.Column(db.String(50))

    # Company Details
    year_founded = db.Column(db.Integer)
    company_age_years = db.Column(db.Integer)
    ownership_type = db.Column(db.String(50))
    stock_ticker = db.Column(db.String(20))
    parent_company = db.Column(db.String(255))

    # Industry Classification
    primary_industry = db.Column(db.String(100))
    secondary_industries = db.Column(ARRAY(db.Text))
    naics_codes = db.Column(ARRAY(db.Text))
    sic_codes = db.Column(ARRAY(db.Text))
    industry_keywords = db.Column(ARRAY(db.Text))

    # Technology & Operations
    tech_stack = db.Column(ARRAY(db.Text))
    annual_it_spend = db.Column(db.Numeric(15, 2))
    website_technologies = db.Column(ARRAY(db.Text))

    # Social & Web Presence
    linkedin_url = db.Column(db.String(255))
    twitter_handle = db.Column(db.String(100))
    facebook_url = db.Column(db.String(255))
    website_traffic_rank = db.Column(db.Integer)
    domain_authority = db.Column(db.Integer)

    # Growth Indicators
    growth_score = db.Column(db.Integer)
    hiring_velocity = db.Column(db.Integer)
    funding_total = db.Column(db.Numeric(15, 2))
    last_funding_date = db.Column(db.Date)
    last_funding_amount = db.Column(db.Numeric(15, 2))
    funding_stage = db.Column(db.String(50))
    investors = db.Column(ARRAY(db.Text))

    # Confidence & Quality
    match_confidence = db.Column(db.Numeric(5, 2))
    data_quality_score = db.Column(db.Integer)

    # Timestamps
    data_retrieved_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    data_expires_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'data_source': self.data_source,
            'legal_name': self.legal_name,
            'revenue_exact': float(self.revenue_exact) if self.revenue_exact else None,
            'revenue_range': self.revenue_range,
            'employee_count': self.employee_count,
            'year_founded': self.year_founded,
            'company_age_years': self.company_age_years,
            'primary_industry': self.primary_industry,
            'tech_stack': self.tech_stack,
            'growth_score': self.growth_score,
            'hiring_velocity': self.hiring_velocity,
            'funding_total': float(self.funding_total) if self.funding_total else None,
            'funding_stage': self.funding_stage,
            'match_confidence': float(self.match_confidence) if self.match_confidence else None,
            'data_retrieved_at': self.data_retrieved_at.isoformat() if self.data_retrieved_at else None
        }


class UCCFiling(db.Model):
    """UCC filing records"""
    __tablename__ = 'ucc_filings'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contact_id = db.Column(UUID(as_uuid=True), db.ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False)

    # Data Source
    data_source = db.Column(db.String(50), nullable=False)

    # Filing Identification
    filing_number = db.Column(db.String(100))
    jurisdiction = db.Column(db.String(50))
    filing_office = db.Column(db.String(100))

    # Filing Details
    filing_type = db.Column(db.String(50))
    filing_status = db.Column(db.String(50))
    filing_date = db.Column(db.Date)
    expiration_date = db.Column(db.Date)
    last_action_date = db.Column(db.Date)

    # Parties
    debtor_name = db.Column(db.String(255))
    debtor_address = db.Column(JSONB)
    secured_party_name = db.Column(db.String(255))
    secured_party_address = db.Column(JSONB)
    secured_party_type = db.Column(db.String(50))

    # Collateral
    collateral_description = db.Column(db.Text)
    collateral_type = db.Column(db.String(100))
    collateral_categories = db.Column(ARRAY(db.Text))

    # Financial Indicators
    estimated_amount = db.Column(db.Numeric(15, 2))
    lender_category = db.Column(db.String(50))

    # Analysis Flags
    is_equipment_financing = db.Column(db.Boolean)
    is_working_capital = db.Column(db.Boolean)
    is_mca_or_alternative = db.Column(db.Boolean)
    financing_recency_days = db.Column(db.Integer)

    # Raw Data
    raw_filing_data = db.Column(JSONB)

    # Timestamps
    data_retrieved_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)

    def to_dict(self):
        return {
            'filing_number': self.filing_number,
            'jurisdiction': self.jurisdiction,
            'filing_type': self.filing_type,
            'filing_status': self.filing_status,
            'filing_date': self.filing_date.isoformat() if self.filing_date else None,
            'expiration_date': self.expiration_date.isoformat() if self.expiration_date else None,
            'secured_party_name': self.secured_party_name,
            'secured_party_type': self.secured_party_type,
            'collateral_type': self.collateral_type,
            'collateral_description': self.collateral_description,
            'estimated_amount': float(self.estimated_amount) if self.estimated_amount else None,
            'is_equipment_financing': self.is_equipment_financing,
            'is_working_capital': self.is_working_capital,
            'is_mca_or_alternative': self.is_mca_or_alternative
        }


class UCCSummary(db.Model):
    """Aggregated UCC analysis per contact"""
    __tablename__ = 'ucc_summary'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contact_id = db.Column(UUID(as_uuid=True), db.ForeignKey('contacts.id', ondelete='CASCADE'), unique=True, nullable=False)

    # Filing Counts
    total_filings = db.Column(db.Integer, default=0)
    active_filings = db.Column(db.Integer, default=0)
    terminated_filings = db.Column(db.Integer, default=0)

    # Timing Analysis
    first_filing_date = db.Column(db.Date)
    most_recent_filing_date = db.Column(db.Date)
    days_since_last_filing = db.Column(db.Integer)
    filing_frequency = db.Column(db.String(50))

    # Lender Analysis
    unique_lenders = db.Column(db.Integer)
    lender_types = db.Column(ARRAY(db.Text))
    known_lenders = db.Column(ARRAY(db.Text))
    has_bank_relationship = db.Column(db.Boolean)
    has_alternative_lending = db.Column(db.Boolean)
    has_equipment_financing = db.Column(db.Boolean)

    # Collateral Analysis
    collateral_types = db.Column(ARRAY(db.Text))
    has_all_assets_filing = db.Column(db.Boolean)

    # Risk Indicators
    stacking_risk_score = db.Column(db.Integer)
    lender_diversity_score = db.Column(db.Integer)

    # AI Analysis
    ai_ucc_interpretation = db.Column(db.Text)
    ai_financing_behavior = db.Column(db.String(50))
    ai_recommended_approach = db.Column(db.Text)

    # Timestamps
    last_analyzed_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'total_filings': self.total_filings,
            'active_filings': self.active_filings,
            'first_filing_date': self.first_filing_date.isoformat() if self.first_filing_date else None,
            'most_recent_filing_date': self.most_recent_filing_date.isoformat() if self.most_recent_filing_date else None,
            'days_since_last_filing': self.days_since_last_filing,
            'filing_frequency': self.filing_frequency,
            'unique_lenders': self.unique_lenders,
            'lender_types': self.lender_types,
            'known_lenders': self.known_lenders,
            'has_bank_relationship': self.has_bank_relationship,
            'has_alternative_lending': self.has_alternative_lending,
            'has_equipment_financing': self.has_equipment_financing,
            'has_all_assets_filing': self.has_all_assets_filing,
            'stacking_risk_score': self.stacking_risk_score,
            'ai_financing_behavior': self.ai_financing_behavior,
            'ai_recommended_approach': self.ai_recommended_approach
        }


class BusinessCredit(db.Model):
    """Business credit bureau data"""
    __tablename__ = 'business_credit'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contact_id = db.Column(UUID(as_uuid=True), db.ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False)

    # Data Source
    data_source = db.Column(db.String(50), nullable=False)
    report_date = db.Column(db.Date)
    report_id = db.Column(db.String(100))

    # Credit Scores
    primary_score = db.Column(db.Integer)
    primary_score_name = db.Column(db.String(50))
    primary_score_range = db.Column(db.String(50))
    secondary_score = db.Column(db.Integer)
    secondary_score_name = db.Column(db.String(50))
    risk_class = db.Column(db.String(50))
    delinquency_score = db.Column(db.Integer)
    failure_score = db.Column(db.Integer)

    # Payment Behavior
    payment_index = db.Column(db.Integer)
    days_beyond_terms_avg = db.Column(db.Integer)
    payment_trend = db.Column(db.String(50))
    slow_payment_percentage = db.Column(db.Numeric(5, 2))

    # Trade Lines
    trade_lines_count = db.Column(db.Integer)
    trade_lines_reported = db.Column(db.Integer)
    high_credit = db.Column(db.Numeric(15, 2))
    current_balance = db.Column(db.Numeric(15, 2))

    # Public Records
    bankruptcies = db.Column(db.Integer, default=0)
    bankruptcy_date = db.Column(db.Date)
    tax_liens = db.Column(db.Integer, default=0)
    tax_lien_amount = db.Column(db.Numeric(15, 2))
    judgments = db.Column(db.Integer, default=0)
    judgment_amount = db.Column(db.Numeric(15, 2))
    collections = db.Column(db.Integer, default=0)

    # Credit Limits
    recommended_credit_limit = db.Column(db.Numeric(15, 2))

    # D&B Specific
    dnb_rating = db.Column(db.String(20))
    paydex_score = db.Column(db.Integer)
    financial_stress_score = db.Column(db.Integer)
    supplier_evaluation_risk = db.Column(db.String(50))

    # Experian Specific
    intelliscore = db.Column(db.Integer)
    fsr_score = db.Column(db.Integer)

    # Raw Data
    raw_report_data = db.Column(JSONB)

    # Timestamps
    data_retrieved_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    data_expires_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)

    def to_dict(self):
        return {
            'data_source': self.data_source,
            'report_date': self.report_date.isoformat() if self.report_date else None,
            'primary_score': self.primary_score,
            'primary_score_name': self.primary_score_name,
            'risk_class': self.risk_class,
            'payment_trend': self.payment_trend,
            'days_beyond_terms_avg': self.days_beyond_terms_avg,
            'trade_lines_count': self.trade_lines_count,
            'bankruptcies': self.bankruptcies,
            'tax_liens': self.tax_liens,
            'judgments': self.judgments,
            'recommended_credit_limit': float(self.recommended_credit_limit) if self.recommended_credit_limit else None,
            'paydex_score': self.paydex_score,
            'intelliscore': self.intelliscore
        }


class SOSRegistration(db.Model):
    """Secretary of State registration data"""
    __tablename__ = 'sos_registrations'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contact_id = db.Column(UUID(as_uuid=True), db.ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False)

    # Data Source
    data_source = db.Column(db.String(50), nullable=False)

    # Registration Details
    state_of_formation = db.Column(db.String(50))
    entity_number = db.Column(db.String(100))
    entity_type = db.Column(db.String(50))
    entity_status = db.Column(db.String(50))

    # Dates
    formation_date = db.Column(db.Date)
    registration_date = db.Column(db.Date)
    expiration_date = db.Column(db.Date)
    last_annual_report_date = db.Column(db.Date)
    next_annual_report_due = db.Column(db.Date)
    dissolution_date = db.Column(db.Date)

    # Names
    legal_name = db.Column(db.String(255))
    prior_names = db.Column(ARRAY(db.Text))
    fictitious_names = db.Column(ARRAY(db.Text))

    # Registered Agent
    registered_agent_name = db.Column(db.String(255))
    registered_agent_address = db.Column(JSONB)
    registered_agent_changed_date = db.Column(db.Date)

    # Officers & Directors
    officers = db.Column(JSONB)
    directors = db.Column(JSONB)
    members = db.Column(JSONB)

    # Address
    principal_address = db.Column(JSONB)
    mailing_address = db.Column(JSONB)

    # Flags
    is_good_standing = db.Column(db.Boolean)
    has_annual_report_delinquency = db.Column(db.Boolean)
    has_tax_delinquency = db.Column(db.Boolean)

    # Calculated Fields
    years_in_business = db.Column(db.Integer)
    months_since_formation = db.Column(db.Integer)

    # Foreign Registrations
    foreign_registrations = db.Column(JSONB)

    # Raw Data
    raw_sos_data = db.Column(JSONB)

    # Timestamps
    data_retrieved_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'state_of_formation': self.state_of_formation,
            'entity_number': self.entity_number,
            'entity_type': self.entity_type,
            'entity_status': self.entity_status,
            'formation_date': self.formation_date.isoformat() if self.formation_date else None,
            'years_in_business': self.years_in_business,
            'is_good_standing': self.is_good_standing,
            'has_annual_report_delinquency': self.has_annual_report_delinquency,
            'registered_agent_name': self.registered_agent_name,
            'officers': self.officers
        }


class IntentSignal(db.Model):
    """Buying intent data from Bombora, G2, etc."""
    __tablename__ = 'intent_signals'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contact_id = db.Column(UUID(as_uuid=True), db.ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False)

    # Data Source
    data_source = db.Column(db.String(50), nullable=False)

    # Signal Details
    signal_type = db.Column(db.String(50))
    signal_date = db.Column(db.Date)

    # Topic/Intent Details
    topic_name = db.Column(db.String(255))
    topic_category = db.Column(db.String(100))
    topic_cluster = db.Column(db.String(100))

    # Scores
    surge_score = db.Column(db.Integer)
    composite_score = db.Column(db.Integer)
    intensity_level = db.Column(db.String(50))

    # Specific Financing Intent
    is_financing_related = db.Column(db.Boolean)
    financing_topics = db.Column(ARRAY(db.Text))

    # Engagement Details
    page_views = db.Column(db.Integer)
    content_downloads = db.Column(db.Integer)
    comparison_activity = db.Column(db.Boolean)
    vendor_research_detected = db.Column(db.Boolean)

    # Timing
    signal_start_date = db.Column(db.Date)
    signal_peak_date = db.Column(db.Date)
    days_active = db.Column(db.Integer)
    trend = db.Column(db.String(50))

    # Raw Data
    raw_signal_data = db.Column(JSONB)

    # Timestamps
    data_retrieved_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)

    def to_dict(self):
        return {
            'data_source': self.data_source,
            'signal_type': self.signal_type,
            'signal_date': self.signal_date.isoformat() if self.signal_date else None,
            'topic_name': self.topic_name,
            'surge_score': self.surge_score,
            'intensity_level': self.intensity_level,
            'is_financing_related': self.is_financing_related,
            'financing_topics': self.financing_topics,
            'trend': self.trend
        }


class TriggerEvent(db.Model):
    """Business events and news signals"""
    __tablename__ = 'trigger_events'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contact_id = db.Column(UUID(as_uuid=True), db.ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False)

    # Data Source
    data_source = db.Column(db.String(50), nullable=False)

    # Event Details
    event_type = db.Column(db.String(100))
    event_category = db.Column(db.String(50))
    event_date = db.Column(db.Date)
    event_title = db.Column(db.String(500))
    event_description = db.Column(db.Text)
    event_url = db.Column(db.String(500))

    # Funding Events
    funding_amount = db.Column(db.Numeric(15, 2))
    funding_round = db.Column(db.String(50))
    funding_investors = db.Column(ARRAY(db.Text))

    # Leadership Changes
    person_name = db.Column(db.String(255))
    person_title = db.Column(db.String(255))
    change_type = db.Column(db.String(50))

    # Expansion Events
    expansion_type = db.Column(db.String(50))
    expansion_location = db.Column(db.String(255))

    # Job Posting Events
    job_title = db.Column(db.String(255))
    job_department = db.Column(db.String(100))
    jobs_posted_count = db.Column(db.Integer)

    # Contract/Award Events
    contract_value = db.Column(db.Numeric(15, 2))
    contract_description = db.Column(db.Text)

    # Financing Relevance
    financing_relevance_score = db.Column(db.Integer)
    ai_financing_angle = db.Column(db.Text)

    # Raw Data
    raw_event_data = db.Column(JSONB)

    # Timestamps
    data_retrieved_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)

    def to_dict(self):
        return {
            'event_type': self.event_type,
            'event_category': self.event_category,
            'event_date': self.event_date.isoformat() if self.event_date else None,
            'event_title': self.event_title,
            'event_description': self.event_description,
            'financing_relevance_score': self.financing_relevance_score,
            'ai_financing_angle': self.ai_financing_angle
        }


class IndustryData(db.Model):
    """Industry-specific enrichment data"""
    __tablename__ = 'industry_data'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contact_id = db.Column(UUID(as_uuid=True), db.ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False)

    # Data Source
    data_source = db.Column(db.String(50), nullable=False)
    industry_category = db.Column(db.String(50))

    # Universal Fields
    license_number = db.Column(db.String(100))
    license_type = db.Column(db.String(100))
    license_status = db.Column(db.String(50))
    license_state = db.Column(db.String(50))
    license_expiration = db.Column(db.Date)

    # Construction Specific
    contractor_class = db.Column(db.String(50))
    bonding_capacity = db.Column(db.Numeric(15, 2))
    project_types = db.Column(ARRAY(db.Text))
    recent_permits = db.Column(db.Integer)
    permit_value_total = db.Column(db.Numeric(15, 2))

    # Transportation Specific
    dot_number = db.Column(db.String(50))
    mc_number = db.Column(db.String(50))
    carrier_status = db.Column(db.String(50))
    safety_rating = db.Column(db.String(50))
    fleet_size = db.Column(db.Integer)
    power_units = db.Column(db.Integer)
    drivers_count = db.Column(db.Integer)
    operating_authority = db.Column(ARRAY(db.Text))
    insurance_on_file = db.Column(db.Boolean)

    # Healthcare Specific
    npi_number = db.Column(db.String(50))
    taxonomy_codes = db.Column(ARRAY(db.Text))
    medicare_enrolled = db.Column(db.Boolean)
    medicaid_enrolled = db.Column(db.Boolean)
    practice_size = db.Column(db.String(50))

    # Restaurant/Hospitality
    health_inspection_score = db.Column(db.Integer)
    last_inspection_date = db.Column(db.Date)
    yelp_rating = db.Column(db.Numeric(3, 2))
    yelp_review_count = db.Column(db.Integer)
    google_rating = db.Column(db.Numeric(3, 2))
    google_review_count = db.Column(db.Integer)

    # BBB Data
    bbb_rating = db.Column(db.String(10))  # A+, A, A-, B+, etc.
    bbb_accredited = db.Column(db.Boolean)
    bbb_complaint_count = db.Column(db.Integer)

    # Raw Data
    raw_industry_data = db.Column(JSONB)

    # Timestamps
    data_retrieved_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)

    def to_dict(self):
        return {
            'data_source': self.data_source,
            'industry_category': self.industry_category,
            'license_number': self.license_number,
            'license_status': self.license_status,
            'dot_number': self.dot_number,
            'mc_number': self.mc_number,
            'fleet_size': self.fleet_size,
            'safety_rating': self.safety_rating,
            'contractor_class': self.contractor_class,
            'bonding_capacity': float(self.bonding_capacity) if self.bonding_capacity else None,
            'google_rating': float(self.google_rating) if self.google_rating else None,
            'google_review_count': self.google_review_count,
            'yelp_rating': float(self.yelp_rating) if self.yelp_rating else None,
            'yelp_review_count': self.yelp_review_count,
            'bbb_rating': self.bbb_rating,
            'bbb_accredited': self.bbb_accredited,
            'bbb_complaint_count': self.bbb_complaint_count,
            'data_retrieved_at': self.data_retrieved_at.isoformat() if self.data_retrieved_at else None
        }


# =============================================================================
# SEGMENTATION & CAMPAIGN MODELS
# =============================================================================

class Segment(db.Model):
    """AI-created and manual segments"""
    __tablename__ = 'segments'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Basic Info
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    segment_type = db.Column(db.String(50), default='dynamic')

    # Criteria
    criteria_natural_language = db.Column(db.Text)
    criteria_parsed = db.Column(JSONB)
    criteria_sql = db.Column(db.Text)

    # AI Analysis
    ai_analysis = db.Column(db.Text)
    ai_recommended_messaging = db.Column(db.Text)
    ai_estimated_response_rate = db.Column(db.Numeric(5, 2))
    ai_best_send_time = db.Column(db.String(100))
    ai_messaging_tone = db.Column(db.String(50))

    # GHL Integration
    ghl_tag_name = db.Column(db.String(255))
    ghl_tag_synced = db.Column(db.Boolean, default=False)

    # Stats
    contact_count = db.Column(db.Integer, default=0)
    last_count_update = db.Column(db.DateTime(timezone=True))

    # Campaign Stats
    campaigns_sent = db.Column(db.Integer, default=0)
    total_emails_sent = db.Column(db.Integer, default=0)
    avg_open_rate = db.Column(db.Numeric(5, 2))
    avg_click_rate = db.Column(db.Numeric(5, 2))
    avg_response_rate = db.Column(db.Numeric(5, 2))

    # Metadata
    created_by = db.Column(db.String(100))
    is_active = db.Column(db.Boolean, default=True)
    is_archived = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    contacts = db.relationship('SegmentContact', backref='segment', lazy='dynamic', cascade='all, delete-orphan')
    campaigns = db.relationship('Campaign', backref='segment', lazy='dynamic')

    def to_dict(self):
        return {
            'id': str(self.id),
            'name': self.name,
            'description': self.description,
            'segment_type': self.segment_type,
            'criteria_natural_language': self.criteria_natural_language,
            'contact_count': self.contact_count,
            'ai_analysis': self.ai_analysis,
            'ai_recommended_messaging': self.ai_recommended_messaging,
            'ai_estimated_response_rate': float(self.ai_estimated_response_rate) if self.ai_estimated_response_rate else None,
            'ghl_tag_name': self.ghl_tag_name,
            'campaigns_sent': self.campaigns_sent,
            'avg_open_rate': float(self.avg_open_rate) if self.avg_open_rate else None,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class SegmentContact(db.Model):
    """Junction table for segment membership"""
    __tablename__ = 'segment_contacts'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    segment_id = db.Column(UUID(as_uuid=True), db.ForeignKey('segments.id', ondelete='CASCADE'), nullable=False)
    contact_id = db.Column(UUID(as_uuid=True), db.ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False)

    # Membership Details
    added_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    added_method = db.Column(db.String(50))
    match_score = db.Column(db.Numeric(5, 2))

    # Tracking
    ghl_tag_applied = db.Column(db.Boolean, default=False)
    ghl_tag_applied_at = db.Column(db.DateTime(timezone=True))

    __table_args__ = (
        db.UniqueConstraint('segment_id', 'contact_id', name='uq_segment_contact'),
    )

    def to_dict(self):
        return {
            'id': str(self.id),
            'segment_id': str(self.segment_id),
            'contact_id': str(self.contact_id),
            'added_at': self.added_at.isoformat() if self.added_at else None,
            'added_method': self.added_method,
            'match_score': float(self.match_score) if self.match_score else None,
            'ghl_tag_applied': self.ghl_tag_applied,
            'ghl_tag_applied_at': self.ghl_tag_applied_at.isoformat() if self.ghl_tag_applied_at else None
        }


class Campaign(db.Model):
    """Email/SMS campaigns"""
    __tablename__ = 'campaigns'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    segment_id = db.Column(UUID(as_uuid=True), db.ForeignKey('segments.id'))

    # Basic Info
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    campaign_type = db.Column(db.String(50), default='email')

    # Content
    subject_line = db.Column(db.String(500))
    preview_text = db.Column(db.String(255))
    email_body = db.Column(db.Text)
    email_html = db.Column(db.Text)
    sms_content = db.Column(db.Text)

    # AI Generation
    ai_prompt_used = db.Column(db.Text)
    ai_generation_timestamp = db.Column(db.DateTime(timezone=True))
    content_variants = db.Column(JSONB)
    selected_variant = db.Column(db.Integer)

    # GHL Integration
    ghl_campaign_id = db.Column(db.String(100))
    ghl_workflow_id = db.Column(db.String(100))

    # Scheduling
    status = db.Column(db.String(50), default='draft')
    scheduled_send_time = db.Column(db.DateTime(timezone=True))
    actual_send_time = db.Column(db.DateTime(timezone=True))
    completed_time = db.Column(db.DateTime(timezone=True))

    # Recipients
    total_recipients = db.Column(db.Integer, default=0)

    # Email Analytics
    emails_sent = db.Column(db.Integer, default=0)
    emails_delivered = db.Column(db.Integer, default=0)
    emails_bounced = db.Column(db.Integer, default=0)
    emails_opened = db.Column(db.Integer, default=0)
    unique_opens = db.Column(db.Integer, default=0)
    emails_clicked = db.Column(db.Integer, default=0)
    unique_clicks = db.Column(db.Integer, default=0)
    emails_unsubscribed = db.Column(db.Integer, default=0)
    emails_complained = db.Column(db.Integer, default=0)
    replies_received = db.Column(db.Integer, default=0)

    # Calculated Rates
    delivery_rate = db.Column(db.Numeric(5, 2))
    open_rate = db.Column(db.Numeric(5, 2))
    click_rate = db.Column(db.Numeric(5, 2))
    click_to_open_rate = db.Column(db.Numeric(5, 2))
    unsubscribe_rate = db.Column(db.Numeric(5, 2))

    # SMS Analytics
    sms_sent = db.Column(db.Integer, default=0)
    sms_delivered = db.Column(db.Integer, default=0)
    sms_failed = db.Column(db.Integer, default=0)

    # Revenue Attribution
    opportunities_created = db.Column(db.Integer, default=0)
    pipeline_value = db.Column(db.Numeric(15, 2), default=0)
    deals_closed = db.Column(db.Integer, default=0)
    revenue_attributed = db.Column(db.Numeric(15, 2), default=0)

    # Metadata
    created_by = db.Column(db.String(100))
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    recipients = db.relationship('CampaignRecipient', backref='campaign', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': str(self.id),
            'name': self.name,
            'segment_id': str(self.segment_id) if self.segment_id else None,
            'segment_name': self.segment.name if self.segment else None,
            'campaign_type': self.campaign_type,
            'subject_line': self.subject_line,
            'status': self.status,
            'scheduled_send_time': self.scheduled_send_time.isoformat() if self.scheduled_send_time else None,
            'total_recipients': self.total_recipients,
            'emails_sent': self.emails_sent,
            'emails_opened': self.emails_opened,
            'emails_clicked': self.emails_clicked,
            'open_rate': float(self.open_rate) if self.open_rate else None,
            'click_rate': float(self.click_rate) if self.click_rate else None,
            'replies_received': self.replies_received,
            'revenue_attributed': float(self.revenue_attributed) if self.revenue_attributed else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class CampaignRecipient(db.Model):
    """Individual recipient tracking"""
    __tablename__ = 'campaign_recipients'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    campaign_id = db.Column(UUID(as_uuid=True), db.ForeignKey('campaigns.id', ondelete='CASCADE'), nullable=False)
    contact_id = db.Column(UUID(as_uuid=True), db.ForeignKey('contacts.id', ondelete='CASCADE'), nullable=False)

    # Personalization
    personalized_subject = db.Column(db.String(500))
    personalized_body = db.Column(db.Text)
    merge_data = db.Column(JSONB)

    # Status
    status = db.Column(db.String(50), default='pending')

    # Delivery
    sent_at = db.Column(db.DateTime(timezone=True))
    delivered_at = db.Column(db.DateTime(timezone=True))
    bounce_type = db.Column(db.String(50))
    bounce_reason = db.Column(db.Text)

    # Engagement
    first_opened_at = db.Column(db.DateTime(timezone=True))
    last_opened_at = db.Column(db.DateTime(timezone=True))
    open_count = db.Column(db.Integer, default=0)
    first_clicked_at = db.Column(db.DateTime(timezone=True))
    last_clicked_at = db.Column(db.DateTime(timezone=True))
    click_count = db.Column(db.Integer, default=0)
    clicked_links = db.Column(JSONB)

    # Actions
    replied_at = db.Column(db.DateTime(timezone=True))
    unsubscribed_at = db.Column(db.DateTime(timezone=True))
    complained_at = db.Column(db.DateTime(timezone=True))

    # Device/Location
    open_device = db.Column(db.String(50))
    open_client = db.Column(db.String(100))
    open_location = db.Column(db.String(100))

    # GHL Tracking
    ghl_message_id = db.Column(db.String(100))

    __table_args__ = (
        db.UniqueConstraint('campaign_id', 'contact_id', name='uq_campaign_recipient'),
    )

    def to_dict(self):
        return {
            'id': str(self.id),
            'campaign_id': str(self.campaign_id),
            'contact_id': str(self.contact_id),
            'status': self.status,
            'sent_at': self.sent_at.isoformat() if self.sent_at else None,
            'delivered_at': self.delivered_at.isoformat() if self.delivered_at else None,
            'bounce_type': self.bounce_type,
            'bounce_reason': self.bounce_reason,
            'first_opened_at': self.first_opened_at.isoformat() if self.first_opened_at else None,
            'open_count': self.open_count,
            'first_clicked_at': self.first_clicked_at.isoformat() if self.first_clicked_at else None,
            'click_count': self.click_count,
            'clicked_links': self.clicked_links,
            'replied_at': self.replied_at.isoformat() if self.replied_at else None,
            'unsubscribed_at': self.unsubscribed_at.isoformat() if self.unsubscribed_at else None
        }


# =============================================================================
# SYSTEM MODELS
# =============================================================================

class User(db.Model):
    """Platform users"""
    __tablename__ = 'users'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Auth
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255))

    # Profile
    first_name = db.Column(db.String(100))
    last_name = db.Column(db.String(100))
    role = db.Column(db.String(50), default='user')

    # GHL Connection
    ghl_location_id = db.Column(db.String(100))
    ghl_api_key_encrypted = db.Column(db.Text)
    ghl_connected_at = db.Column(db.DateTime(timezone=True))

    # Settings
    preferences = db.Column(JSONB)

    # Status
    is_active = db.Column(db.Boolean, default=True)
    last_login_at = db.Column(db.DateTime(timezone=True))

    # Timestamps
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': str(self.id),
            'email': self.email,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'role': self.role,
            'is_active': self.is_active
        }


class EnrichmentJob(db.Model):
    """Track enrichment batch jobs"""
    __tablename__ = 'enrichment_jobs'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Job Details
    job_type = db.Column(db.String(50), nullable=False)
    status = db.Column(db.String(50), default='pending')

    # Scope
    total_contacts = db.Column(db.Integer, default=0)
    contacts_processed = db.Column(db.Integer, default=0)
    contacts_enriched = db.Column(db.Integer, default=0)
    contacts_failed = db.Column(db.Integer, default=0)

    # Data Sources Used
    data_sources = db.Column(ARRAY(db.Text))

    # Timing
    started_at = db.Column(db.DateTime(timezone=True))
    completed_at = db.Column(db.DateTime(timezone=True))
    estimated_completion = db.Column(db.DateTime(timezone=True))

    # Cost Tracking
    api_calls_made = db.Column(db.Integer, default=0)
    estimated_cost = db.Column(db.Numeric(10, 2))
    actual_cost = db.Column(db.Numeric(10, 2))

    # Error Tracking
    errors = db.Column(JSONB)

    # Metadata
    created_by = db.Column(db.String(100))
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': str(self.id),
            'job_type': self.job_type,
            'status': self.status,
            'total_contacts': self.total_contacts,
            'contacts_processed': self.contacts_processed,
            'contacts_enriched': self.contacts_enriched,
            'contacts_failed': self.contacts_failed,
            'progress_pct': round(self.contacts_processed / self.total_contacts * 100, 1) if self.total_contacts > 0 else 0,
            'estimated_cost': float(self.estimated_cost) if self.estimated_cost else None,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None
        }


class AIAnalysisLog(db.Model):
    """Track all AI/Claude API usage"""
    __tablename__ = 'ai_analysis_log'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Context
    analysis_type = db.Column(db.String(50))
    related_entity_type = db.Column(db.String(50))
    related_entity_id = db.Column(UUID(as_uuid=True))

    # AI Interaction
    model_used = db.Column(db.String(50))
    prompt_template = db.Column(db.String(100))
    prompt_text = db.Column(db.Text)
    response_text = db.Column(db.Text)

    # Usage
    input_tokens = db.Column(db.Integer)
    output_tokens = db.Column(db.Integer)
    total_tokens = db.Column(db.Integer)
    estimated_cost = db.Column(db.Numeric(10, 4))
    response_time_ms = db.Column(db.Integer)

    # Quality
    was_successful = db.Column(db.Boolean)
    error_message = db.Column(db.Text)
    user_feedback = db.Column(db.String(50))

    # Timestamps
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.utcnow)
