# =============================================================================
# AI-POWERED LEAD MANAGEMENT ROUTES
# =============================================================================
"""
AI-enhanced endpoints for intelligent lead scoring, analysis, and recommendations.
"""

import os
from datetime import datetime, timedelta
from flask import Blueprint, jsonify, request, current_app
from functools import wraps

from app.models import db, Contact, Segment, Firmographic

# Create Blueprint
ai_leads = Blueprint('ai_leads', __name__, url_prefix='/api/ai')


# =============================================================================
# ERROR HANDLERS
# =============================================================================

def handle_errors(f):
    """Decorator for consistent error handling"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except Exception as e:
            current_app.logger.error(f"AI API Error in {f.__name__}: {str(e)}")
            return jsonify({
                'error': str(e),
                'endpoint': f.__name__
            }), 500
    return decorated_function


# =============================================================================
# LEAD SCORING ENDPOINTS
# =============================================================================

@ai_leads.route('/score/contact/<contact_id>', methods=['GET'])
@handle_errors
def score_single_contact(contact_id):
    """
    Get AI-generated score for a single contact
    Returns comprehensive scoring breakdown
    """
    from app.services.ai_lead_scoring import get_scoring_engine

    contact = Contact.query.get(contact_id)
    if not contact:
        return jsonify({'error': 'Contact not found'}), 404

    # Get enriched contact data
    contact_data = contact.to_enriched_dict()

    # Calculate score
    scoring_engine = get_scoring_engine()
    score_result = scoring_engine.calculate_composite_score(contact_data)

    return jsonify({
        'contact_id': str(contact.id),
        'company_name': contact.company_name,
        'scoring': score_result,
        'scored_at': datetime.utcnow().isoformat()
    })


@ai_leads.route('/score/batch', methods=['POST'])
@handle_errors
def score_batch_contacts():
    """
    Score multiple contacts at once
    Body: { "contact_ids": ["uuid1", "uuid2", ...] } or { "limit": 100 }
    """
    from app.services.ai_lead_scoring import get_scoring_engine

    data = request.get_json() or {}
    contact_ids = data.get('contact_ids')
    limit = data.get('limit', 50)

    scoring_engine = get_scoring_engine()

    if contact_ids:
        contacts = Contact.query.filter(Contact.id.in_(contact_ids)).all()
    else:
        contacts = Contact.query.filter_by(is_deleted=False).limit(limit).all()

    results = []
    for contact in contacts:
        try:
            contact_data = contact.to_enriched_dict()
            score_result = scoring_engine.calculate_composite_score(contact_data)

            results.append({
                'contact_id': str(contact.id),
                'company_name': contact.company_name,
                'composite_score': score_result['composite_score'],
                'grade': score_result['grade'],
                'priority_rank': score_result['priority_rank']
            })

            # Update contact's AI scores in database
            contact.ai_financing_readiness_score = score_result['component_scores']['financing_readiness']
            contact.ai_intent_score = score_result['component_scores']['intent_signals']
            contact.ai_priority_rank = score_result['priority_rank']

        except Exception as e:
            results.append({
                'contact_id': str(contact.id),
                'error': str(e)
            })

    db.session.commit()

    return jsonify({
        'total_scored': len(results),
        'results': results,
        'scored_at': datetime.utcnow().isoformat()
    })


@ai_leads.route('/score/update-all', methods=['POST'])
@handle_errors
def update_all_scores():
    """
    Update AI scores for all contacts (background job)
    """
    from app.services.ai_lead_scoring import get_scoring_engine
    import threading

    data = request.get_json() or {}
    batch_size = data.get('batch_size', 100)
    max_contacts = data.get('max_contacts', 10000)

    def update_scores_background():
        with current_app.app_context():
            scoring_engine = get_scoring_engine()
            processed = 0

            while processed < max_contacts:
                contacts = Contact.query.filter_by(is_deleted=False).offset(
                    processed
                ).limit(batch_size).all()

                if not contacts:
                    break

                for contact in contacts:
                    try:
                        contact_data = contact.to_enriched_dict()
                        score_result = scoring_engine.calculate_composite_score(contact_data)

                        contact.ai_financing_readiness_score = score_result['component_scores']['financing_readiness']
                        contact.ai_intent_score = score_result['component_scores']['intent_signals']
                        contact.ai_priority_rank = score_result['priority_rank']
                    except Exception as e:
                        current_app.logger.error(f"Error scoring {contact.id}: {str(e)}")

                db.session.commit()
                processed += len(contacts)
                current_app.logger.info(f"Scored {processed} contacts")

    thread = threading.Thread(target=update_scores_background)
    thread.daemon = True
    thread.start()

    return jsonify({
        'message': 'Score update started in background',
        'batch_size': batch_size,
        'max_contacts': max_contacts
    })


# =============================================================================
# LEAD ANALYSIS ENDPOINTS
# =============================================================================

@ai_leads.route('/analyze/contact/<contact_id>', methods=['GET'])
@handle_errors
def analyze_single_contact(contact_id):
    """
    Get comprehensive AI analysis for a contact
    Includes qualification assessment, recommendations, and conversation starters
    """
    from app.services.ai_lead_scoring import get_lead_analyzer, get_scoring_engine

    contact = Contact.query.get(contact_id)
    if not contact:
        return jsonify({'error': 'Contact not found'}), 404

    contact_data = contact.to_enriched_dict()

    # Get AI analysis
    analyzer = get_lead_analyzer()
    analysis = analyzer.analyze_lead(contact_data)

    # Get scoring
    scoring_engine = get_scoring_engine()
    score = scoring_engine.calculate_composite_score(contact_data)

    return jsonify({
        'contact_id': str(contact.id),
        'company_name': contact.company_name,
        'analysis': analysis,
        'scoring': score,
        'analyzed_at': datetime.utcnow().isoformat()
    })


@ai_leads.route('/analyze/batch', methods=['POST'])
@handle_errors
def analyze_batch_contacts():
    """
    Analyze multiple contacts
    Body: { "contact_ids": ["uuid1", "uuid2", ...] }
    """
    from app.services.ai_lead_scoring import get_lead_analyzer

    data = request.get_json() or {}
    contact_ids = data.get('contact_ids', [])

    if not contact_ids:
        return jsonify({'error': 'No contact_ids provided'}), 400

    contacts = Contact.query.filter(Contact.id.in_(contact_ids)).all()
    contact_dicts = [c.to_enriched_dict() for c in contacts]

    analyzer = get_lead_analyzer()
    results = analyzer.batch_analyze_leads(contact_dicts)

    return jsonify({
        'total_analyzed': len(results),
        'results': results,
        'analyzed_at': datetime.utcnow().isoformat()
    })


# =============================================================================
# LEAD RECOMMENDATIONS ENDPOINTS
# =============================================================================

@ai_leads.route('/leads/hot', methods=['GET'])
@handle_errors
def get_hot_leads():
    """
    Get top-scoring leads ready to contact
    Query params: limit (default 20), min_score (default 50)
    """
    from app.services.ai_lead_scoring import get_recommendation_engine

    limit = request.args.get('limit', 20, type=int)
    min_score = request.args.get('min_score', 50, type=float)

    # Get contacts with good enrichment data
    contacts = Contact.query.filter(
        Contact.is_deleted == False,
        Contact.company_name.isnot(None)
    ).order_by(
        Contact.ai_financing_readiness_score.desc().nullslast()
    ).limit(limit * 2).all()

    contact_dicts = [c.to_enriched_dict() for c in contacts]

    recommendation_engine = get_recommendation_engine()
    hot_leads = recommendation_engine.get_hot_leads(contact_dicts, limit=limit)

    # Filter by min score
    hot_leads = [
        l for l in hot_leads
        if l['lead_score']['composite_score'] >= min_score
    ]

    return jsonify({
        'hot_leads': hot_leads[:limit],
        'total_found': len(hot_leads),
        'min_score_filter': min_score,
        'retrieved_at': datetime.utcnow().isoformat()
    })


@ai_leads.route('/leads/daily-priorities', methods=['GET'])
@handle_errors
def get_daily_priorities():
    """
    Get prioritized leads to contact today
    Separated into call list, email list, and nurture list
    """
    from app.services.ai_lead_scoring import get_recommendation_engine

    max_leads = request.args.get('max_leads', 20, type=int)

    contacts = Contact.query.filter(
        Contact.is_deleted == False,
        Contact.company_name.isnot(None)
    ).order_by(
        Contact.ai_financing_readiness_score.desc().nullslast()
    ).limit(100).all()

    contact_dicts = [c.to_enriched_dict() for c in contacts]

    recommendation_engine = get_recommendation_engine()
    priorities = recommendation_engine.get_daily_priorities(contact_dicts, max_leads)

    return jsonify(priorities)


@ai_leads.route('/leads/next-action/<contact_id>', methods=['GET'])
@handle_errors
def get_next_action(contact_id):
    """
    Get recommended next action for a specific lead
    """
    from app.services.ai_lead_scoring import get_recommendation_engine

    contact = Contact.query.get(contact_id)
    if not contact:
        return jsonify({'error': 'Contact not found'}), 404

    contact_data = contact.to_enriched_dict()

    recommendation_engine = get_recommendation_engine()
    action = recommendation_engine.suggest_next_action(contact_data)

    return jsonify({
        'contact_id': str(contact.id),
        'company_name': contact.company_name,
        'recommendation': action
    })


@ai_leads.route('/leads/by-segment', methods=['GET'])
@handle_errors
def get_leads_by_segment():
    """
    Get hot leads grouped by AI-suggested segments
    """
    from app.services.ai_lead_scoring import get_scoring_engine

    limit_per_segment = request.args.get('limit', 10, type=int)

    # Define segments based on common patterns
    segments = {
        'high_intent_equipment': {
            'name': 'Equipment Financing Ready',
            'filter': lambda c: 'equipment' in (c.funding_purpose or '').lower()
        },
        'high_intent_expansion': {
            'name': 'Expansion Seekers',
            'filter': lambda c: 'expansion' in (c.funding_purpose or '').lower()
        },
        'working_capital': {
            'name': 'Working Capital Needs',
            'filter': lambda c: 'working capital' in (c.funding_purpose or '').lower()
        },
        'high_revenue': {
            'name': 'High Revenue Companies',
            'filter': lambda c: 'million' in (c.revenue_reported or '').lower()
        },
        'construction': {
            'name': 'Construction Industry',
            'filter': lambda c: 'construction' in (c.industry or '').lower()
        },
        'transportation': {
            'name': 'Transportation/Trucking',
            'filter': lambda c: any(x in (c.industry or '').lower() for x in ['trucking', 'transport', 'logistics'])
        },
        'healthcare': {
            'name': 'Healthcare',
            'filter': lambda c: any(x in (c.industry or '').lower() for x in ['health', 'medical', 'dental'])
        }
    }

    scoring_engine = get_scoring_engine()

    contacts = Contact.query.filter(
        Contact.is_deleted == False,
        Contact.company_name.isnot(None)
    ).all()

    result = {}
    for segment_key, segment_def in segments.items():
        matching_contacts = [c for c in contacts if segment_def['filter'](c)]

        # Score and sort
        scored = []
        for contact in matching_contacts[:50]:  # Limit processing
            try:
                contact_data = contact.to_enriched_dict()
                score = scoring_engine.calculate_composite_score(contact_data)
                scored.append({
                    'contact_id': str(contact.id),
                    'company_name': contact.company_name,
                    'industry': contact.industry,
                    'funding_purpose': contact.funding_purpose,
                    'composite_score': score['composite_score'],
                    'grade': score['grade']
                })
            except Exception:
                pass

        scored.sort(key=lambda x: x['composite_score'], reverse=True)

        result[segment_key] = {
            'name': segment_def['name'],
            'total_in_segment': len(matching_contacts),
            'top_leads': scored[:limit_per_segment]
        }

    return jsonify({
        'segments': result,
        'retrieved_at': datetime.utcnow().isoformat()
    })


# =============================================================================
# CONVERSATION ANALYSIS ENDPOINTS
# =============================================================================

@ai_leads.route('/conversation/analyze', methods=['POST'])
@handle_errors
def analyze_conversation():
    """
    Analyze a conversation thread for sentiment and intent
    Body: { "messages": [{"direction": "inbound", "body": "..."}, ...] }
    """
    from app.services.ai_lead_scoring import ConversationAnalyzer

    data = request.get_json()
    messages = data.get('messages', [])

    if not messages:
        return jsonify({'error': 'No messages provided'}), 400

    analyzer = ConversationAnalyzer()
    analysis = analyzer.analyze_conversation(messages)

    return jsonify({
        'analysis': analysis,
        'message_count': len(messages),
        'analyzed_at': datetime.utcnow().isoformat()
    })


@ai_leads.route('/conversation/sentiment', methods=['POST'])
@handle_errors
def detect_sentiment():
    """
    Quick sentiment detection for a single message
    Body: { "text": "message text" }
    """
    from app.services.ai_lead_scoring import ConversationAnalyzer

    data = request.get_json()
    text = data.get('text', '')

    if not text:
        return jsonify({'error': 'No text provided'}), 400

    analyzer = ConversationAnalyzer()
    sentiment = analyzer.detect_sentiment(text)

    return jsonify({
        'sentiment': sentiment,
        'analyzed_at': datetime.utcnow().isoformat()
    })


# =============================================================================
# AI MESSAGE GENERATION ENDPOINTS
# =============================================================================

@ai_leads.route('/generate/outreach/<contact_id>', methods=['GET'])
@handle_errors
def generate_outreach(contact_id):
    """
    Generate AI-powered outreach message for a contact
    Query params: type (email, sms, call_script)
    """
    from app.services.ai_lead_scoring import get_recommendation_engine

    contact = Contact.query.get(contact_id)
    if not contact:
        return jsonify({'error': 'Contact not found'}), 404

    message_type = request.args.get('type', 'email')
    contact_data = contact.to_enriched_dict()

    recommendation_engine = get_recommendation_engine()
    action = recommendation_engine.suggest_next_action(contact_data)

    # Generate message based on type
    if message_type == 'email':
        message = action['message_suggestion']
    elif message_type == 'sms':
        # Shorter version for SMS
        company = contact.company_name or 'your business'
        purpose = contact.funding_purpose or 'financing'
        message = f"Hi! Quick question about {purpose} options for {company}. Worth a quick call? Reply YES and I'll reach out."
    elif message_type == 'call_script':
        message = f"""
CALL SCRIPT for {contact.company_name or contact.first_name}

Opening:
"Hi, this is [Name] from [Company]. I'm reaching out because we help businesses like yours with {contact.funding_purpose or 'financing solutions'}."

Key Points to Cover:
- Ask about their current financing needs
- Mention their industry: {contact.industry or 'their industry'}
- If they mentioned funding needs: ${contact.funding_amount_needed or 'discuss amount'}

Qualifying Questions:
1. "What's driving your need for financing right now?"
2. "What's your timeline for securing funding?"
3. "Have you explored financing options recently?"

Next Steps:
- Schedule follow-up call/meeting
- Send detailed information via email
- Add notes to CRM
        """
    else:
        message = action['message_suggestion']

    return jsonify({
        'contact_id': str(contact.id),
        'company_name': contact.company_name,
        'message_type': message_type,
        'message': message,
        'recommendation': action,
        'generated_at': datetime.utcnow().isoformat()
    })


@ai_leads.route('/generate/segment-message', methods=['POST'])
@handle_errors
def generate_segment_message():
    """
    Generate AI message template for a segment
    Body: { "segment_id": "uuid", "message_type": "email" }
    """
    data = request.get_json()
    segment_id = data.get('segment_id')
    message_type = data.get('message_type', 'email')

    segment = Segment.query.get(segment_id)
    if not segment:
        return jsonify({'error': 'Segment not found'}), 404

    # Get sample contacts from segment
    from app.models import SegmentContact
    segment_contacts = SegmentContact.query.filter_by(
        segment_id=segment.id
    ).limit(5).all()

    sample_contacts = []
    for sc in segment_contacts:
        contact = Contact.query.get(sc.contact_id)
        if contact:
            sample_contacts.append(contact.to_dict())

    # Analyze segment characteristics
    industries = list(set(c.get('industry') for c in sample_contacts if c.get('industry')))
    purposes = list(set(c.get('funding_purpose') for c in sample_contacts if c.get('funding_purpose')))

    # Generate message
    if message_type == 'email':
        message_template = f"""
Subject: {segment.name} - Financing Opportunity

Hi {{{{first_name}}}},

I noticed {{{{company_name}}}} operates in the {', '.join(industries[:2]) if industries else 'your industry'} space.

Many businesses like yours have found success with our financing solutions, especially for {', '.join(purposes[:2]) if purposes else 'various business needs'}.

I'd love to share some options that might be a great fit for your situation.

Would you have 15 minutes this week for a quick call?

Best regards,
[Your Name]
        """
    else:
        message_template = f"""
Hi {{{{first_name}}}}! Quick note about financing options for {', '.join(industries[:1]) if industries else 'businesses like yours'}.
Interested in learning more? Reply YES!
        """

    return jsonify({
        'segment_id': str(segment.id),
        'segment_name': segment.name,
        'message_type': message_type,
        'message_template': message_template.strip(),
        'merge_fields': ['first_name', 'company_name'],
        'segment_insights': {
            'industries': industries,
            'funding_purposes': purposes,
            'contact_count': segment.contact_count
        },
        'generated_at': datetime.utcnow().isoformat()
    })


# =============================================================================
# AI INSIGHTS DASHBOARD
# =============================================================================

@ai_leads.route('/insights/dashboard', methods=['GET'])
@handle_errors
def get_insights_dashboard():
    """
    Get AI insights dashboard data
    """
    from sqlalchemy import func

    # Total contacts and enrichment stats
    total_contacts = Contact.query.filter_by(is_deleted=False).count()
    enriched_contacts = Contact.query.filter(
        Contact.is_deleted == False,
        Contact.ai_financing_readiness_score.isnot(None)
    ).count()

    # Score distribution
    score_distribution = {
        'hot': Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_priority_rank == 1
        ).count(),
        'warm': Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_priority_rank.in_([2, 3])
        ).count(),
        'cold': Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_priority_rank.in_([4, 5])
        ).count(),
        'unscored': Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_priority_rank.is_(None)
        ).count()
    }

    # Top industries by count
    top_industries = db.session.query(
        Contact.industry,
        func.count(Contact.id).label('count')
    ).filter(
        Contact.is_deleted == False,
        Contact.industry.isnot(None)
    ).group_by(Contact.industry).order_by(
        func.count(Contact.id).desc()
    ).limit(10).all()

    # Top funding purposes
    top_purposes = db.session.query(
        Contact.funding_purpose,
        func.count(Contact.id).label('count')
    ).filter(
        Contact.is_deleted == False,
        Contact.funding_purpose.isnot(None)
    ).group_by(Contact.funding_purpose).order_by(
        func.count(Contact.id).desc()
    ).limit(10).all()

    # Average scores
    avg_scores = db.session.query(
        func.avg(Contact.ai_financing_readiness_score).label('avg_financing_readiness'),
        func.avg(Contact.ai_intent_score).label('avg_intent')
    ).filter(
        Contact.is_deleted == False,
        Contact.ai_financing_readiness_score.isnot(None)
    ).first()

    # Recent enrichment activity
    recent_enriched = Contact.query.filter(
        Contact.is_deleted == False,
        Contact.last_enriched_at.isnot(None)
    ).order_by(Contact.last_enriched_at.desc()).limit(5).all()

    return jsonify({
        'summary': {
            'total_contacts': total_contacts,
            'enriched_contacts': enriched_contacts,
            'enrichment_rate': round(enriched_contacts / total_contacts * 100, 1) if total_contacts > 0 else 0
        },
        'score_distribution': score_distribution,
        'top_industries': [
            {'industry': ind, 'count': cnt}
            for ind, cnt in top_industries
        ],
        'top_funding_purposes': [
            {'purpose': purp, 'count': cnt}
            for purp, cnt in top_purposes
        ],
        'average_scores': {
            'financing_readiness': round(float(avg_scores.avg_financing_readiness or 0), 1),
            'intent': round(float(avg_scores.avg_intent or 0), 1)
        },
        'recently_enriched': [
            {
                'id': str(c.id),
                'company_name': c.company_name,
                'enriched_at': c.last_enriched_at.isoformat() if c.last_enriched_at else None
            }
            for c in recent_enriched
        ],
        'generated_at': datetime.utcnow().isoformat()
    })


@ai_leads.route('/insights/opportunities', methods=['GET'])
@handle_errors
def get_opportunity_insights():
    """
    Get AI-generated opportunity insights
    """
    from app.services.ai_lead_scoring import get_scoring_engine

    # Find contacts with high scores but not yet contacted
    high_potential = Contact.query.filter(
        Contact.is_deleted == False,
        Contact.ai_financing_readiness_score >= 70,
        Contact.status == 'new'
    ).order_by(
        Contact.ai_financing_readiness_score.desc()
    ).limit(10).all()

    # Find contacts with recent enrichment that may have changed score
    recently_enriched = Contact.query.filter(
        Contact.is_deleted == False,
        Contact.last_enriched_at >= datetime.utcnow() - timedelta(days=7)
    ).order_by(Contact.last_enriched_at.desc()).limit(10).all()

    # Find contacts needing enrichment
    needs_enrichment = Contact.query.filter(
        Contact.is_deleted == False,
        Contact.company_name.isnot(None),
        Contact.enrichment_status == 'pending'
    ).count()

    return jsonify({
        'high_potential_leads': [
            {
                'id': str(c.id),
                'company_name': c.company_name,
                'industry': c.industry,
                'financing_readiness': float(c.ai_financing_readiness_score) if c.ai_financing_readiness_score else None,
                'funding_purpose': c.funding_purpose,
                'funding_amount': float(c.funding_amount_needed) if c.funding_amount_needed else None
            }
            for c in high_potential
        ],
        'recently_enriched': [
            {
                'id': str(c.id),
                'company_name': c.company_name,
                'enriched_at': c.last_enriched_at.isoformat()
            }
            for c in recently_enriched
        ],
        'contacts_needing_enrichment': needs_enrichment,
        'recommendations': [
            f"You have {len(high_potential)} high-potential leads waiting to be contacted",
            f"{needs_enrichment} contacts are pending enrichment - consider running enrichment batch",
            "Focus on leads with 70+ financing readiness score for best conversion"
        ],
        'generated_at': datetime.utcnow().isoformat()
    })
