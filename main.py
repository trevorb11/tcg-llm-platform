import os
import threading
import time
import logging
from flask import Flask, jsonify, render_template_string, request
from app.models import db, Contact, Segment, Campaign, User, Firmographic

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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

# Register Blueprints for GHL Proxy and AI Leads
from app.routes import ghl_proxy, ai_leads
app.register_blueprint(ghl_proxy)
app.register_blueprint(ai_leads)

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

                <h3 style="color: #a855f7; margin: 20px 0 10px;">Core APIs</h3>
                <div class="api-endpoints">
                    <div class="endpoint">GET /api/health</div>
                    <div class="endpoint">GET /api/contacts</div>
                    <div class="endpoint">GET /api/segments</div>
                    <div class="endpoint">GET /api/campaigns</div>
                </div>

                <h3 style="color: #00d9ff; margin: 20px 0 10px;">GHL Proxy APIs</h3>
                <div class="api-endpoints">
                    <div class="endpoint">GET /api/ghl/status</div>
                    <div class="endpoint">GET /api/ghl/contacts</div>
                    <div class="endpoint">POST /api/ghl/contacts</div>
                    <div class="endpoint">GET /api/ghl/conversations</div>
                    <div class="endpoint">POST /api/ghl/messages/sms</div>
                    <div class="endpoint">POST /api/ghl/messages/email</div>
                    <div class="endpoint">GET /api/ghl/opportunities</div>
                    <div class="endpoint">GET /api/ghl/pipelines</div>
                    <div class="endpoint">GET /api/ghl/calendars</div>
                    <div class="endpoint">GET /api/ghl/workflows</div>
                    <div class="endpoint">POST /api/ghl/sync/full</div>
                    <div class="endpoint">POST /api/ghl/webhooks</div>
                </div>

                <h3 style="color: #10b981; margin: 20px 0 10px;">AI Lead Intelligence APIs</h3>
                <div class="api-endpoints">
                    <div class="endpoint">GET /api/ai/leads/hot</div>
                    <div class="endpoint">GET /api/ai/leads/daily-priorities</div>
                    <div class="endpoint">GET /api/ai/score/contact/:id</div>
                    <div class="endpoint">POST /api/ai/score/batch</div>
                    <div class="endpoint">GET /api/ai/analyze/contact/:id</div>
                    <div class="endpoint">POST /api/ai/conversation/analyze</div>
                    <div class="endpoint">GET /api/ai/generate/outreach/:id</div>
                    <div class="endpoint">GET /api/ai/insights/dashboard</div>
                    <div class="endpoint">GET /api/ai/insights/opportunities</div>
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

@app.route('/api/contacts')
def get_contacts():
    try:
        page = 1
        per_page = 20
        contacts = Contact.query.filter_by(is_deleted=False).order_by(
            Contact.ai_financing_readiness_score.desc().nullslast()
        ).limit(per_page).all()
        return jsonify({
            'contacts': [c.to_dict() for c in contacts],
            'total': Contact.query.filter_by(is_deleted=False).count(),
            'page': page,
            'per_page': per_page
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

with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
