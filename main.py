import os
import sys
import threading
import time
from functools import wraps
from flask import Flask, jsonify, render_template_string, request
from app.models import db, Contact, Segment, Campaign, User, Firmographic


def validate_config():
    """Validate required environment variables and print configuration status"""
    print("\n" + "=" * 60)
    print("AI-Powered Financing CRM - Configuration Check")
    print("=" * 60)

    # Required variables
    required = {
        'DATABASE_URL': os.environ.get('DATABASE_URL')
    }

    # Optional enrichment APIs
    optional_apis = {
        'PERPLEXITY_API_KEY': os.environ.get('PERPLEXITY_API_KEY'),
        'GOOGLE_PLACES_API_KEY': os.environ.get('GOOGLE_PLACES_API_KEY'),
        'NEWS_API_KEY': os.environ.get('NEWS_API_KEY')
    }

    # Check required
    missing_required = [k for k, v in required.items() if not v]
    if missing_required:
        print("\n[ERROR] Missing required environment variables:")
        for var in missing_required:
            print(f"  - {var}")
        print("\nCopy .env.example to .env and configure required variables.")
        sys.exit(1)

    print("\n[OK] Required configuration:")
    print(f"  - DATABASE_URL: configured")
    print(f"  - SECRET_KEY: {'configured' if os.environ.get('SECRET_KEY') else 'using default (dev only)'}")

    # Check optional APIs
    print("\n[INFO] Enrichment API status:")
    configured_count = 0
    for name, value in optional_apis.items():
        status = "configured" if value else "not configured"
        symbol = "[+]" if value else "[-]"
        print(f"  {symbol} {name}: {status}")
        if value:
            configured_count += 1

    # Free APIs that don't need keys
    print("\n[INFO] Free data sources (no API key required):")
    print("  [+] USASpending.gov: available")
    print("  [+] BBB (via web scraping): available")

    print(f"\n[SUMMARY] {configured_count}/3 optional enrichment APIs configured")
    if configured_count == 0:
        print("  Note: Configure at least PERPLEXITY_API_KEY for full functionality")

    print("=" * 60 + "\n")


# Run configuration validation
validate_config()

enrichment_status = {
    'running': False,
    'total_processed': 0,
    'total_successful': 0,
    'total_failed': 0,
    'batches_completed': 0,
    'stop_requested': False
}

app = Flask(__name__)

app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key')

db.init_app(app)


# =============================================================================
# API KEY AUTHENTICATION
# =============================================================================

def get_valid_api_keys():
    """Get list of valid API keys from environment"""
    keys_str = os.environ.get('API_KEYS', '')
    if not keys_str:
        return []
    return [k.strip() for k in keys_str.split(',') if k.strip()]


def require_api_key(f):
    """
    Decorator to require API key authentication for an endpoint.

    API key can be provided via:
    - Header: X-API-Key
    - Header: Authorization: Bearer <key>
    - Query parameter: api_key

    If API_KEYS env var is not set, authentication is disabled (dev mode).
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        valid_keys = get_valid_api_keys()

        # If no API keys configured, allow all requests (dev mode)
        if not valid_keys:
            return f(*args, **kwargs)

        # Check for API key in various locations
        api_key = None

        # Check X-API-Key header
        api_key = request.headers.get('X-API-Key')

        # Check Authorization Bearer header
        if not api_key:
            auth_header = request.headers.get('Authorization', '')
            if auth_header.startswith('Bearer '):
                api_key = auth_header[7:]

        # Check query parameter
        if not api_key:
            api_key = request.args.get('api_key')

        # Validate
        if not api_key or api_key not in valid_keys:
            return jsonify({
                'success': False,
                'error': 'Invalid or missing API key',
                'message': 'Provide API key via X-API-Key header, Authorization: Bearer header, or api_key query parameter'
            }), 401

        return f(*args, **kwargs)
    return decorated_function


def optional_api_key(f):
    """
    Decorator that checks API key if API_KEYS is configured, but allows
    unauthenticated access if not configured. Adds 'authenticated' flag to request.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        valid_keys = get_valid_api_keys()

        # Check for API key
        api_key = request.headers.get('X-API-Key')
        if not api_key:
            auth_header = request.headers.get('Authorization', '')
            if auth_header.startswith('Bearer '):
                api_key = auth_header[7:]
        if not api_key:
            api_key = request.args.get('api_key')

        # Set authenticated flag
        request.authenticated = bool(api_key and api_key in valid_keys)

        return f(*args, **kwargs)
    return decorated_function


@app.route('/')
def index():
    html = '''
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>AI-Powered Financing CRM</title>
        <style>
            * { margin: 0; padding: 0; box-sizing: border-box; }
            body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
                min-height: 100vh;
                color: #fff;
            }
            .container {
                max-width: 1200px;
                margin: 0 auto;
                padding: 40px 20px;
            }
            header {
                text-align: center;
                margin-bottom: 60px;
            }
            h1 {
                font-size: 3rem;
                margin-bottom: 10px;
                background: linear-gradient(135deg, #00d9ff, #a855f7);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
                background-clip: text;
            }
            .subtitle {
                font-size: 1.2rem;
                color: #8892b0;
            }
            .stats-grid {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
                gap: 24px;
                margin-bottom: 40px;
            }
            .stat-card {
                background: rgba(255, 255, 255, 0.05);
                border: 1px solid rgba(255, 255, 255, 0.1);
                border-radius: 16px;
                padding: 24px;
                backdrop-filter: blur(10px);
                transition: transform 0.3s, box-shadow 0.3s;
            }
            .stat-card:hover {
                transform: translateY(-5px);
                box-shadow: 0 20px 40px rgba(0, 0, 0, 0.3);
            }
            .stat-label {
                font-size: 0.9rem;
                color: #8892b0;
                text-transform: uppercase;
                letter-spacing: 1px;
                margin-bottom: 8px;
            }
            .stat-value {
                font-size: 2.5rem;
                font-weight: 700;
                color: #00d9ff;
            }
            .features {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
                gap: 24px;
            }
            .feature-card {
                background: rgba(255, 255, 255, 0.03);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 16px;
                padding: 32px;
            }
            .feature-card h3 {
                font-size: 1.3rem;
                margin-bottom: 12px;
                color: #a855f7;
            }
            .feature-card p {
                color: #8892b0;
                line-height: 1.6;
            }
            .api-section {
                margin-top: 60px;
                text-align: center;
            }
            .api-section h2 {
                font-size: 2rem;
                margin-bottom: 24px;
            }
            .api-endpoints {
                display: flex;
                flex-wrap: wrap;
                justify-content: center;
                gap: 12px;
            }
            .endpoint {
                background: rgba(168, 85, 247, 0.2);
                border: 1px solid rgba(168, 85, 247, 0.3);
                border-radius: 8px;
                padding: 12px 20px;
                font-family: monospace;
                font-size: 0.9rem;
            }
            .status-badge {
                display: inline-block;
                background: #10b981;
                color: #fff;
                padding: 4px 12px;
                border-radius: 20px;
                font-size: 0.8rem;
                margin-left: 8px;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <header>
                <h1>AI-Powered Financing CRM</h1>
                <p class="subtitle">Enriched lead data with intelligent scoring and segmentation</p>
                <span class="status-badge">System Online</span>
            </header>
            
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="stat-label">Total Contacts</div>
                    <div class="stat-value" id="contacts-count">{{ contacts_count }}</div>
                </div>
                <div class="stat-card">
                    <div class="stat-label">Active Segments</div>
                    <div class="stat-value" id="segments-count">{{ segments_count }}</div>
                </div>
                <div class="stat-card">
                    <div class="stat-label">Campaigns</div>
                    <div class="stat-value" id="campaigns-count">{{ campaigns_count }}</div>
                </div>
                <div class="stat-card">
                    <div class="stat-label">Platform Users</div>
                    <div class="stat-value" id="users-count">{{ users_count }}</div>
                </div>
            </div>
            
            <div class="features">
                <div class="feature-card">
                    <h3>Lead Enrichment</h3>
                    <p>Automatically enrich contacts with firmographics, UCC filings, business credit, and intent signals from multiple data sources.</p>
                </div>
                <div class="feature-card">
                    <h3>AI Scoring</h3>
                    <p>Intelligent financing readiness scores, credit estimates, and priority rankings powered by advanced AI analysis.</p>
                </div>
                <div class="feature-card">
                    <h3>Smart Segmentation</h3>
                    <p>Create dynamic segments based on enriched data, AI scores, and behavioral triggers for targeted campaigns.</p>
                </div>
                <div class="feature-card">
                    <h3>GHL Integration</h3>
                    <p>Seamless sync with GoHighLevel for automated workflows, tag management, and campaign execution.</p>
                </div>
            </div>
            
            <div class="api-section">
                <h2>API Endpoints</h2>
                <div class="api-endpoints">
                    <div class="endpoint">GET /api/health</div>
                    <div class="endpoint">GET /api/contacts</div>
                    <div class="endpoint">GET /api/segments</div>
                    <div class="endpoint">GET /api/campaigns</div>
                    <div class="endpoint">GET /api/enrichment/sources</div>
                </div>
                <h3 style="margin-top: 24px; color: #a855f7;">Enrichment Sources</h3>
                <div class="api-endpoints">
                    <div class="endpoint">POST /api/enrichment/google-places/enrich</div>
                    <div class="endpoint">POST /api/enrichment/news/enrich</div>
                    <div class="endpoint">POST /api/enrichment/government-contracts/enrich</div>
                    <div class="endpoint">POST /api/enrichment/bbb/enrich</div>
                </div>
            </div>
        </div>
    </body>
    </html>
    '''
    try:
        contacts_count = Contact.query.count()
        segments_count = Segment.query.count()
        campaigns_count = Campaign.query.count()
        users_count = User.query.count()
    except Exception:
        contacts_count = 0
        segments_count = 0
        campaigns_count = 0
        users_count = 0
    
    return render_template_string(html, 
        contacts_count=contacts_count,
        segments_count=segments_count,
        campaigns_count=campaigns_count,
        users_count=users_count
    )

@app.route('/api/health')
def health():
    try:
        db.session.execute(db.text('SELECT 1'))
        db_status = 'connected'
    except Exception as e:
        db_status = f'error: {str(e)}'

    return jsonify({
        'status': 'healthy',
        'database': db_status,
        'version': '1.0.0'
    })


@app.route('/api/auth/status')
@optional_api_key
def auth_status():
    """Check API authentication status and configuration"""
    valid_keys = get_valid_api_keys()
    auth_enabled = len(valid_keys) > 0

    return jsonify({
        'auth_enabled': auth_enabled,
        'authenticated': getattr(request, 'authenticated', False),
        'message': 'API key authentication is enabled' if auth_enabled else 'API key authentication is disabled (dev mode)'
    })


# =============================================================================
# PROSPECT DASHBOARD - CONTACTS API WITH FILTERING & PAGINATION
# =============================================================================

@app.route('/api/contacts')
def get_contacts():
    """
    Get contacts with filtering, sorting, and pagination.

    Query Parameters:
    - page (int): Page number (default: 1)
    - per_page (int): Results per page (default: 20, max: 100)
    - sort_by (str): Field to sort by (default: ai_financing_readiness_score)
    - sort_order (str): asc or desc (default: desc)
    - min_score (float): Minimum financing readiness score
    - max_score (float): Maximum financing readiness score
    - industry (str): Filter by industry
    - state (str): Filter by state
    - status (str): Filter by status (new, contacted, qualified, etc.)
    - enrichment_status (str): Filter by enrichment status
    - search (str): Search company name, email, or contact name
    - health_grade (str): Filter by health grade (A, B, C, D, F)
    """
    try:
        # Pagination
        page = request.args.get('page', 1, type=int)
        per_page = min(request.args.get('per_page', 20, type=int), 100)

        # Sorting
        sort_by = request.args.get('sort_by', 'ai_financing_readiness_score')
        sort_order = request.args.get('sort_order', 'desc')

        # Build base query
        query = Contact.query.filter_by(is_deleted=False)

        # Apply filters
        min_score = request.args.get('min_score', type=float)
        max_score = request.args.get('max_score', type=float)
        industry = request.args.get('industry')
        state = request.args.get('state')
        status = request.args.get('status')
        enrichment_status = request.args.get('enrichment_status')
        search = request.args.get('search')
        health_grade = request.args.get('health_grade')
        portfolio_status = request.args.get('portfolio_status')

        if min_score is not None:
            query = query.filter(Contact.ai_financing_readiness_score >= min_score)
        if max_score is not None:
            query = query.filter(Contact.ai_financing_readiness_score <= max_score)
        if industry:
            query = query.filter(Contact.industry.ilike(f'%{industry}%'))
        if state:
            query = query.filter(Contact.state == state.upper())
        if status:
            query = query.filter(Contact.status == status)
        if enrichment_status:
            query = query.filter(Contact.enrichment_status == enrichment_status)
        if portfolio_status:
            query = query.filter(Contact.status == portfolio_status)
        if search:
            search_term = f'%{search}%'
            query = query.filter(
                db.or_(
                    Contact.company_name.ilike(search_term),
                    Contact.email.ilike(search_term),
                    Contact.first_name.ilike(search_term),
                    Contact.last_name.ilike(search_term)
                )
            )

        # Health grade filter (convert letter grade to score range)
        if health_grade:
            grade_ranges = {
                'A': (80, 100),
                'B': (60, 79.99),
                'C': (40, 59.99),
                'D': (20, 39.99),
                'F': (0, 19.99)
            }
            if health_grade.upper() in grade_ranges:
                min_g, max_g = grade_ranges[health_grade.upper()]
                query = query.filter(
                    Contact.ai_financing_readiness_score >= min_g,
                    Contact.ai_financing_readiness_score <= max_g
                )

        # Apply sorting
        sort_column = getattr(Contact, sort_by, Contact.ai_financing_readiness_score)
        if sort_order == 'desc':
            query = query.order_by(sort_column.desc().nullslast())
        else:
            query = query.order_by(sort_column.asc().nullsfirst())

        # Get total before pagination
        total = query.count()

        # Apply pagination
        contacts = query.offset((page - 1) * per_page).limit(per_page).all()

        # Convert to dict with health grade
        contact_list = []
        for c in contacts:
            contact_dict = c.to_dict()
            # Add health grade based on score
            score = float(contact_dict.get('ai_financing_readiness_score') or 0)
            if score >= 80:
                contact_dict['health_grade'] = 'A'
            elif score >= 60:
                contact_dict['health_grade'] = 'B'
            elif score >= 40:
                contact_dict['health_grade'] = 'C'
            elif score >= 20:
                contact_dict['health_grade'] = 'D'
            else:
                contact_dict['health_grade'] = 'F'
            contact_list.append(contact_dict)

        return jsonify({
            'contacts': contact_list,
            'total': total,
            'page': page,
            'per_page': per_page,
            'total_pages': (total + per_page - 1) // per_page,
            'has_next': page * per_page < total,
            'has_prev': page > 1
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/contacts/<contact_id>')
def get_contact_detail(contact_id):
    """Get detailed information for a single contact including all enrichment data"""
    try:
        contact = Contact.query.get(contact_id)
        if not contact:
            return jsonify({'error': 'Contact not found'}), 404

        result = contact.to_enriched_dict()

        # Add health grade
        score = float(result.get('ai_financing_readiness_score') or 0)
        if score >= 80:
            result['health_grade'] = 'A'
        elif score >= 60:
            result['health_grade'] = 'B'
        elif score >= 40:
            result['health_grade'] = 'C'
        elif score >= 20:
            result['health_grade'] = 'D'
        else:
            result['health_grade'] = 'F'

        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/contacts/<contact_id>', methods=['PUT', 'PATCH'])
def update_contact(contact_id):
    """Update contact fields (status, assignment, notes, etc.)"""
    try:
        contact = Contact.query.get(contact_id)
        if not contact:
            return jsonify({'error': 'Contact not found'}), 404

        data = request.get_json() or {}

        # Allowed fields for update
        allowed_fields = [
            'status', 'assigned_to', 'industry', 'funding_purpose',
            'funding_amount_needed', 'lead_source', 'lead_source_detail'
        ]

        for field in allowed_fields:
            if field in data:
                setattr(contact, field, data[field])

        db.session.commit()

        return jsonify({
            'success': True,
            'contact': contact.to_dict()
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@app.route('/api/contacts/bulk-update', methods=['POST'])
def bulk_update_contacts():
    """Bulk update multiple contacts (status, assignment)"""
    try:
        data = request.get_json() or {}
        contact_ids = data.get('contact_ids', [])
        updates = data.get('updates', {})

        if not contact_ids:
            return jsonify({'error': 'No contact IDs provided'}), 400

        allowed_fields = ['status', 'assigned_to']

        updated_count = 0
        for contact_id in contact_ids:
            contact = Contact.query.get(contact_id)
            if contact:
                for field in allowed_fields:
                    if field in updates:
                        setattr(contact, field, updates[field])
                updated_count += 1

        db.session.commit()

        return jsonify({
            'success': True,
            'updated_count': updated_count
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@app.route('/api/contacts/stats')
def get_contacts_stats():
    """Get dashboard statistics for contacts"""
    try:
        total = Contact.query.filter_by(is_deleted=False).count()

        # Score distribution
        grade_a = Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_financing_readiness_score >= 80
        ).count()
        grade_b = Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_financing_readiness_score >= 60,
            Contact.ai_financing_readiness_score < 80
        ).count()
        grade_c = Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_financing_readiness_score >= 40,
            Contact.ai_financing_readiness_score < 60
        ).count()
        grade_d = Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_financing_readiness_score >= 20,
            Contact.ai_financing_readiness_score < 40
        ).count()
        grade_f = Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_financing_readiness_score < 20
        ).count()

        # Status distribution
        status_query = db.session.query(
            Contact.status, db.func.count(Contact.id)
        ).filter(Contact.is_deleted == False).group_by(Contact.status).all()
        status_distribution = {s[0] or 'new': s[1] for s in status_query}

        # Enrichment status
        enriched = Contact.query.filter_by(is_deleted=False, enrichment_status='complete').count()
        pending = Contact.query.filter_by(is_deleted=False, enrichment_status='pending').count()

        # Top industries
        industry_query = db.session.query(
            Contact.industry, db.func.count(Contact.id)
        ).filter(
            Contact.is_deleted == False,
            Contact.industry.isnot(None)
        ).group_by(Contact.industry).order_by(db.func.count(Contact.id).desc()).limit(10).all()
        top_industries = [{'industry': i[0], 'count': i[1]} for i in industry_query]

        # Top states
        state_query = db.session.query(
            Contact.state, db.func.count(Contact.id)
        ).filter(
            Contact.is_deleted == False,
            Contact.state.isnot(None)
        ).group_by(Contact.state).order_by(db.func.count(Contact.id).desc()).limit(10).all()
        top_states = [{'state': s[0], 'count': s[1]} for s in state_query]

        return jsonify({
            'total_contacts': total,
            'health_grade_distribution': {
                'A': grade_a,
                'B': grade_b,
                'C': grade_c,
                'D': grade_d,
                'F': grade_f
            },
            'status_distribution': status_distribution,
            'enrichment': {
                'complete': enriched,
                'pending': pending,
                'rate': round(enriched / total * 100, 2) if total > 0 else 0
            },
            'top_industries': top_industries,
            'top_states': top_states
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# =============================================================================
# CSV EXPORT TOOLS
# =============================================================================

@app.route('/api/contacts/export')
def export_contacts():
    """
    Export contacts to CSV with optional filtering.

    Query Parameters: Same as /api/contacts plus:
    - format (str): Export format (csv, json). Default: csv
    - fields (str): Comma-separated list of fields to include
    """
    import csv
    import io
    from flask import Response

    try:
        # Build query with same filters as get_contacts
        query = Contact.query.filter_by(is_deleted=False)

        # Apply filters
        min_score = request.args.get('min_score', type=float)
        max_score = request.args.get('max_score', type=float)
        industry = request.args.get('industry')
        state = request.args.get('state')
        status = request.args.get('status')
        enrichment_status = request.args.get('enrichment_status')
        search = request.args.get('search')
        health_grade = request.args.get('health_grade')
        limit = request.args.get('limit', 10000, type=int)

        if min_score is not None:
            query = query.filter(Contact.ai_financing_readiness_score >= min_score)
        if max_score is not None:
            query = query.filter(Contact.ai_financing_readiness_score <= max_score)
        if industry:
            query = query.filter(Contact.industry.ilike(f'%{industry}%'))
        if state:
            query = query.filter(Contact.state == state.upper())
        if status:
            query = query.filter(Contact.status == status)
        if enrichment_status:
            query = query.filter(Contact.enrichment_status == enrichment_status)
        if search:
            search_term = f'%{search}%'
            query = query.filter(
                db.or_(
                    Contact.company_name.ilike(search_term),
                    Contact.email.ilike(search_term),
                    Contact.first_name.ilike(search_term),
                    Contact.last_name.ilike(search_term)
                )
            )

        if health_grade:
            grade_ranges = {
                'A': (80, 100), 'B': (60, 79.99), 'C': (40, 59.99),
                'D': (20, 39.99), 'F': (0, 19.99)
            }
            if health_grade.upper() in grade_ranges:
                min_g, max_g = grade_ranges[health_grade.upper()]
                query = query.filter(
                    Contact.ai_financing_readiness_score >= min_g,
                    Contact.ai_financing_readiness_score <= max_g
                )

        # Order by score and limit
        query = query.order_by(Contact.ai_financing_readiness_score.desc().nullslast())
        contacts = query.limit(min(limit, 50000)).all()

        export_format = request.args.get('format', 'csv')

        if export_format == 'json':
            contact_list = []
            for c in contacts:
                contact_dict = c.to_dict()
                score = float(contact_dict.get('ai_financing_readiness_score') or 0)
                if score >= 80:
                    contact_dict['health_grade'] = 'A'
                elif score >= 60:
                    contact_dict['health_grade'] = 'B'
                elif score >= 40:
                    contact_dict['health_grade'] = 'C'
                elif score >= 20:
                    contact_dict['health_grade'] = 'D'
                else:
                    contact_dict['health_grade'] = 'F'
                contact_list.append(contact_dict)
            return jsonify({'contacts': contact_list, 'total': len(contact_list)})

        # CSV Export
        output = io.StringIO()
        writer = csv.writer(output)

        # Define CSV headers
        headers = [
            'ID', 'Company Name', 'First Name', 'Last Name', 'Email', 'Phone',
            'Industry', 'City', 'State', 'Zip', 'Status', 'Health Grade',
            'Financing Readiness Score', 'Intent Score', 'Credit Estimate Score',
            'Revenue Reported', 'Employees Reported', 'Funding Purpose',
            'Funding Amount Needed', 'Enrichment Status', 'Last Enriched At', 'Created At'
        ]
        writer.writerow(headers)

        # Write data rows
        for c in contacts:
            score = float(c.ai_financing_readiness_score or 0)
            if score >= 80:
                grade = 'A'
            elif score >= 60:
                grade = 'B'
            elif score >= 40:
                grade = 'C'
            elif score >= 20:
                grade = 'D'
            else:
                grade = 'F'

            writer.writerow([
                str(c.id), c.company_name, c.first_name, c.last_name, c.email, c.phone,
                c.industry, c.city, c.state, c.zip_code, c.status, grade,
                float(c.ai_financing_readiness_score) if c.ai_financing_readiness_score else '',
                float(c.ai_intent_score) if c.ai_intent_score else '',
                float(c.ai_credit_estimate_score) if c.ai_credit_estimate_score else '',
                c.revenue_reported, c.employees_reported, c.funding_purpose,
                float(c.funding_amount_needed) if c.funding_amount_needed else '',
                c.enrichment_status,
                c.last_enriched_at.isoformat() if c.last_enriched_at else '',
                c.created_at.isoformat() if c.created_at else ''
            ])

        output.seek(0)
        from datetime import datetime
        filename = f"contacts_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        return Response(
            output.getvalue(),
            mimetype='text/csv',
            headers={'Content-Disposition': f'attachment; filename={filename}'}
        )

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# =============================================================================
# BATCH IMPORT API
# =============================================================================

@app.route('/api/contacts/import', methods=['POST'])
def import_contacts():
    """
    Import contacts from CSV or Excel file upload.

    Expects multipart/form-data with:
    - file: The CSV or Excel file
    - skip_duplicates (optional): Skip contacts with existing ghl_contact_id
    """
    import csv
    import io
    from werkzeug.utils import secure_filename
    import uuid as uuid_module

    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        filename = secure_filename(file.filename)
        skip_duplicates = request.form.get('skip_duplicates', 'true').lower() == 'true'

        # Determine file type
        if filename.endswith('.csv'):
            # Parse CSV
            content = file.read().decode('utf-8')
            reader = csv.DictReader(io.StringIO(content))
            rows = list(reader)
        elif filename.endswith(('.xlsx', '.xls')):
            # Parse Excel
            try:
                import openpyxl
                workbook = openpyxl.load_workbook(file, read_only=True)
                sheet = workbook.active
                rows = []
                headers = None
                for row in sheet.iter_rows(values_only=True):
                    if headers is None:
                        headers = [str(h).strip() if h else f'col_{i}' for i, h in enumerate(row)]
                    else:
                        rows.append(dict(zip(headers, row)))
            except Exception as e:
                return jsonify({'error': f'Error reading Excel file: {str(e)}'}), 400
        else:
            return jsonify({'error': 'Unsupported file format. Use CSV or Excel (.xlsx)'}), 400

        # Column mapping (flexible to handle different headers)
        column_map = {
            'company_name': ['Company Name', 'company_name', 'Company', 'Business Name', 'company'],
            'first_name': ['First Name', 'first_name', 'FirstName', 'first'],
            'last_name': ['Last Name', 'last_name', 'LastName', 'last'],
            'email': ['Email', 'email', 'Email Address', 'email_address'],
            'phone': ['Phone', 'phone', 'Phone Number', 'phone_number'],
            'industry': ['Industry', 'industry', 'Business Type'],
            'city': ['City', 'city'],
            'state': ['State', 'state', 'State/Province'],
            'zip_code': ['Zip', 'zip_code', 'Zip Code', 'Postal Code', 'zip'],
            'revenue_reported': ['Revenue', 'revenue_reported', 'Annual Revenue', 'annual_revenue'],
            'employees_reported': ['Employees', 'employees_reported', 'Employee Count'],
            'funding_purpose': ['Funding Purpose', 'funding_purpose'],
            'funding_amount_needed': ['Funding Amount', 'funding_amount_needed', 'Amount Needed'],
            'ghl_contact_id': ['GHL Contact ID', 'ghl_contact_id', 'Contact ID', 'contact_id'],
            'ai_financing_readiness_score': ['Priority Score', 'ai_financing_readiness_score', 'Score', 'Health Score'],
            'ai_intent_score': ['Intent Score', 'ai_intent_score', 'Funding Intent Score'],
            'status': ['Status', 'status'],
            'lead_source': ['Lead Source', 'lead_source', 'Source']
        }

        def get_value(row, field_names):
            for name in field_names:
                if name in row and row[name]:
                    return str(row[name]).strip() if row[name] else None
            return None

        def parse_decimal(value):
            if value is None:
                return None
            try:
                cleaned = str(value).replace('$', '').replace(',', '').strip()
                return float(cleaned) if cleaned else None
            except:
                return None

        # Process rows
        imported = 0
        skipped = 0
        errors = []
        batch_id = uuid_module.uuid4()

        for i, row in enumerate(rows):
            try:
                ghl_id = get_value(row, column_map['ghl_contact_id'])

                # Check for duplicates
                if skip_duplicates and ghl_id:
                    existing = Contact.query.filter_by(ghl_contact_id=ghl_id).first()
                    if existing:
                        skipped += 1
                        continue

                contact = Contact(
                    ghl_contact_id=ghl_id,
                    company_name=get_value(row, column_map['company_name']),
                    first_name=get_value(row, column_map['first_name']),
                    last_name=get_value(row, column_map['last_name']),
                    email=get_value(row, column_map['email']),
                    phone=get_value(row, column_map['phone']),
                    industry=get_value(row, column_map['industry']),
                    city=get_value(row, column_map['city']),
                    state=get_value(row, column_map['state']),
                    zip_code=get_value(row, column_map['zip_code']),
                    revenue_reported=get_value(row, column_map['revenue_reported']),
                    employees_reported=get_value(row, column_map['employees_reported']),
                    funding_purpose=get_value(row, column_map['funding_purpose']),
                    funding_amount_needed=parse_decimal(get_value(row, column_map['funding_amount_needed'])),
                    ai_financing_readiness_score=parse_decimal(get_value(row, column_map['ai_financing_readiness_score'])),
                    ai_intent_score=parse_decimal(get_value(row, column_map['ai_intent_score'])),
                    status=get_value(row, column_map['status']) or 'new',
                    lead_source=get_value(row, column_map['lead_source']),
                    upload_batch_id=batch_id,
                    enrichment_status='pending'
                )

                db.session.add(contact)
                imported += 1

                # Commit in batches
                if imported % 500 == 0:
                    db.session.commit()

            except Exception as e:
                errors.append({'row': i + 2, 'error': str(e)})

        # Final commit
        db.session.commit()

        return jsonify({
            'success': True,
            'imported': imported,
            'skipped': skipped,
            'errors': errors[:100],  # Return first 100 errors
            'total_errors': len(errors),
            'batch_id': str(batch_id)
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


# =============================================================================
# HEALTH SCORING SERVICE
# =============================================================================

@app.route('/api/scoring/calculate/<contact_id>', methods=['POST'])
def calculate_contact_score(contact_id):
    """Calculate or recalculate health score for a single contact"""
    from app.services.scoring import calculate_health_score

    try:
        contact = Contact.query.get(contact_id)
        if not contact:
            return jsonify({'error': 'Contact not found'}), 404

        result = calculate_health_score(contact, db)
        return jsonify(result)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/scoring/batch', methods=['POST'])
def batch_calculate_scores():
    """Batch calculate health scores for multiple contacts"""
    from app.services.scoring import calculate_health_score

    try:
        data = request.get_json() or {}
        limit = min(data.get('limit', 100), 500)

        # Get contacts that need scoring (no score or outdated)
        contacts = Contact.query.filter(
            Contact.is_deleted == False,
            Contact.company_name.isnot(None)
        ).filter(
            db.or_(
                Contact.ai_financing_readiness_score.is_(None),
                Contact.ai_financing_readiness_score == 0
            )
        ).limit(limit).all()

        if not contacts:
            return jsonify({'message': 'No contacts need scoring', 'processed': 0})

        results = []
        successful = 0
        failed = 0

        for contact in contacts:
            try:
                result = calculate_health_score(contact, db)
                results.append(result)
                if result.get('success'):
                    successful += 1
                else:
                    failed += 1
            except Exception as e:
                failed += 1
                results.append({'contact_id': str(contact.id), 'error': str(e)})

        return jsonify({
            'total_processed': len(contacts),
            'successful': successful,
            'failed': failed,
            'results': results[:20]  # Return first 20 for brevity
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/scoring/formula')
def get_scoring_formula():
    """Get the current scoring formula breakdown"""
    return jsonify({
        'formula': {
            'base_score': 50,
            'components': {
                'firmographics': {
                    'weight': 25,
                    'factors': ['revenue', 'employee_count', 'years_in_business', 'growth_indicators']
                },
                'ucc_analysis': {
                    'weight': 20,
                    'factors': ['filing_history', 'lender_diversity', 'recent_activity']
                },
                'credit_signals': {
                    'weight': 15,
                    'factors': ['payment_history', 'public_records', 'trade_lines']
                },
                'intent_signals': {
                    'weight': 15,
                    'factors': ['financing_research', 'engagement_level', 'timing']
                },
                'trigger_events': {
                    'weight': 10,
                    'factors': ['news_events', 'contracts', 'expansion_signals']
                },
                'ratings': {
                    'weight': 5,
                    'factors': ['google_rating', 'bbb_rating', 'review_count']
                }
            }
        },
        'grade_thresholds': {
            'A': '80-100',
            'B': '60-79',
            'C': '40-59',
            'D': '20-39',
            'F': '0-19'
        }
    })


# =============================================================================
# PORTFOLIO TRACKING
# =============================================================================

@app.route('/api/portfolio')
def get_portfolio():
    """
    Get funded/portfolio companies.
    Filter contacts with status = 'funded' or specific portfolio statuses.
    """
    try:
        page = request.args.get('page', 1, type=int)
        per_page = min(request.args.get('per_page', 20, type=int), 100)

        # Portfolio statuses
        portfolio_statuses = ['funded', 'portfolio', 'closed_won', 'active_client']

        query = Contact.query.filter(
            Contact.is_deleted == False,
            Contact.status.in_(portfolio_statuses)
        ).order_by(Contact.updated_at.desc())

        total = query.count()
        contacts = query.offset((page - 1) * per_page).limit(per_page).all()

        return jsonify({
            'portfolio': [c.to_dict() for c in contacts],
            'total': total,
            'page': page,
            'per_page': per_page,
            'total_pages': (total + per_page - 1) // per_page
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/portfolio/stats')
def get_portfolio_stats():
    """Get portfolio statistics"""
    try:
        portfolio_statuses = ['funded', 'portfolio', 'closed_won', 'active_client']

        total_funded = Contact.query.filter(
            Contact.is_deleted == False,
            Contact.status.in_(portfolio_statuses)
        ).count()

        # Total funding deployed (from funding_amount_needed for funded contacts)
        total_funding = db.session.query(
            db.func.sum(Contact.funding_amount_needed)
        ).filter(
            Contact.is_deleted == False,
            Contact.status.in_(portfolio_statuses)
        ).scalar() or 0

        # Industry breakdown
        industry_query = db.session.query(
            Contact.industry, db.func.count(Contact.id)
        ).filter(
            Contact.is_deleted == False,
            Contact.status.in_(portfolio_statuses),
            Contact.industry.isnot(None)
        ).group_by(Contact.industry).all()
        industries = [{'industry': i[0], 'count': i[1]} for i in industry_query]

        # State breakdown
        state_query = db.session.query(
            Contact.state, db.func.count(Contact.id)
        ).filter(
            Contact.is_deleted == False,
            Contact.status.in_(portfolio_statuses),
            Contact.state.isnot(None)
        ).group_by(Contact.state).all()
        states = [{'state': s[0], 'count': s[1]} for s in state_query]

        return jsonify({
            'total_funded_companies': total_funded,
            'total_funding_deployed': float(total_funding),
            'by_industry': industries,
            'by_state': states
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/portfolio/<contact_id>/fund', methods=['POST'])
def mark_as_funded(contact_id):
    """Mark a contact as funded and add to portfolio"""
    try:
        contact = Contact.query.get(contact_id)
        if not contact:
            return jsonify({'error': 'Contact not found'}), 404

        data = request.get_json() or {}

        contact.status = 'funded'
        if data.get('funding_amount'):
            contact.funding_amount_needed = data['funding_amount']
        if data.get('funding_purpose'):
            contact.funding_purpose = data['funding_purpose']

        db.session.commit()

        return jsonify({
            'success': True,
            'contact': contact.to_dict()
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


# =============================================================================
# MULTI-SOURCE ENRICHMENT ORCHESTRATOR
# =============================================================================

@app.route('/api/enrichment/full/<contact_id>', methods=['POST'])
def full_enrichment_single(contact_id):
    """
    Run full enrichment pipeline for a single contact:
    All configured sources → Scoring → Final grade
    """
    from app.services.orchestrator import full_enrichment_pipeline

    try:
        contact = Contact.query.get(contact_id)
        if not contact:
            return jsonify({'error': 'Contact not found'}), 404

        data = request.get_json() or {}
        sources = data.get('sources')  # Optional: specify which sources

        result = full_enrichment_pipeline(contact, db, sources)
        return jsonify(result)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/full/batch', methods=['POST'])
def full_enrichment_batch():
    """
    Run full enrichment pipeline for multiple contacts.
    """
    from app.services.orchestrator import enrich_batch_all_sources, calculate_scores_after_enrichment

    try:
        data = request.get_json() or {}
        limit = min(data.get('limit', 10), 50)
        sources = data.get('sources')

        # Get contacts that need enrichment
        contacts = Contact.query.filter(
            Contact.company_name.isnot(None),
            Contact.is_deleted == False,
            Contact.enrichment_status.in_(['pending', 'failed'])
        ).limit(limit).all()

        if not contacts:
            return jsonify({'message': 'No contacts need enrichment', 'processed': 0})

        # Run enrichment
        enrichment_results = enrich_batch_all_sources(contacts, db, sources)

        # Score all enriched contacts
        scoring_results = []
        for contact in contacts:
            try:
                score_result = calculate_scores_after_enrichment(contact, db)
                scoring_results.append(score_result)
            except Exception as e:
                scoring_results.append({'contact_id': str(contact.id), 'error': str(e)})

        return jsonify({
            'enrichment': enrichment_results,
            'scoring': {
                'total_scored': len(scoring_results),
                'results': scoring_results[:10]  # Return first 10
            }
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/pipeline/status')
def get_pipeline_status():
    """Get status of the enrichment pipeline and all data sources"""
    from app.services.orchestrator import get_enrichment_source_status

    try:
        source_status = get_enrichment_source_status()

        # Get enrichment stats
        total = Contact.query.filter_by(is_deleted=False).count()
        complete = Contact.query.filter_by(is_deleted=False, enrichment_status='complete').count()
        partial = Contact.query.filter_by(is_deleted=False, enrichment_status='partial').count()
        pending = Contact.query.filter_by(is_deleted=False, enrichment_status='pending').count()
        failed = Contact.query.filter_by(is_deleted=False, enrichment_status='failed').count()

        return jsonify({
            'sources': source_status,
            'enrichment_stats': {
                'total_contacts': total,
                'complete': complete,
                'partial': partial,
                'pending': pending,
                'failed': failed,
                'completion_rate': round((complete + partial) / total * 100, 2) if total > 0 else 0
            }
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/segments')
def get_segments():
    try:
        segments = Segment.query.filter_by(is_active=True).all()
        return jsonify({
            'segments': [s.to_dict() for s in segments],
            'total': len(segments)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/campaigns')
def get_campaigns():
    try:
        campaigns = Campaign.query.order_by(Campaign.created_at.desc()).limit(20).all()
        return jsonify({
            'campaigns': [c.to_dict() for c in campaigns],
            'total': Campaign.query.count()
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/enrichment/criteria')
def get_enrichment_criteria():
    from app.services.enrichment import get_enrichment_criteria
    return jsonify(get_enrichment_criteria())

@app.route('/api/enrichment/status')
def get_enrichment_status():
    try:
        total = Contact.query.count()
        enriched = Firmographic.query.distinct(Firmographic.contact_id).count()
        pending = Contact.query.filter_by(enrichment_status='pending').count()
        return jsonify({
            'total_contacts': total,
            'enriched': enriched,
            'pending': pending,
            'enrichment_rate': round(enriched / total * 100, 2) if total > 0 else 0,
            'perplexity_configured': bool(os.environ.get('PERPLEXITY_API_KEY'))
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/enrichment/enrich', methods=['POST'])
def enrich_contacts():
    from app.services.enrichment import enrich_batch
    
    if not os.environ.get('PERPLEXITY_API_KEY'):
        return jsonify({'error': 'PERPLEXITY_API_KEY not configured'}), 400
    
    try:
        data = request.get_json() or {}
        limit = min(data.get('limit', 10), 50)
        
        contacts = Contact.query.filter(
            Contact.company_name.isnot(None),
            Contact.is_deleted == False
        ).outerjoin(Firmographic).filter(
            Firmographic.id.is_(None)
        ).limit(limit).all()
        
        if not contacts:
            return jsonify({'message': 'No contacts to enrich', 'processed': 0})
        
        results = enrich_batch(contacts, db, delay_between_calls=1.5)
        return jsonify(results)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/enrichment/contact/<contact_id>', methods=['POST'])
def enrich_single_contact(contact_id):
    from app.services.enrichment import enrich_contact
    
    if not os.environ.get('PERPLEXITY_API_KEY'):
        return jsonify({'error': 'PERPLEXITY_API_KEY not configured'}), 400
    
    try:
        contact = Contact.query.get(contact_id)
        if not contact:
            return jsonify({'error': 'Contact not found'}), 404
        
        result = enrich_contact(contact, db)
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def run_auto_enrichment(batch_size, max_batches, delay_between_batches):
    """Background worker for auto-enrichment"""
    from app.services.enrichment import enrich_batch
    global enrichment_status
    
    with app.app_context():
        enrichment_status['running'] = True
        enrichment_status['stop_requested'] = False
        enrichment_status['total_processed'] = 0
        enrichment_status['total_successful'] = 0
        enrichment_status['total_failed'] = 0
        enrichment_status['batches_completed'] = 0
        
        batch_num = 0
        while batch_num < max_batches:
            if enrichment_status['stop_requested']:
                print(f"Auto-enrichment stopped by user after {batch_num} batches")
                break
            
            contacts = Contact.query.filter(
                Contact.company_name.isnot(None),
                Contact.is_deleted == False
            ).outerjoin(Firmographic).filter(
                Firmographic.id.is_(None)
            ).limit(batch_size).all()
            
            if not contacts:
                print("No more contacts to enrich")
                break
            
            print(f"Auto-enrichment batch {batch_num + 1}/{max_batches}: processing {len(contacts)} contacts")
            results = enrich_batch(contacts, db, delay_between_calls=1.5)
            
            enrichment_status['total_processed'] += results['total_processed']
            enrichment_status['total_successful'] += results['successful']
            enrichment_status['total_failed'] += results['failed']
            enrichment_status['batches_completed'] += 1
            batch_num += 1
            
            if batch_num < max_batches and not enrichment_status['stop_requested']:
                print(f"Waiting {delay_between_batches}s before next batch...")
                time.sleep(delay_between_batches)
        
        enrichment_status['running'] = False
        print(f"Auto-enrichment complete: {enrichment_status['total_successful']} successful, {enrichment_status['total_failed']} failed")

@app.route('/api/enrichment/auto/start', methods=['POST'])
def start_auto_enrichment():
    global enrichment_status
    
    if not os.environ.get('PERPLEXITY_API_KEY'):
        return jsonify({'error': 'PERPLEXITY_API_KEY not configured'}), 400
    
    if enrichment_status['running']:
        return jsonify({'error': 'Auto-enrichment already running', 'status': enrichment_status}), 400
    
    data = request.get_json() or {}
    batch_size = min(data.get('batch_size', 50), 50)
    max_batches = min(data.get('max_batches', 10), 100)
    delay_between_batches = data.get('delay_between_batches', 5)
    
    thread = threading.Thread(
        target=run_auto_enrichment,
        args=(batch_size, max_batches, delay_between_batches)
    )
    thread.daemon = True
    thread.start()
    
    return jsonify({
        'message': 'Auto-enrichment started',
        'batch_size': batch_size,
        'max_batches': max_batches,
        'estimated_contacts': batch_size * max_batches
    })

@app.route('/api/enrichment/auto/stop', methods=['POST'])
def stop_auto_enrichment():
    global enrichment_status
    
    if not enrichment_status['running']:
        return jsonify({'message': 'Auto-enrichment not running'})
    
    enrichment_status['stop_requested'] = True
    return jsonify({'message': 'Stop requested, will finish current batch'})

@app.route('/api/enrichment/auto/status')
def get_auto_enrichment_status():
    return jsonify(enrichment_status)


# =============================================================================
# GOOGLE PLACES API ENRICHMENT
# =============================================================================

@app.route('/api/enrichment/google-places/enrich', methods=['POST'])
def enrich_google_places():
    """Enrich contacts with Google Places data (ratings, reviews)"""
    from app.services.google_places import enrich_batch_google_places

    if not os.environ.get('GOOGLE_PLACES_API_KEY'):
        return jsonify({'error': 'GOOGLE_PLACES_API_KEY not configured'}), 400

    try:
        data = request.get_json() or {}
        limit = min(data.get('limit', 10), 50)

        contacts = Contact.query.filter(
            Contact.company_name.isnot(None),
            Contact.is_deleted == False
        ).limit(limit).all()

        if not contacts:
            return jsonify({'message': 'No contacts to enrich', 'processed': 0})

        results = enrich_batch_google_places(contacts, db, delay_between_calls=0.5)
        return jsonify(results)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/google-places/contact/<contact_id>', methods=['POST'])
def enrich_single_google_places(contact_id):
    """Enrich a single contact with Google Places data"""
    from app.services.google_places import enrich_contact_google_places

    if not os.environ.get('GOOGLE_PLACES_API_KEY'):
        return jsonify({'error': 'GOOGLE_PLACES_API_KEY not configured'}), 400

    try:
        contact = Contact.query.get(contact_id)
        if not contact:
            return jsonify({'error': 'Contact not found'}), 404

        result = enrich_contact_google_places(contact, db)
        return jsonify(result)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# =============================================================================
# NEWS API ENRICHMENT
# =============================================================================

@app.route('/api/enrichment/news/enrich', methods=['POST'])
def enrich_news():
    """Enrich contacts with news mentions from NewsAPI"""
    from app.services.news_api import enrich_batch_news

    if not os.environ.get('NEWS_API_KEY'):
        return jsonify({'error': 'NEWS_API_KEY not configured'}), 400

    try:
        data = request.get_json() or {}
        limit = min(data.get('limit', 10), 50)
        days_back = data.get('days_back', 30)

        contacts = Contact.query.filter(
            Contact.company_name.isnot(None),
            Contact.is_deleted == False
        ).limit(limit).all()

        if not contacts:
            return jsonify({'message': 'No contacts to enrich', 'processed': 0})

        results = enrich_batch_news(contacts, db, days_back=days_back, delay_between_calls=1.0)
        return jsonify(results)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/news/contact/<contact_id>', methods=['POST'])
def enrich_single_news(contact_id):
    """Enrich a single contact with news mentions"""
    from app.services.news_api import enrich_contact_news

    if not os.environ.get('NEWS_API_KEY'):
        return jsonify({'error': 'NEWS_API_KEY not configured'}), 400

    try:
        contact = Contact.query.get(contact_id)
        if not contact:
            return jsonify({'error': 'Contact not found'}), 404

        data = request.get_json() or {}
        days_back = data.get('days_back', 30)

        result = enrich_contact_news(contact, db, days_back=days_back)
        return jsonify(result)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/news/summary/<contact_id>')
def get_news_summary(contact_id):
    """Get news summary for a contact"""
    from app.services.news_api import get_news_summary as news_summary

    try:
        summary = news_summary(contact_id, db)
        if not summary:
            return jsonify({'message': 'No news data found for this contact'})
        return jsonify(summary)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# =============================================================================
# USA SPENDING (GOVERNMENT CONTRACTS) ENRICHMENT
# =============================================================================

@app.route('/api/enrichment/government-contracts/enrich', methods=['POST'])
def enrich_government_contracts():
    """Enrich contacts with federal government contract data from USASpending.gov"""
    from app.services.usa_spending import enrich_batch_usa_spending

    try:
        data = request.get_json() or {}
        limit = min(data.get('limit', 10), 50)

        contacts = Contact.query.filter(
            Contact.company_name.isnot(None),
            Contact.is_deleted == False
        ).limit(limit).all()

        if not contacts:
            return jsonify({'message': 'No contacts to enrich', 'processed': 0})

        results = enrich_batch_usa_spending(contacts, db, delay_between_calls=1.0)
        return jsonify(results)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/government-contracts/contact/<contact_id>', methods=['POST'])
def enrich_single_government_contracts(contact_id):
    """Enrich a single contact with government contract data"""
    from app.services.usa_spending import enrich_contact_usa_spending

    try:
        contact = Contact.query.get(contact_id)
        if not contact:
            return jsonify({'error': 'Contact not found'}), 404

        result = enrich_contact_usa_spending(contact, db)
        return jsonify(result)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/government-contracts/summary/<contact_id>')
def get_government_contracts_summary(contact_id):
    """Get government contracts summary for a contact"""
    from app.services.usa_spending import get_government_contract_summary

    try:
        summary = get_government_contract_summary(contact_id, db)
        if not summary:
            return jsonify({'message': 'No government contract data found for this contact'})
        return jsonify(summary)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# =============================================================================
# BETTER BUSINESS BUREAU (BBB) ENRICHMENT
# =============================================================================

@app.route('/api/enrichment/bbb/enrich', methods=['POST'])
def enrich_bbb():
    """Enrich contacts with Better Business Bureau ratings and data"""
    from app.services.bbb import enrich_batch_bbb

    try:
        data = request.get_json() or {}
        limit = min(data.get('limit', 10), 50)

        contacts = Contact.query.filter(
            Contact.company_name.isnot(None),
            Contact.is_deleted == False
        ).limit(limit).all()

        if not contacts:
            return jsonify({'message': 'No contacts to enrich', 'processed': 0})

        results = enrich_batch_bbb(contacts, db, delay_between_calls=2.0)
        return jsonify(results)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/bbb/contact/<contact_id>', methods=['POST'])
def enrich_single_bbb(contact_id):
    """Enrich a single contact with BBB data"""
    from app.services.bbb import enrich_contact_bbb

    try:
        contact = Contact.query.get(contact_id)
        if not contact:
            return jsonify({'error': 'Contact not found'}), 404

        result = enrich_contact_bbb(contact, db)
        return jsonify(result)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/bbb/summary/<contact_id>')
def get_bbb_summary(contact_id):
    """Get BBB summary for a contact"""
    from app.services.bbb import get_bbb_summary as bbb_summary

    try:
        summary = bbb_summary(contact_id, db)
        if not summary:
            return jsonify({'message': 'No BBB data found for this contact'})
        return jsonify(summary)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# =============================================================================
# COMBINED ENRICHMENT STATUS
# =============================================================================

@app.route('/api/enrichment/sources')
def get_enrichment_sources():
    """Get status of all enrichment data sources and their configuration"""
    return jsonify({
        'sources': {
            'perplexity': {
                'name': 'Perplexity AI (Web Research)',
                'configured': bool(os.environ.get('PERPLEXITY_API_KEY')),
                'endpoint': '/api/enrichment/enrich',
                'data_types': ['firmographics', 'company_info', 'web_presence']
            },
            'google_places': {
                'name': 'Google Places API',
                'configured': bool(os.environ.get('GOOGLE_PLACES_API_KEY')),
                'endpoint': '/api/enrichment/google-places/enrich',
                'data_types': ['ratings', 'reviews', 'business_status', 'opening_hours']
            },
            'newsapi': {
                'name': 'NewsAPI',
                'configured': bool(os.environ.get('NEWS_API_KEY')),
                'endpoint': '/api/enrichment/news/enrich',
                'data_types': ['news_mentions', 'trigger_events', 'press_coverage']
            },
            'usaspending': {
                'name': 'USASpending.gov (Federal Contracts)',
                'configured': True,  # No API key required
                'endpoint': '/api/enrichment/government-contracts/enrich',
                'data_types': ['federal_contracts', 'contract_awards', 'government_spending']
            },
            'bbb': {
                'name': 'Better Business Bureau',
                'configured': True,  # Uses web scraping, no API key
                'endpoint': '/api/enrichment/bbb/enrich',
                'data_types': ['bbb_rating', 'accreditation', 'complaints', 'customer_reviews']
            }
        },
        'configured_count': sum([
            bool(os.environ.get('PERPLEXITY_API_KEY')),
            bool(os.environ.get('GOOGLE_PLACES_API_KEY')),
            bool(os.environ.get('NEWS_API_KEY')),
            True,  # USASpending
            True   # BBB
        ])
    })

with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
